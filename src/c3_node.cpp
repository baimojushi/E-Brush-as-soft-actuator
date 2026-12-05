// ESP32-C3: sample sensors, stamp raw data, and transmit only. No OLED, GUI,
// quaternion fusion, adaptive filtering, BLE scanning, or simultaneous Wi-Fi/BLE.
#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
#include <esp_system.h>
#include <esp_timer.h>
#include "brush_protocol.h"
#include "brush_sensor_status.h"
#include "ebrush_link.h"
#include "node_config.h"
#include "lsm6dsr.h"
#include "tmag5273.h"
#include "mmc5983ma.h"
#include "hall_units.h"

#if defined(BRUSH_LINK_BLE)
#include <NimBLEDevice.h>
#elif defined(BRUSH_LINK_WIFI)
#include <WiFi.h>
#include <WiFiUdp.h>
#include <esp_wifi.h>
#else
#error "Select exactly one link"
#endif

using namespace EBrushLink;
using namespace NodeConfig;
namespace {
TwoWire hallBus(0);
SPIClass imuBus(FSPI);
Tmag5273 hallTmag;
Mmc5983ma hallMmc;
Lsm6dsr imu;

struct SensorState {
  bool hall_ready = false;
  bool hall_is_mmc = false;
  bool imu_ready = false;
  // Chip-level additive (bridge) offset from a SET/RESET pair, in link16
  // counts. Only the MMC5983MA carries one; the TMAG5273 has none.
  int32_t hall_off[3] = {0, 0, 0};
  bool hall_off_valid = false;
  int hall_off_fail = 0;
  uint32_t hall_last = 0;
  uint32_t imu_last = 0;
  uint32_t hall_retry_at = 0;
  uint32_t imu_retry_at = 0;
  uint8_t hall_fail_streak = 0;
  uint8_t imu_fail_streak = 0;
  uint32_t boot_id = 0;
  uint32_t frame_id = 0;
  uint32_t sample_count = 0;
  uint32_t transport_drops = 0;
  uint32_t hall_errors = 0;
  uint32_t imu_errors = 0;
  uint32_t hall_reinits = 0;
  uint32_t imu_reinits = 0;
  uint32_t packet_seq = 0;
  uint32_t next_sample = 0;
  uint32_t next_meta = 0;
  uint32_t last_sample_tick = 0;
  uint32_t recover_bits = 0;
  Tmag5273::Sample h{};
  Lsm6dsr::Sample i{};

  // ★ I²C 扫描与 Hall 身份诊断 (启动一次, 结果随 HEALTH/META 上报)
  bool i2c_scan_done = false;
  uint64_t i2c_scan_bitmap_lo = 0;
  uint64_t i2c_scan_bitmap_hi = 0;
  uint32_t i2c_scan_duration_us = 0;
  uint8_t i2c_scan_count = 0;

  uint8_t hall_i2c_address = 0;
  uint8_t hall_variant = 0;
  uint8_t hall_init_error = 0;
  uint8_t hall_manufacturer_lsb = 0;
  uint8_t hall_manufacturer_msb = 0;
  uint8_t hall_device_id = 0;

  uint8_t hall_consecutive_read_errors = 0;
  uint8_t imu_consecutive_read_errors = 0;
  uint32_t hall_recoveries = 0;
  uint32_t imu_recoveries = 0;

