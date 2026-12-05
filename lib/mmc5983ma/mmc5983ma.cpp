#include "mmc5983ma.h"

namespace {
constexpr uint8_t REG_DATA = 0x00;
constexpr uint8_t REG_STATUS = 0x08;
constexpr uint8_t REG_CTRL0 = 0x09;
constexpr uint8_t REG_CTRL1 = 0x0A;
constexpr uint8_t REG_CTRL2 = 0x0B;
constexpr uint8_t REG_PRODUCT_ID = 0x2F;
constexpr uint8_t PRODUCT_ID = 0x30;
constexpr uint8_t STATUS_MAG_DONE = 0x01;

// Internal Control 0 (0x09) bits — datasheet Rev A P14.
// The control registers are WRITE-ONLY; reading them back is meaningless.
constexpr uint8_t CTRL0_TM_M = 0x01;      // trigger one measurement
constexpr uint8_t CTRL0_TM_T = 0x02;      // temperature measurement
constexpr uint8_t CTRL0_INT = 0x04;       // INT_meas_done_en
constexpr uint8_t CTRL0_SET = 0x08;       // SET coil pulse
constexpr uint8_t CTRL0_RESET = 0x10;     // RESET coil pulse
constexpr uint8_t CTRL0_AUTO_SR = 0x20;   // periodic SET/RESET
constexpr uint8_t CTRL0_OTP = 0x40;       // OTP reload
constexpr uint8_t CTRL0_OFF = 0x00;

// Internal Control 1 (0x0A) — BW=01, all axes enabled.
constexpr uint8_t CTRL1_BW_200HZ = 0x01;

// Internal Control 2 (0x0B): CMM + EN_PRD + PRD_SET=011 + FREQ=110.
constexpr uint8_t CTRL2_CONTINUOUS = 0xBE;
constexpr uint8_t CTRL2_STOP = 0x00;
}

bool Mmc5983ma::begin(TwoWire& wire, uint8_t address) {
  wire_ = &wire;
  address_ = address;
  product_id_ = 0;
  error_ = InitError::NONE;
  delay(12);  // power-up / OTP load needs approximately 10 ms

  if (!readReg(REG_PRODUCT_ID, product_id_)) {
    error_ = InitError::PRODUCT_ID_READ;
    return false;
  }
  if (product_id_ != PRODUCT_ID) {
    error_ = InitError::PRODUCT_ID_MISMATCH;
    return false;
  }

  // Stop any pre-existing CMM before reconfiguring; use BW=01 (4 ms).
  // MEMSIC Rev A p15-16: BW=01, CM_Freq=110 -> 200 Hz typical.
  if (!writeReg(REG_CTRL2, 0x00) ||
      !writeReg(REG_CTRL1, 0x01)) {
    error_ = InitError::CONFIG_WRITE;
    return false;
  }
  // Restore sensor magnetization, then enable automatic SET/RESET.
  if (!writeReg(REG_CTRL0, 0x08)) {
    error_ = InitError::CONFIG_WRITE;
    return false;
  }
  delay(1);
  if (!writeReg(REG_CTRL0, 0x20) ||
      !writeReg(REG_STATUS, STATUS_MAG_DONE)) {
    error_ = InitError::CONFIG_WRITE;
    return false;
  }
  // En_prd_set=1; PRD_SET=011 (100 measurements); Cmm_en=1;
  // CM_Freq=110 (200 Hz). AUTO_SR_EN in CTRL0 enables the periodic coil pulse.
  if (!writeReg(REG_CTRL2, 0xBE)) {
    error_ = InitError::CONFIG_WRITE;
    return false;
  }
  return true;
}

uint32_t Mmc5983ma::unpack18(const uint8_t* b, uint8_t axis) {
  if (!b || axis > 2) return 0;
  const uint8_t offset = static_cast<uint8_t>(axis * 2);
  const uint8_t low_shift = static_cast<uint8_t>(6 - axis * 2);
  return (static_cast<uint32_t>(b[offset]) << 10) |
         (static_cast<uint32_t>(b[offset + 1]) << 2) |
         ((b[6] >> low_shift) & 0x03u);
}

bool Mmc5983ma::readSample(Sample& out, bool& fresh) {
  fresh = false;
  if (!wire_) return false;
  uint8_t status = 0;
  if (!readReg(REG_STATUS, status)) return false;
  if (!(status & STATUS_MAG_DONE)) return true;

  uint8_t bytes[7] = {};
  if (!readBytes(REG_DATA, bytes, sizeof(bytes))) return false;
  // MMC STATUS is write-1-to-clear; without this, every poll would read as
  // fresh even when the magnetometer has produced no new measurement.
  if (!writeReg(REG_STATUS, STATUS_MAG_DONE)) return false;

  Sample value{};
  value.x_raw = HallUnits::mmc18ToLink16(unpack18(bytes, 0));
  value.y_raw = HallUnits::mmc18ToLink16(unpack18(bytes, 1));
  value.z_raw = HallUnits::mmc18ToLink16(unpack18(bytes, 2));
  value.conv_status = status;
  value.device_status = status;
  out = value;
  fresh = true;
  return true;
}

