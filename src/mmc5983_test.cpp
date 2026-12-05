// MMC5983MA SET/RESET additive-offset bring-up (ESP32-C3 USB CDC, 115200).
//
// Runs the manual pairing repeatedly in MANUAL mode (CMM stopped) and reports
// S, R, offset = (S+R)/2 and field = (S-R)/2 per pair. It deliberately does
// NOT restore continuous mode, so failures cannot disturb the acquisition path.
#include <Arduino.h>
#include <Wire.h>
#include "mmc5983ma.h"
#include "node_config.h"
#include "hall_units.h"

TwoWire hallWire(0);
Mmc5983ma sensor;
bool ready = false;
uint32_t nextRetryMs = 0;
uint32_t lastPairMs = 0;
uint32_t pairCount = 0;
float offsetSum[3] = {0, 0, 0};
float fieldSumSq[3] = {0, 0, 0};

void setup() {
  Serial.begin(115200);
  delay(1200);
  Serial.println("=== MMC5983MA SET/RESET pairing (manual mode) ===");
  Serial.printf("SDA=GPIO%d SCL=GPIO%d addr=0x30\n",
                NodeConfig::HALL_SDA, NodeConfig::HALL_SCL);
  hallWire.begin(NodeConfig::HALL_SDA, NodeConfig::HALL_SCL, 100000);
  hallWire.setTimeOut(20);
}

void loop() {
  const uint32_t now = millis();

  if (!ready) {
    if ((int32_t)(now - nextRetryMs) < 0) { delay(10); return; }
    nextRetryMs = now + 2000;
    ready = sensor.begin(hallWire, 0x30);
    Serial.printf("MMC init: %s, ID=0x%02X, error=%u\n",
                  ready ? "OK" : "FAIL", sensor.productId(),
                  static_cast<unsigned>(sensor.lastInitError()));
    if (!ready) { delay(20); return; }
    lastPairMs = now;
  }

  if ((int32_t)(now - lastPairMs) < 500) { delay(10); return; }
  lastPairMs = now;

  Mmc5983ma::Offset off{};
  const bool ok = sensor.measureSetReset(off, /*restoreContinuous=*/false);
  if (!ok) {
    Serial.printf("PAIR FAILED code=%d\n", sensor.lastFailCode());
    return;
  }
  ++pairCount;

  const float lsb = HallUnits::lsbPerMilliTesla(3);
  const int32_t o[3] = {off.x, off.y, off.z};
  const float f[3] = {(off.set_x - off.rst_x) / 2.0f,
                      (off.set_y - off.rst_y) / 2.0f,
                      (off.set_z - off.rst_z) / 2.0f};
  float off_mT[3], fld_mT[3];
  for (int i = 0; i < 3; ++i) {
    off_mT[i] = o[i] / lsb;
    fld_mT[i] = f[i] / lsb;
    offsetSum[i] += off_mT[i];
    fieldSumSq[i] += fld_mT[i] * fld_mT[i];
  }

  Serial.printf("[%2u] S=(%d,%d,%d) R=(%d,%d,%d)\n"
                "     offset=(%.5f,%.5f,%.5f) mT   field=(%.5f,%.5f,%.5f) mT\n",
                (unsigned)pairCount,
                off.set_x, off.set_y, off.set_z,
                off.rst_x, off.rst_y, off.rst_z,
                off_mT[0], off_mT[1], off_mT[2],
                fld_mT[0], fld_mT[1], fld_mT[2]);

  if (pairCount == 1) {
    const float mag = sqrtf(fld_mT[0]*fld_mT[0] + fld_mT[1]*fld_mT[1] +
                            fld_mT[2]*fld_mT[2]);
    if (mag < 0.005f) {
      Serial.println("WARNING: |field| ~ 0 -> SET/RESET not flipping, or shielded");
    }
  }

  if (pairCount % 20 == 0) {
    float oavg[3], frms[3];
    for (int i = 0; i < 3; ++i) {
      oavg[i] = offsetSum[i] / (float)pairCount;
      frms[i] = sqrtf(fieldSumSq[i] / (float)pairCount);
    }
    Serial.printf("STATS n=%u  offset_avg=(%.5f,%.5f,%.5f) mT   "
                  "field_rms=(%.5f,%.5f,%.5f) mT\n",
                  (unsigned)pairCount, oavg[0], oavg[1], oavg[2],
                  frms[0], frms[1], frms[2]);
  }

  delay(2);
}