  bool i2c_recovered_since_last_frame = false;
  bool spi_recovered_since_last_frame = false;
} state;

constexpr size_t RING_SIZE = 24;
Sample fifo[RING_SIZE]{};
size_t fifo_head = 0, fifo_size = 0;
uint32_t fifo_oldest_at = 0;
uint8_t wire[MAX_PACKET];

uint16_t age16(uint32_t now, uint32_t last) {
  if (last == 0) return 0xffff;
  const uint32_t age = now - last;
  return static_cast<uint16_t>(age > 0xfffe ? 0xfffe : age);
}

void fifoClear() {
  state.transport_drops += static_cast<uint32_t>(fifo_size);
  fifo_head = 0;
  fifo_size = 0;
}

void fifoPush(const Sample& v, uint32_t now) {
  if (fifo_size == RING_SIZE) {
    fifo_head = (fifo_head + 1) % RING_SIZE;
    --fifo_size;
    ++state.transport_drops;
  }
  if (!fifo_size) fifo_oldest_at = now;
  fifo[(fifo_head + fifo_size) % RING_SIZE] = v;
  ++fifo_size;
}

void fifoDrop(size_t count) {
  fifo_head = (fifo_head + count) % RING_SIZE;
  fifo_size -= count;
  if (fifo_size) fifo_oldest_at = fifo[fifo_head].sensor_time_us32;
}

// ★ I²C 总线恢复: 释放可能卡死的 SDA, 发 9 个时钟脉冲 + STOP 条件
void recoverI2CBus(bool mark_recovery_event) {
  hallBus.end();

  pinMode(HALL_SDA, INPUT_PULLUP);
  pinMode(HALL_SCL, OUTPUT_OPEN_DRAIN);
  digitalWrite(HALL_SCL, HIGH);
  delayMicroseconds(5);

  for (int i = 0; i < 9 && digitalRead(HALL_SDA) == LOW; ++i) {
    digitalWrite(HALL_SCL, LOW);
    delayMicroseconds(5);
    digitalWrite(HALL_SCL, HIGH);
    delayMicroseconds(5);
  }

  // STOP: SDA low -> SCL high -> SDA high
  pinMode(HALL_SDA, OUTPUT_OPEN_DRAIN);
  digitalWrite(HALL_SDA, LOW);
  delayMicroseconds(5);
  digitalWrite(HALL_SCL, HIGH);
  delayMicroseconds(5);
  digitalWrite(HALL_SDA, HIGH);
  delayMicroseconds(5);

  hallBus.begin(HALL_SDA, HALL_SCL, I2C_HZ);
  hallBus.setTimeOut(6);
  if (mark_recovery_event) state.i2c_recovered_since_last_frame = true;
}

// ★ 启动时执行一次 I²C 扫描, 结果持久保存在 state, 供 HEALTH/META 上报
void runI2CScanOnce() {
  if (state.i2c_scan_done) return;

  state.i2c_scan_bitmap_lo = 0;
  state.i2c_scan_bitmap_hi = 0;
  state.i2c_scan_count = 0;

  const uint64_t t0 = static_cast<uint64_t>(esp_timer_get_time());

  // 跳过 general-call/CBUS 等最低保留地址; 保留 0x78, 因为 TMAG5273 C1/C2 工厂地址就是 0x78
  for (uint16_t addr = 0x08; addr <= 0x7E; ++addr) {
    hallBus.beginTransmission(static_cast<uint8_t>(addr));
    const uint8_t err = hallBus.endTransmission(true);
    if (err == 0) {
      if (addr < 0x40) {
        state.i2c_scan_bitmap_lo |= (1ULL << addr);
      } else {
        state.i2c_scan_bitmap_hi |= (1ULL << (addr - 0x40));
      }
      if (state.i2c_scan_count < 255) ++state.i2c_scan_count;
    }
    delayMicroseconds(30);
  }

  state.i2c_scan_duration_us =
      static_cast<uint32_t>(static_cast<uint64_t>(esp_timer_get_time()) - t0);
  state.i2c_scan_done = true;
}

// ★ Hall INT 中断标志 (需在 sampleSensors 之前声明)
volatile bool hallIrqFlag = false;

void IRAM_ATTR onHallInterrupt() {
  hallIrqFlag = true;
}

// ★ 微秒级年龄计算 (用于新鲜度判断, 需在 sampleSensors 之前声明)
uint32_t ageUs(uint32_t now_us32, uint32_t then_us32) {
  return BrushSensors::sampleAgeUs32(now_us32, then_us32);
}

// ★ 检查 I²C 扫描中是否看见某地址
bool i2cAddressSeen(uint8_t address) {
  if (!state.i2c_scan_done || address > 0x7F) return false;
  if (address < 0x40) {
    return (state.i2c_scan_bitmap_lo & (1ULL << address)) != 0;
  }
  return (state.i2c_scan_bitmap_hi & (1ULL << (address - 0x40))) != 0;
}

// Probe each model using its own register map and identity check.
// The 36-byte C3 META packet carries HallUnits variant (3 for MMC5983MA).
bool tryHallAddress(uint8_t address) {
  bool ok = false;
  if (address == 0x30) {
    ok = hallMmc.begin(hallBus, address);
    state.hall_is_mmc = ok;
    state.hall_variant = ok ? HallUnits::MMC5983MA : 0;
    state.hall_manufacturer_lsb = 0;
    state.hall_manufacturer_msb = 0;
    state.hall_device_id = hallMmc.productId();
    state.hall_init_error = static_cast<uint8_t>(hallMmc.lastInitError());
    // Measure the bridge offset once, right after init. This pairs a manual
    // SET pulse with a manual RESET pulse (each followed by TM_M) and leaves
    // the chip back in continuous mode.
    state.hall_off[0] = state.hall_off[1] = state.hall_off[2] = 0;
    state.hall_off_valid = false;
    state.hall_off_fail = 0;
    if (ok) {
      Mmc5983ma::Offset off{};
      if (hallMmc.measureSetReset(off, /*restoreContinuous=*/true)) {
        state.hall_off[0] = off.x;
        state.hall_off[1] = off.y;
        state.hall_off[2] = off.z;
        state.hall_off_valid = true;
      } else {
        state.hall_off_fail = hallMmc.lastFailCode();
      }
    }
  } else {
    ok = hallTmag.begin(hallBus, address, HALL_AVG_CODE, false);
    state.hall_is_mmc = false;
    state.hall_variant = ok ? hallTmag.variant() : 0;
    state.hall_manufacturer_lsb = hallTmag.manufacturerLsb();
    state.hall_manufacturer_msb = hallTmag.manufacturerMsb();
    state.hall_device_id = hallTmag.deviceIdRaw();
    state.hall_init_error = static_cast<uint8_t>(hallTmag.lastInitError());
    // No additive-offset calibration exists for this part.
    state.hall_off[0] = state.hall_off[1] = state.hall_off[2] = 0;
    state.hall_off_valid = true;
    state.hall_off_fail = 0;
  }
  if (!ok) return false;
  state.hall_i2c_address = address;
  state.hall_init_error = 0;
  state.hall_consecutive_read_errors = 0;
  state.hall_last = 0;
  state.h = Tmag5273::Sample{};
  state.recover_bits |= BrushProtocol::STATUS_I2C_RECOVERED;
  return true;
}

// Both models expose the same C3 link sample fields, but not the same units.
bool readHallSample(Tmag5273::Sample& out, bool& fresh) {
  fresh = false;
  if (!state.hall_is_mmc) return hallTmag.readSample(out, fresh);
  Mmc5983ma::Sample mmc{};
  if (!hallMmc.readSample(mmc, fresh)) return false;
  if (fresh) {
    out.temp_raw = mmc.temp_raw;
    // Subtract the chip-level bridge offset so downstream sees B, not B + c.
    out.x_raw = static_cast<int16_t>(mmc.x_raw - state.hall_off[0]);
    out.y_raw = static_cast<int16_t>(mmc.y_raw - state.hall_off[1]);
    out.z_raw = static_cast<int16_t>(mmc.z_raw - state.hall_off[2]);
    out.conv_status = mmc.conv_status;
    out.device_status = mmc.device_status;
  }
  return true;
}

bool initHall(bool recover_bus = true) {
  if (recover_bus) recoverI2CBus(true);

  state.hall_i2c_address = 0;
  state.hall_is_mmc = false;
  state.hall_variant = 0;
  state.hall_init_error = 0;
  state.hall_manufacturer_lsb = 0;
  state.hall_manufacturer_msb = 0;
  state.hall_device_id = 0;

  bool any_candidate_ack = false;
  for (size_t i = 0; i < HALL_ADDR_COUNT; ++i) {
    any_candidate_ack |= i2cAddressSeen(HALL_ADDRS[i]);
  }

  // First try ACKed addresses, then retry unseen candidates once for
  // sensors that finished powering up after the one-time bus scan.
  for (uint8_t pass = 0; pass < 2; ++pass) {
    for (size_t i = 0; i < HALL_ADDR_COUNT; ++i) {
      const uint8_t addr = HALL_ADDRS[i];
      const bool seen = i2cAddressSeen(addr);
      if ((pass == 0 && !seen) || (pass == 1 && seen)) continue;
      if (tryHallAddress(addr)) return true;
    }
  }

  if (state.i2c_scan_done && !any_candidate_ack) {
    state.hall_init_error =
        static_cast<uint8_t>(Tmag5273::InitError::NO_CANDIDATE_ACK);
  }
  return false;
}

bool initImu() {
  digitalWrite(IMU_CS, HIGH);
  delay(2);
  const bool ok = imu.begin(imuBus, IMU_CS, SPI_HZ);
  if (ok) {
    state.imu_fail_streak = 0;
    state.imu_last = 0;
    state.recover_bits |= BrushProtocol::STATUS_SPI_RECOVERED;
    state.spi_recovered_since_last_frame = true;
  }
  return ok;
}

void maybeRetrySensors(uint32_t now) {
  if (!state.hall_ready && static_cast<int32_t>(now - state.hall_retry_at) >= 0) {
    ++state.hall_reinits;
    const bool recovered = initHall(true);
    state.hall_ready = recovered;
    state.hall_retry_at = now + SENSOR_RETRY_US;
    if (recovered) {
      ++state.hall_recoveries;
    }
  }
  if (!state.imu_ready && static_cast<int32_t>(now - state.imu_retry_at) >= 0) {
    ++state.imu_reinits;
    const bool recovered = initImu();
    state.imu_ready = recovered;
    state.imu_retry_at = now + SENSOR_RETRY_US;
    if (recovered) {
      ++state.imu_recoveries;
    }
  }
}

void sampleSensors(uint32_t scheduled, bool overrun) {
  ++state.sample_count;
  Sample out{};
  out.frame_id = state.frame_id++;
  out.sensor_time_us32 = scheduled;
  out.drop_flags = overrun ? static_cast<uint32_t>(BrushProtocol::DROP_SCHED_OVERRUN) : 0u;
  out.status = BrushProtocol::STATUS_STREAMING | state.recover_bits;
  state.recover_bits = 0;
  if (state.hall_ready) {
    out.status |= BrushProtocol::STATUS_HALL_PRESENT;
    Tmag5273::Sample value{};
    bool fresh = false;
    const uint32_t hall_check_before_us = static_cast<uint32_t>(esp_timer_get_time());
    const bool should_read =
        hallIrqFlag || ageUs(hall_check_before_us, state.hall_last) >= PERIOD_US;

    if (should_read) {
      if (readHallSample(value, fresh)) {
        // A register read with no new conversion is neither a valid sample
        // nor a bus fault. Retain the previous measurement timestamp.
        if (fresh) {
          state.h = value;
          state.hall_last = static_cast<uint32_t>(esp_timer_get_time());
        }
        state.hall_consecutive_read_errors = 0;
        hallIrqFlag = false;
      } else {
        ++state.hall_errors;
        out.drop_flags |= BrushProtocol::DROP_HALL_READ_FAIL;
        if (++state.hall_consecutive_read_errors >= 3) {
          state.hall_ready = false;
          state.hall_consecutive_read_errors = 0;
          state.hall_retry_at = static_cast<uint32_t>(esp_timer_get_time()) + SENSOR_RETRY_US;
        }
      }
    }

    const uint32_t hall_check_after_us = static_cast<uint32_t>(esp_timer_get_time());
    // Retain the legacy TMAG5273 all-zero fault guard. MMC5983MA's centered
    // signed output CAN legitimately be all zero in a near-zero field.
    const bool hall_value_plausible = state.hall_is_mmc ||
        !(state.h.x_raw == 0 && state.h.y_raw == 0 && state.h.z_raw == 0);
    if (ageUs(hall_check_after_us, state.hall_last) <= MAX_STALE_US && hall_value_plausible) {
      out.status |= BrushProtocol::STATUS_HALL_VALID;
      // MMC STATUS bit 1 means temperature ready, not a diagnostic alert.
      if (!state.hall_is_mmc && (state.h.conv_status & 0x02))
        out.status |= BrushProtocol::STATUS_HALL_DIAG;
      // An MMC whose bridge offset could not be measured is reporting B + c;
      // flag it so the host knows the values are uncompensated.
      if (state.hall_is_mmc && !state.hall_off_valid)
        out.status |= BrushProtocol::STATUS_HALL_DIAG;
      if (abs(state.h.x_raw) > 31000 || abs(state.h.y_raw) > 31000 ||
          abs(state.h.z_raw) > 31000) out.status |= BrushProtocol::STATUS_HALL_NEAR_SAT;
    } else if (ageUs(hall_check_after_us, state.hall_last) > MAX_STALE_US) {
      out.drop_flags |= BrushProtocol::DROP_HALL_STALE;
    } else {
      out.drop_flags |= BrushProtocol::DROP_HALL_READ_FAIL;
    }
  } else {
    out.drop_flags |= BrushProtocol::DROP_HALL_STALE;
  }
  if (state.imu_ready) {
    out.status |= BrushProtocol::STATUS_IMU_PRESENT;
    Lsm6dsr::Sample value{};
    bool fresh = false;
    if (imu.readSample(value, fresh)) {
      if (fresh) {
        state.i = value;
        state.imu_last = static_cast<uint32_t>(esp_timer_get_time());
        out.status |= BrushProtocol::STATUS_IMU_FRESH;
      }
      state.imu_consecutive_read_errors = 0;
    } else {
      ++state.imu_errors;
      out.drop_flags |= BrushProtocol::DROP_IMU_READ_FAIL;
      if (++state.imu_consecutive_read_errors >= 3) {
        state.imu_ready = false;
        state.imu_consecutive_read_errors = 0;
        state.imu_retry_at = static_cast<uint32_t>(esp_timer_get_time()) + SENSOR_RETRY_US;
      }
    }

    const uint32_t imu_check_us = static_cast<uint32_t>(esp_timer_get_time());
    // Previously the code only set IMU_FRESH, never IMU_VALID. That suppressed
    // S3 Mahony fusion and permanently held quaternion at its reset value.
    const uint32_t imu_bits = BrushSensors::imuValidityBits(
        state.imu_ready, (out.status & BrushProtocol::STATUS_IMU_FRESH) != 0,
        imu_check_us, state.imu_last, MAX_STALE_US);
    out.status = (out.status & ~(BrushProtocol::STATUS_IMU_VALID |
                                BrushProtocol::STATUS_IMU_FRESH)) | imu_bits;
    if (!(imu_bits & BrushProtocol::STATUS_IMU_VALID)) {
      out.drop_flags |= BrushProtocol::DROP_IMU_STALE;
    }
  } else {
    out.drop_flags |= BrushProtocol::DROP_IMU_STALE;
  }

  // This C3 node only samples raw sensors. Only the S3 Mahony fusion may
  // assert STATUS_POSE_VALID/STATUS_POSE_YAW_RELATIVE after a real update.
  if (state.i2c_recovered_since_last_frame) out.status |= BrushProtocol::STATUS_I2C_RECOVERED;
  if (state.spi_recovered_since_last_frame) out.status |= BrushProtocol::STATUS_SPI_RECOVERED;

  // Without these ages S3 mapped every Hall/IMU timestamp as zero. Use a
  // 0xffff sentinel until each sensor has produced its first valid sample.
  const uint32_t stamp_now = static_cast<uint32_t>(esp_timer_get_time());
  out.hall_age_us = age16(stamp_now, state.hall_last);
  out.imu_age_us = age16(stamp_now, state.imu_last);
  out.hx = state.h.x_raw;
  out.hy = state.h.y_raw;
  out.hz = state.h.z_raw;
  out.ht = state.h.temp_raw;
  out.hall_conv = state.h.conv_status;
  out.hall_device = state.h.device_status;
  out.it = state.i.temp_raw;
  out.gx = state.i.gx_raw;
  out.gy = state.i.gy_raw;
  out.gz = state.i.gz_raw;
  out.ax = state.i.ax_raw;
  out.ay = state.i.ay_raw;
  out.az = state.i.az_raw;
  out.imu_status = state.i.status;

  // Per-sample Serial prints were removed: at 200 Hz a single printf takes
  // ~4 ms on the 115200 debug port and starved sampling/BLE notifications.

  fifoPush(out, static_cast<uint32_t>(esp_timer_get_time()));
}

#if defined(BRUSH_LINK_BLE)
volatile bool subscribed = false;
volatile bool ble_connected = false;
volatile uint16_t ble_handle = 0xffff;
NimBLECharacteristic* dataChar = nullptr;

#pragma pack(push, 1)
struct TimeResponse {
  uint32_t nonce;
  uint64_t c3_rx_us;
  uint64_t c3_tx_us;
};
#pragma pack(pop)
static_assert(sizeof(TimeResponse) == 20, "must fit the default ATT MTU of 23");


class ServerCallbacks : public NimBLEServerCallbacks {
  void onConnect(NimBLEServer* server, NimBLEConnInfo& conn) override {
    ble_connected = true;
    ble_handle = conn.getConnHandle();
    server->updateConnParams(conn.getConnHandle(), 14, 15, 0, 160);
    server->setDataLen(conn.getConnHandle(), 251);
  }
  void onDisconnect(NimBLEServer*, NimBLEConnInfo&, int) override {
    ble_connected = false;
    subscribed = false;
    ble_handle = 0xffff;
    NimBLEDevice::startAdvertising();
  }
};
class CharCallbacks : public NimBLECharacteristicCallbacks {
  void onSubscribe(NimBLECharacteristic*, NimBLEConnInfo&, uint16_t code) override {
    subscribed = (code & 1) != 0;
  }
};
class ClockCallbacks : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic* characteristic, NimBLEConnInfo& peer) override {
    // The BLE stack owns the callback; do no blocking IO or sensor processing.
    const uint64_t t_rx = static_cast<uint64_t>(esp_timer_get_time());
    const std::string value = characteristic->getValue();
    if (value.size() != sizeof(uint32_t)) return;
    uint32_t nonce = 0;
    memcpy(&nonce, value.data(), sizeof(nonce));
    TimeResponse response{};
    response.nonce = nonce;
    response.c3_rx_us = t_rx;
    response.c3_tx_us = static_cast<uint64_t>(esp_timer_get_time());
    // A 20-byte reply also works when MTU=23; this does NOT solve the
    // 60-byte minimum MTU needed for a normal C3 sample packet.
    (void)characteristic->notify(
        reinterpret_cast<const uint8_t*>(&response), sizeof(response),
        peer.getConnHandle());
  }
};
ServerCallbacks serverCallbacks;
CharCallbacks charCallbacks;
ClockCallbacks clockCallbacks;