// Trigger ONE fresh measurement and read it back.
//
// SET (CTRL0=0x08) and RESET (CTRL0=0x10) only flip the AMR bridge polarity;
// they do NOT start a conversion. A separate TM_M (CTRL0=0x01) is required.
// The control registers are write-only, and on this part STATUS bit0 is NOT
// write-1-to-clear: reading the data registers is what clears DONE (measured
// 2026-12-05 — writing 0x01/0x10/0x11 to STATUS leaves it at 0x11, while a
// DATA read drops it to 0x10).
bool Mmc5983ma::measureOnce(int32_t& x, int32_t& y, int32_t& z) {
  uint8_t bytes[7] = {};

  // Drain any stale DONE by reading the data registers.
  if (!readBytes(REG_DATA, bytes, sizeof(bytes))) { fail_code_ = 15; return false; }

  if (!writeReg(REG_CTRL0, CTRL0_TM_M)) { fail_code_ = 13; return false; }

  uint8_t status = 0;
  bool done = false;
  for (int i = 0; i < 150; ++i) {  // up to ~30 ms at 200 us
    if (!readReg(REG_STATUS, status)) { fail_code_ = 11; return false; }
    if (status & STATUS_MAG_DONE) { done = true; break; }
    delayMicroseconds(200);
  }
  if (!done) { fail_code_ = 14; return false; }

  // Reading the data also clears DONE for the next cycle.
  if (!readBytes(REG_DATA, bytes, sizeof(bytes))) { fail_code_ = 15; return false; }
  x = HallUnits::mmc18ToLink16(unpack18(bytes, 0));
  y = HallUnits::mmc18ToLink16(unpack18(bytes, 1));
  z = HallUnits::mmc18ToLink16(unpack18(bytes, 2));
  return true;
}

bool Mmc5983ma::measureSetReset(Offset& out, bool restoreContinuous) {
  out = Offset{};
  offset_ = Offset{};
  fail_code_ = 0;
  if (!wire_) { fail_code_ = 1; return false; }

  // Manual SET/RESET must not race the periodic coil pulse.
  if (!writeReg(REG_CTRL2, CTRL2_STOP)) { fail_code_ = 1; return false; }
  delay(20);  // let the in-flight conversion finish

  // Disable AUTO_SR / OTP re-read so only our explicit pulses drive the coil.
  if (!writeReg(REG_CTRL0, CTRL0_OFF)) { fail_code_ = 2; return false; }
  // BW=01, all three axes enabled.
  if (!writeReg(REG_CTRL1, CTRL1_BW_200HZ)) { fail_code_ = 3; return false; }
  delay(2);

  int32_t sx = 0, sy = 0, sz = 0, rx = 0, ry = 0, rz = 0;
  bool ok = true;

  // SET polarity, then a fresh measurement.
  if (!writeReg(REG_CTRL0, CTRL0_SET)) {
    fail_code_ = 4; ok = false;
  } else {
    delay(2);
    ok = measureOnce(sx, sy, sz);
    if (!ok && fail_code_ == 0) fail_code_ = 5;
  }

  // RESET polarity, then a fresh measurement.
  if (ok) {
    if (!writeReg(REG_CTRL0, CTRL0_RESET)) {
      fail_code_ = 6; ok = false;
    } else {
      delay(2);
      ok = measureOnce(rx, ry, rz);
      if (!ok && fail_code_ == 0) fail_code_ = 7;
    }
  }

  // Always leave the bridge in SET polarity, even on failure.
  (void)writeReg(REG_CTRL0, CTRL0_SET);
  if (restoreContinuous) (void)writeReg(REG_CTRL2, CTRL2_CONTINUOUS);

  if (!ok) return false;

  out.set_x = sx; out.set_y = sy; out.set_z = sz;
  out.rst_x = rx; out.rst_y = ry; out.rst_z = rz;
  out.x = offsetFromPair(sx, rx);
  out.y = offsetFromPair(sy, ry);
  out.z = offsetFromPair(sz, rz);
  out.valid = true;
  offset_ = out;
  return true;
}

bool Mmc5983ma::writeReg(uint8_t reg, uint8_t val) {
  if (!wire_) return false;
  wire_->beginTransmission(address_);
  wire_->write(reg);
  wire_->write(val);
  return wire_->endTransmission(true) == 0;
}

bool Mmc5983ma::readReg(uint8_t reg, uint8_t& val) {
  return readBytes(reg, &val, 1);
}

bool Mmc5983ma::readBytes(uint8_t reg, uint8_t* bytes, size_t n) {
  if (!wire_ || !bytes || n == 0) return false;
  wire_->beginTransmission(address_);
  wire_->write(reg);
  if (wire_->endTransmission(false) != 0) return false;
  const size_t received = wire_->requestFrom(
      static_cast<int>(address_), static_cast<int>(n), static_cast<int>(true));
  if (received != n) {
    while (wire_->available()) (void)wire_->read();
    return false;
  }
  for (size_t i = 0; i < n; ++i) {
    if (!wire_->available()) return false;
    bytes[i] = static_cast<uint8_t>(wire_->read());
  }
  return true;
}