void initTransport() {
  Serial.println("  NimBLEDevice::init()...");
  NimBLEDevice::init(BLE_NAME);
  Serial.println("  NimBLEDevice::setMTU(247)...");
  NimBLEDevice::setMTU(247);
  Serial.println("  NimBLEDevice::setPower(-6)...");
  NimBLEDevice::setPower(-6); // Lower TX power until a real RSSI/link test says otherwise.
  Serial.println("  NimBLEDevice::createServer()...");
  NimBLEServer* server = NimBLEDevice::createServer();
  Serial.println("  server->setCallbacks()...");
  server->setCallbacks(&serverCallbacks, false);
  Serial.println("  server->createService()...");
  NimBLEService* svc = server->createService(BLE_SERVICE);
  Serial.println("  svc->createCharacteristic()...");
  dataChar = svc->createCharacteristic(BLE_DATA_CHAR, NIMBLE_PROPERTY::NOTIFY);
  Serial.println("  dataChar->setCallbacks()...");
  dataChar->setCallbacks(&charCallbacks);
  NimBLECharacteristic* clockChar = svc->createCharacteristic(
      BLE_TIME_CHAR, NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::NOTIFY);
  clockChar->setCallbacks(&clockCallbacks);
  Serial.println("  svc->start()...");
  svc->start();
  Serial.println("  NimBLEDevice::getAdvertising()...");
  NimBLEAdvertising* adv = NimBLEDevice::getAdvertising();
  Serial.println("  adv->addServiceUUID()...");
  adv->addServiceUUID(BLE_SERVICE);
  // NimBLE-Arduino 2.x does NOT advertise the GATT device name by default.
  // Both the 128-bit UUID and the local name may not fit the 31-byte primary
  // ADV frame; put the name in the scan response for PC Bleak name discovery.
  adv->enableScanResponse(true);
  adv->setName(BLE_NAME);
  Serial.println("  adv->setMinInterval(160), setMaxInterval(240)...");
  adv->setMinInterval(160);
  adv->setMaxInterval(240);
  Serial.println("  NimBLEDevice::startAdvertising()...");
  NimBLEDevice::startAdvertising();
  Serial.println("  Advertising STARTED!");
  
  // Verify
  delay(100);
  bool isAdv = NimBLEDevice::getAdvertising()->isAdvertising();
  Serial.printf("  Is advertising: %s\n", isAdv ? "YES" : "NO");
  Serial.printf("  Service UUID: %s\n", BLE_SERVICE);
  Serial.printf("  Device name: %s\n", BLE_NAME);
}

bool transportReady() {
  return subscribed && ble_connected && ble_handle != 0xffff;
}

size_t transportMaxPayload() {
  if (!transportReady()) return 0;
  NimBLEServer* server = NimBLEDevice::getServer();
  const uint16_t mtu = server ? server->getPeerMTU(ble_handle) : 0;
  return mtu >= 3 ? static_cast<size_t>(mtu - 3) : 0;
}

bool transportSend(const uint8_t* bytes, size_t len) {
  return transportReady() && len <= transportMaxPayload() &&
         dataChar->notify(bytes, len);
}
#elif defined(BRUSH_LINK_WIFI)
WiFiUDP udp;
uint32_t wifi_retry_at = 0;
#ifdef EBRUSH_WIFI_PC_DIRECT
WiFiUDP timeUdp;
bool time_udp_started = false;
#pragma pack(push, 1)
struct WifiTimeResponse {
  uint32_t nonce;
  uint64_t c3_rx_us;
  uint64_t c3_tx_us;
};
#pragma pack(pop)
static_assert(sizeof(WifiTimeResponse) == 20, "UDP sync layout");
#endif

void initTransport() {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.setSleep(true);
  esp_wifi_set_ps(WIFI_PS_MIN_MODEM);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
}

void manageTransport(uint32_t now) {
  if (WiFi.status() == WL_CONNECTED) {
#ifdef EBRUSH_WIFI_PC_DIRECT
    if (!time_udp_started) {
      timeUdp.begin(WIFI_SYNC_PORT);
      time_udp_started = true;
    }
#endif
    return;
  }
#ifdef EBRUSH_WIFI_PC_DIRECT
  if (time_udp_started) { timeUdp.stop(); time_udp_started = false; }
#endif
  if (static_cast<int32_t>(now - wifi_retry_at) >= 0) {
    wifi_retry_at = now + 3000000u;
    WiFi.reconnect();
  }
}

bool transportReady() { return WiFi.status() == WL_CONNECTED; }
size_t transportMaxPayload() { return MAX_PACKET; }
bool transportSend(const uint8_t* bytes, size_t len) {
  if (!transportReady() || !udp.beginPacket(IPAddress(
      WIFI_HOST_IP[0], WIFI_HOST_IP[1], WIFI_HOST_IP[2], WIFI_HOST_IP[3]), WIFI_PORT)) return false;
  if (udp.write(bytes, len) != len) { udp.endPacket(); return false; }
  return udp.endPacket() == 1;
}
#ifdef EBRUSH_WIFI_PC_DIRECT
void processWifiTimeSync() {
  if (!time_udp_started) return;
  const int length = timeUdp.parsePacket();
  if (length == 0) return;
  const uint64_t t_rx = static_cast<uint64_t>(esp_timer_get_time());
  if (length == 4) {
    uint32_t nonce = 0;
    if (timeUdp.read(reinterpret_cast<uint8_t*>(&nonce), sizeof(nonce)) == 4) {
      WifiTimeResponse reply{};
      reply.nonce = nonce;
      reply.c3_rx_us = t_rx;
      reply.c3_tx_us = static_cast<uint64_t>(esp_timer_get_time());
      if (timeUdp.beginPacket(timeUdp.remoteIP(), timeUdp.remotePort())) {
        (void)timeUdp.write(reinterpret_cast<const uint8_t*>(&reply), sizeof(reply));
        (void)timeUdp.endPacket();
      }
    }
  }
  while (timeUdp.available() > 0) (void)timeUdp.read();
}
#endif
#endif

void maybeSend(uint32_t now) {
#if defined(BRUSH_LINK_WIFI)
  manageTransport(now);
#endif
  if (!transportReady()) {
    if (fifo_size) fifoClear(); // Never replay old movements after reconnection.
    return;
  }
  const size_t cap = transportMaxPayload();
  const size_t fit = cap > sizeof(Header) + 2 ?
      (cap - sizeof(Header) - 2) / sizeof(Sample) : 0;
  if (!fit) {
    if (fifo_size) fifoClear();
    return;
  }

  // Bound sender work to ONE notification/UDP packet per loop iteration.
  const size_t n = (fit > MAX_SAMPLES) ? MAX_SAMPLES : fit;
  if (fifo_size >= n || (fifo_size && (now - fifo_oldest_at >= 20000u))) {
    Sample batch[MAX_SAMPLES];
    const size_t count = fifo_size < n ? fifo_size : n;
    for (size_t i = 0; i < count; ++i) batch[i] = fifo[(fifo_head + i) % RING_SIZE];
    const size_t size = make_packet(TYPE_SAMPLES, state.packet_seq++, batch,
      static_cast<uint16_t>(count * sizeof(Sample)), static_cast<uint8_t>(count),
      wire, sizeof(wire));
    if (size && transportSend(wire, size)) {
      fifoDrop(count);
    } else if (fifo_size && now - fifo_oldest_at > 100000u) {
      fifoDrop(1);
      ++state.transport_drops;
    }
  }
  if (static_cast<int32_t>(now - state.next_meta) >= 0) {
    Meta meta{};
    meta.boot_id = state.boot_id;
    meta.sample_count = state.sample_count;
    meta.transport_drops = state.transport_drops;
    meta.hall_errors = state.hall_errors;
    meta.imu_errors = state.imu_errors;
    meta.hall_reinits = state.hall_reinits;
    meta.imu_reinits = state.imu_reinits;
    meta.last_sensor_time_us32 = state.last_sample_tick;
    meta.hall_variant = state.hall_variant;
    meta.imu_whoami = imu.whoAmI();
    // ★ V1.1 扩展诊断字段 (兼容旧版 Meta 结构, 新字段追加在后, S3 端可选解析)
    // 这里复用 reserved 字段传递部分诊断信息
#ifdef BRUSH_LINK_BLE
    meta.transport_id = 1;
#else
    meta.transport_id = 2;
#endif
    const size_t size = make_packet(TYPE_META, state.packet_seq++, &meta,
      sizeof(meta), 1, wire, sizeof(wire));
    const bool sent = size && transportSend(wire, size);
    // Keep failed metadata retries bounded; a congested link must not
    // force the C3 to build and send metadata on every 1ms scheduler tick.
    state.next_meta = now + (sent ? 1000000u : 200000u);
  }
}
} // namespace

// LED 心跳：GPIO8 (ESP32-C3-DevKitM-1 板载蓝 LED)
constexpr int LED_PIN = 8;
uint32_t next_led_toggle = 0;
bool led_state = false;

void setup() {
  // Add Serial for debug (USB CDC when ARDUINO_USB_CDC_ON_BOOT=1)
  Serial.begin(115200);
  delay(1000);
  Serial.println("\n=== C3 BLE Peripheral Starting ===");

  // Keep the C3 at the lowest CPU rate used by this 200Hz firmware.
  setCpuFrequencyMhz(80);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
  Serial.println("LED pin init done");

  pinMode(IMU_CS, OUTPUT);
  digitalWrite(IMU_CS, HIGH);
  Serial.println("IMU CS init done");

  hallBus.begin(HALL_SDA, HALL_SCL, I2C_HZ);
  hallBus.setTimeOut(6);
  Serial.println("Hall I2C bus init done");

  imuBus.begin(IMU_SCK, IMU_MISO, IMU_MOSI, IMU_CS);
  Serial.println("IMU SPI bus init done");

  state.boot_id = esp_random();
  Serial.printf("Boot ID: %u\n", state.boot_id);

  // ★ 启动时先释放潜在卡死的 SDA, 再在生产 I²C 速率下扫描一次
  //    扫描结果持久保存在 state, 并通过每个 HEALTH/META 包重复上报
  recoverI2CBus(false);
  runI2CScanOnce();

  Serial.println("Initializing Hall sensor...");
  state.hall_ready = initHall(false); // 已在 recoverI2CBus 中恢复总线
  Serial.printf("Hall ready: %s\n", state.hall_ready ? "YES" : "NO");
  if (state.hall_ready) {
    Serial.printf("  Hall I2C addr: 0x%02X, model: %s, variant: %u\n",
        state.hall_i2c_address, state.hall_is_mmc ? "MMC5983MA" : "TMAG5273",
        state.hall_variant);
  } else {
    Serial.printf("  Hall init error: %u; MMC 0x30 ID: 0x%02X; scan 0x30: %s\n",
        state.hall_init_error, state.hall_device_id,
        i2cAddressSeen(0x30) ? "ACK" : "NO ACK");
  }

  Serial.println("Initializing IMU...");
  state.imu_ready = initImu();
  Serial.printf("IMU ready: %s\n", state.imu_ready ? "YES" : "NO");
  if (state.imu_ready) {
    Serial.printf("  IMU WHO_AM_I: 0x%02X\n", imu.whoAmI());
  }

  const uint32_t now = static_cast<uint32_t>(esp_timer_get_time());
  state.hall_retry_at = now + SENSOR_RETRY_US;
  state.imu_retry_at = now + SENSOR_RETRY_US;
  state.next_sample = now + PERIOD_US;
  state.next_meta = now + 1000000u;
  next_led_toggle = now + 500000; // 0.5s 第一次翻转

  Serial.println("Initializing BLE transport...");
  initTransport();
  Serial.println("Setup complete!");
}

void loop() {
  uint32_t now = static_cast<uint32_t>(esp_timer_get_time());
  if (static_cast<int32_t>(now - next_led_toggle) >= 0) {
    led_state = !led_state;
    digitalWrite(LED_PIN, led_state);
    next_led_toggle = now + 500000; // 1Hz 闪烁
  }
  maybeRetrySensors(now);
  if (static_cast<int32_t>(now - state.next_sample) >= 0) {
    const bool overrun = static_cast<uint32_t>(now - state.next_sample) > 3u * PERIOD_US;
    if (overrun) state.next_sample = now;
    const uint32_t tick = state.next_sample;
    state.next_sample += PERIOD_US;
    sampleSensors(tick, overrun);
  }
  maybeSend(static_cast<uint32_t>(esp_timer_get_time()));
#ifdef EBRUSH_WIFI_PC_DIRECT
  processWifiTimeSync();
#endif
  // Keep idle slots available to the BLE stack and Wi-Fi power-save logic.
  const uint32_t left = state.next_sample - static_cast<uint32_t>(esp_timer_get_time());
  if (left > 1800u && left < 100000u) delay(1);
  else delay(0);
}
