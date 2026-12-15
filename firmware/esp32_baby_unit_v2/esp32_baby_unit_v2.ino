/*
 * BabyBand / Baby Guardian — Baby Unit (ESP32-D0WD-V3 / NodeMCU-32S)
 * Architecture: v2.0 Direct Native ESP32-to-ESP32 BLE (No HC-05)
 * Target: Arduino-ESP32 Core 3.3.x
 *
 * Pinout:
 *   MPU6050 SDA   -> GPIO 21 (I2C 100 kHz, VCC -> 3V3, AD0 -> GND => 0x68)
 *   MPU6050 SCL   -> GPIO 22
 *   Sound Mic AO  -> GPIO 34 (ADC1_CH6, input-only, VCC -> 3V3)
 *   Demo Fall Btn -> GPIO 0  (Onboard BOOT button, active-LOW)
 *
 * Direct BLE Protocol (Client -> Room Unit ESP32 Server):
 *   Target        : Service UUID 0xFFE0 or Name "BabyGuardian-Room"
 *   Char UUID     : 0xFFE1 (NOTIFY + WRITE-WITH-RESPONSE; never touch FFE2)
 *   TX Lines      : "OK\n" (1000 ms), "FALL\n", "CRY\n" (1000 ms while active),
 *                   "T,<g*100>,<mic p2p>,<rssi dBm>\n" (250 ms, display telemetry only)
 *   RX Lines      : "ACK\n"
 *
 * WARNING: Pressing BOOT (GPIO 0) triggers "FALL\n" and rings the real Room Unit alarm.
 *
 * This image is the flashed v2.0 threshold detector (impact 2.6 g, stillness,
 * mic peak-to-peak). The on-device softmax classifiers are in
 * firmware/esp32_baby_unit_ai and still target the older HC-05 path. They are
 * not compiled into this sketch. The v2.0 room unit accepts OK, FALL, and CRY.
 */

#include <Arduino.h>
#include <Wire.h>
#include <BLEDevice.h>
#include <BLEUtils.h>
#include <BLEScan.h>
#include <BLEClient.h>

// ===================== PIN & HARDWARE CONFIG =====================
static constexpr int I2C_SDA_PIN       = 21;
static constexpr int I2C_SCL_PIN       = 22;
static constexpr int MIC_AO_PIN        = 34;  // ADC1 input-only (safe with BLE)
static constexpr int DEMO_BTN_PIN      = 0;   // Onboard BOOT button (active-LOW)

static constexpr uint8_t MPU_ADDR      = 0x68;
static constexpr uint32_t I2C_CLOCK_HZ = 100000;
static constexpr uint16_t I2C_TIMEOUT  = 50;  // ms

// ===================== DIRECT BLE TARGET CONFIG ==================
static const char* TARGET_NAME         = "BabyGuardian-Room";
static BLEUUID SERVICE_UUID("0000ffe0-0000-1000-8000-00805f9b34fb");
static BLEUUID CHAR_UUID   ("0000ffe1-0000-1000-8000-00805f9b34fb");

// ===================== TIMING & THRESHOLDS =======================
static constexpr uint32_t HEARTBEAT_MS       = 1000;
static constexpr uint32_t CRY_SEND_MS        = 1000;
static constexpr uint32_t FALL_RESEND_MS     = 2000;
static constexpr uint32_t BLE_RECONNECT_MS   = 3000;
static constexpr uint32_t MPU_HEALTH_MS      = 1000;
static constexpr uint32_t BTN_DEBOUNCE_MS    = 50;
static constexpr uint32_t TELEMETRY_MS       = 250;   // "T,..." display telemetry period
static constexpr uint32_t RSSI_POLL_MS       = 1000;  // BLE link RSSI poll period

// Fall detection parameters (tune on real hardware)
static constexpr float    IMPACT_G_THRESH    = 2.6f;   // Impact spike threshold (g)
static constexpr float    STILL_LOW_G        = 0.75f;  // Quiet band lower bound (g)
static constexpr float    STILL_HIGH_G       = 1.25f;  // Quiet band upper bound (g)
static constexpr uint32_t STILLNESS_WIN_MS   = 2000;   // Must stay still for 2.0 s
static constexpr uint32_t FALL_CANDIDATE_MAX = 6000;   // Max wait before canceling candidate

// Cry detection parameters (12-bit ADC: 0..4095; tune to your mic module)
static constexpr uint32_t MIC_WINDOW_MS      = 50;
static constexpr int      CRY_P2P_THRESH     = 650;    // Peak-to-peak ADC delta threshold
static constexpr uint8_t  CRY_TRIGGER_HITS   = 8;      // Consecutive loud windows (~400 ms)
static constexpr uint32_t CRY_HOLD_MS        = 2500;   // Keep cryActive for 2.5 s after last loud hit

// ===================== BLE STATE =================================
static BLEAdvertisedDevice*     targetDevice = nullptr;
static BLEClient*               pClient      = nullptr;
static BLERemoteCharacteristic* pRemoteChar  = nullptr;
static BLEScan*                 pBLEScan     = nullptr;

static volatile bool bleConnected            = false;
static volatile bool doConnect               = false;
static uint32_t      lastScanAttemptMs       = 0;

// Lock-free single-producer/single-consumer ring buffer for BLE notify bytes
static constexpr size_t RX_RING_SIZE = 128;
static volatile char    rxRing[RX_RING_SIZE];
static volatile size_t  rxHead = 0;
static volatile size_t  rxTail = 0;
static char             rxLineBuf[64];
static size_t           rxLineLen = 0;

// ===================== SENSOR & ALARM STATE ======================
enum FallState : uint8_t {
  FALL_IDLE = 0,
  FALL_WAIT_STILLNESS,
  FALL_ALARM_ACTIVE
};

static FallState fallState           = FALL_IDLE;
static uint32_t  fallCandidateMs     = 0;
static uint32_t  stillnessStartMs    = 0;
static uint32_t  lastFallSendMs      = 0;
static bool      mpuHealthy          = false;
static uint32_t  lastMpuHealthMs     = 0;

static bool      cryActive           = false;
static uint8_t   cryLoudCount        = 0;
static uint32_t  lastCryHitMs        = 0;
static uint32_t  lastCrySendMs       = 0;

static uint32_t  lastHeartbeatMs     = 0;

// Display telemetry (never used for alarm decisions)
static float     telPeakG            = NAN;  // sample furthest from 1 g since the last T line
static int       telMaxP2p           = -1;   // loudest mic window since the last T line
static int       telRssi             = 0;    // last link RSSI in dBm; 0 = unknown
static uint32_t  lastTelemetryMs     = 0;
static uint32_t  lastRssiPollMs      = 0;

// Demo button debounce state
static bool      lastBtnRaw          = HIGH;
static bool      btnStableState      = HIGH;
static uint32_t  lastBtnChangeMs     = 0;

// ===================== BLE CALLBACKS =============================
static void notifyCallback(
    BLERemoteCharacteristic* /*pChar*/,
    uint8_t* pData,
    size_t length,
    bool /*isNotify*/) {
  for (size_t i = 0; i < length; ++i) {
    size_t nextHead = (rxHead + 1) % RX_RING_SIZE;
    if (nextHead != rxTail) {
      rxRing[rxHead] = static_cast<char>(pData[i]);
      rxHead = nextHead;
    }
  }
}

class BabyClientCallbacks : public BLEClientCallbacks {
  void onConnect(BLEClient* /*client*/) override {
    bleConnected = true;
  }
  void onDisconnect(BLEClient* /*client*/) override {
    bleConnected = false;
    pRemoteChar  = nullptr;
  }
};

class BabyScanCallbacks : public BLEAdvertisedDeviceCallbacks {
  void onResult(BLEAdvertisedDevice advertisedDevice) override {
    bool matchesService = advertisedDevice.haveServiceUUID() &&
                          advertisedDevice.isAdvertisingService(SERVICE_UUID);
    bool matchesName    = (advertisedDevice.getName() == TARGET_NAME);

    if (matchesService || matchesName) {
      BLEDevice::getScan()->stop();
      if (targetDevice != nullptr) {
        delete targetDevice;
        targetDevice = nullptr;
      }
      targetDevice = new BLEAdvertisedDevice(advertisedDevice);
      doConnect = true;
    }
  }
};

// ===================== BLE HELPERS ===============================
static bool sendBleLine(const char* line, bool logTx = true) {
  if (!bleConnected || pRemoteChar == nullptr) {
    return false;
  }
  size_t len = strlen(line);
  // Write-with-response on 0xFFE1
  pRemoteChar->writeValue(reinterpret_cast<uint8_t*>(const_cast<char*>(line)), len, true);
  if (logTx) {
    Serial.print(F("[BLE TX] "));
    Serial.print(line);
  }
  return true;
}

static bool connectToRoomBle() {
  if (targetDevice == nullptr) return false;

  Serial.print(F("[BLE] Connecting directly to Room ESP32 @ "));
  Serial.println(targetDevice->getAddress().toString());

  if (pClient == nullptr) {
    pClient = BLEDevice::createClient();
    pClient->setClientCallbacks(new BabyClientCallbacks());
  }

  if (!pClient->connect(targetDevice)) {
    Serial.println(F("[BLE] Connect failed."));
    bleConnected = false;
    return false;
  }

  BLERemoteService* pService = pClient->getService(SERVICE_UUID);
  if (pService == nullptr) {
    Serial.println(F("[BLE] Service 0xFFE0 not found."));
    pClient->disconnect();
    return false;
  }

  pRemoteChar = pService->getCharacteristic(CHAR_UUID);
  if (pRemoteChar == nullptr) {
    Serial.println(F("[BLE] Characteristic 0xFFE1 not found."));
    pClient->disconnect();
    return false;
  }

  // Subscribe cleanly via registerForNotify (handles 2-byte CCCD automatically)
  if (pRemoteChar->canNotify()) {
    pRemoteChar->registerForNotify(notifyCallback);
  }

  bleConnected = true;
  Serial.println(F("[BLE] Linked directly to Room ESP32 (0xFFE0 / 0xFFE1)."));
  return true;
}

static void processBleRx() {
  while (rxTail != rxHead) {
    char c = rxRing[rxTail];
    rxTail = (rxTail + 1) % RX_RING_SIZE;

    if (c == '\r') continue;
    if (c == '\n') {
      rxLineBuf[rxLineLen] = '\0';
      if (rxLineLen > 0) {
        Serial.print(F("[BLE RX] "));
        Serial.println(rxLineBuf);
        if (strcmp(rxLineBuf, "ACK") == 0) {
          if (fallState != FALL_IDLE) {
            Serial.println(F("[FALL] Cleared by Room Unit ACK."));
            fallState = FALL_IDLE;
          }
        }
      }
      rxLineLen = 0;
    } else if (rxLineLen < sizeof(rxLineBuf) - 1) {
      rxLineBuf[rxLineLen++] = c;
    }
  }
}

// ===================== MPU6050 & I2C RECOVERY ====================
static bool mpuWriteReg(uint8_t reg, uint8_t val) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(reg);
  Wire.write(val);
  return (Wire.endTransmission() == 0);
}

static bool mpuReadRegs(uint8_t startReg, uint8_t* buf, size_t count) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(startReg);
  if (Wire.endTransmission(false) != 0) {
    return false;
  }
  size_t got = Wire.requestFrom(static_cast<int>(MPU_ADDR), static_cast<int>(count));
  if (got != count) {
    return false;
  }
  for (size_t i = 0; i < count; ++i) {
    buf[i] = Wire.read();
  }
  return true;
}

static void i2cBusClear() {
  Wire.end();
  pinMode(I2C_SDA_PIN, INPUT_PULLUP);
  pinMode(I2C_SCL_PIN, OUTPUT);
  for (int i = 0; i < 9; ++i) {
    digitalWrite(I2C_SCL_PIN, HIGH);
    delayMicroseconds(10);
    digitalWrite(I2C_SCL_PIN, LOW);
    delayMicroseconds(10);
  }
  digitalWrite(I2C_SCL_PIN, HIGH);
  delayMicroseconds(10);
  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  Wire.setClock(I2C_CLOCK_HZ);
  Wire.setTimeOut(I2C_TIMEOUT);
}

static bool initMpu6050() {
  uint8_t who = 0;
  if (!mpuReadRegs(0x75, &who, 1) || (who != 0x68 && who != 0x70 && who != 0x98)) {
    return false;
  }
  if (!mpuWriteReg(0x6B, 0x00)) return false;  // Wake from sleep
  delay(10);
  if (!mpuWriteReg(0x1A, 0x03)) return false;  // DLPF ~44 Hz
  if (!mpuWriteReg(0x1C, 0x10)) return false;  // Accel +/-8g
  if (!mpuWriteReg(0x1B, 0x08)) return false;  // Gyro +/-500 dps
  return true;
}

static void recoverMpu6050() {
  Serial.println(F("[MPU] Fault/sleep detected — recovering I2C bus..."));
  i2cBusClear();
  mpuHealthy = initMpu6050();
  if (mpuHealthy) {
    Serial.println(F("[MPU] Recovered."));
    if (fallState == FALL_WAIT_STILLNESS) {
      stillnessStartMs = millis();
      Serial.println(F("[FALL] Preserved candidate; restarted stillness window."));
    }
  } else {
    Serial.println(F("[MPU] Recovery failed; will retry."));
  }
}

static void updateFallDetector(uint32_t now) {
  if (now - lastMpuHealthMs >= MPU_HEALTH_MS) {
    lastMpuHealthMs = now;
    uint8_t pwr = 0xFF;
    if (!mpuHealthy || !mpuReadRegs(0x6B, &pwr, 1) || (pwr & 0x40)) {
      recoverMpu6050();
      return;
    }
  }

  if (!mpuHealthy) return;

  uint8_t raw[6];
  if (!mpuReadRegs(0x3B, raw, 6)) {
    recoverMpu6050();
    return;
  }

  int16_t ax = static_cast<int16_t>((raw[0] << 8) | raw[1]);
  int16_t ay = static_cast<int16_t>((raw[2] << 8) | raw[3]);
  int16_t az = static_cast<int16_t>((raw[4] << 8) | raw[5]);

  if (ax == 0 && ay == 0 && az == 0) {
    recoverMpu6050();
    return;
  }

  float gx = ax / 4096.0f;
  float gy = ay / 4096.0f;
  float gz = az / 4096.0f;
  float gMag = sqrtf(gx * gx + gy * gy + gz * gz);
  if (isnan(telPeakG) || fabsf(gMag - 1.0f) > fabsf(telPeakG - 1.0f)) {
    telPeakG = gMag;
  }

  switch (fallState) {
    case FALL_IDLE:
      if (gMag >= IMPACT_G_THRESH) {
        fallState        = FALL_WAIT_STILLNESS;
        fallCandidateMs  = now;
        stillnessStartMs = now;
        Serial.printf("[FALL] Impact detected (%.2fg). Checking stillness...\n", gMag);
      }
      break;

    case FALL_WAIT_STILLNESS:
      if (gMag < STILL_LOW_G || gMag > STILL_HIGH_G) {
        stillnessStartMs = now;
      } else if (now - stillnessStartMs >= STILLNESS_WIN_MS) {
        fallState = FALL_ALARM_ACTIVE;
        lastFallSendMs = 0;
        Serial.println(F("[FALL] CONFIRMED! Triggering FALL alarm."));
      }
      if (now - fallCandidateMs >= FALL_CANDIDATE_MAX && fallState == FALL_WAIT_STILLNESS) {
        fallState = FALL_IDLE;
        Serial.println(F("[FALL] Candidate cleared (continuous motion)."));
      }
      break;

    case FALL_ALARM_ACTIVE:
      if (lastFallSendMs == 0 || (now - lastFallSendMs >= FALL_RESEND_MS)) {
        if (sendBleLine("FALL\n")) {
          lastFallSendMs = now;
        }
      }
      break;
  }
}

// ===================== CRY DETECTOR (ADC1 GPIO34) ================
static void updateCryDetector(uint32_t now) {
  static uint32_t winStartMs = 0;
  static int minVal = 4095;
  static int maxVal = 0;

  int sample = analogRead(MIC_AO_PIN);
  if (sample < minVal) minVal = sample;
  if (sample > maxVal) maxVal = sample;

  if (now - winStartMs >= MIC_WINDOW_MS) {
    int p2p = maxVal - minVal;
    if (p2p > telMaxP2p) telMaxP2p = p2p;
    winStartMs = now;
    minVal = 4095;
    maxVal = 0;

    if (p2p >= CRY_P2P_THRESH) {
      if (cryLoudCount < 255) cryLoudCount++;
      lastCryHitMs = now;
      if (cryLoudCount >= CRY_TRIGGER_HITS && !cryActive) {
        cryActive = true;
        lastCrySendMs = 0;
        Serial.printf("[CRY] Active (p2p=%d)\n", p2p);
      }
    } else {
      if (cryLoudCount > 0) cryLoudCount--;
    }
  }

  if (cryActive && (now - lastCryHitMs >= CRY_HOLD_MS)) {
    cryActive = false;
    cryLoudCount = 0;
    Serial.println(F("[CRY] Cleared."));
  }

  if (cryActive && (lastCrySendMs == 0 || (now - lastCrySendMs >= CRY_SEND_MS))) {
    if (sendBleLine("CRY\n")) {
      lastCrySendMs = now;
    }
  }
}

// ===================== DEMO BUTTON (GPIO 0) ======================
static void updateDemoButton(uint32_t now) {
  bool raw = digitalRead(DEMO_BTN_PIN);
  if (raw != lastBtnRaw) {
    lastBtnChangeMs = now;
    lastBtnRaw = raw;
  }
  if ((now - lastBtnChangeMs) >= BTN_DEBOUNCE_MS && raw != btnStableState) {
    btnStableState = raw;
    if (btnStableState == LOW) {
      Serial.println(F("[DEMO] BOOT button pressed -> triggering FALL alarm!"));
      fallState = FALL_ALARM_ACTIVE;
      lastFallSendMs = 0;
    }
  }
}

// ===================== DISPLAY TELEMETRY =========================
// "T,<g*100>,<mic p2p>,<rssi>\n" every 250 ms for the dashboard traces.
// An empty field means "no reading". The Room Unit and the alarm logic
// never act on this line.
static void updateTelemetry(uint32_t now) {
  if (!bleConnected) {
    telRssi = 0;
    return;
  }
  if (now - lastRssiPollMs >= RSSI_POLL_MS) {
    lastRssiPollMs = now;
    telRssi = (pClient != nullptr) ? pClient->getRssi() : 0;
  }
  if (now - lastTelemetryMs < TELEMETRY_MS) return;
  lastTelemetryMs = now;

  char gField[8]    = "";
  char micField[8]  = "";
  char rssiField[8] = "";
  if (!isnan(telPeakG)) {
    int g100 = static_cast<int>(telPeakG * 100.0f + 0.5f);
    if (g100 > 1600) g100 = 1600;
    snprintf(gField, sizeof(gField), "%d", g100);
  }
  if (telMaxP2p >= 0) {
    snprintf(micField, sizeof(micField), "%d", telMaxP2p);
  }
  if (telRssi < 0) {
    snprintf(rssiField, sizeof(rssiField), "%d", telRssi);
  }
  telPeakG  = NAN;
  telMaxP2p = -1;

  char line[32];
  snprintf(line, sizeof(line), "T,%s,%s,%s\n", gField, micField, rssiField);
  sendBleLine(line, false);
}

// ===================== SETUP & LOOP ==============================
void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println(F("\n=== BabyBand Baby Unit (ESP32 Direct BLE Client) ==="));

  pinMode(DEMO_BTN_PIN, INPUT_PULLUP);
  analogReadResolution(12);
  analogSetPinAttenuation(MIC_AO_PIN, ADC_11db);

  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  Wire.setClock(I2C_CLOCK_HZ);
  Wire.setTimeOut(I2C_TIMEOUT);
  mpuHealthy = initMpu6050();
  Serial.println(mpuHealthy ? F("[MPU] Initialized at 0x68.") : F("[MPU] Init failed; will retry."));

  BLEDevice::init("BabyBand-Baby");
  pBLEScan = BLEDevice::getScan();
  pBLEScan->setAdvertisedDeviceCallbacks(new BabyScanCallbacks());
  pBLEScan->setActiveScan(true);
  pBLEScan->setInterval(100);
  pBLEScan->setWindow(99);
}

static volatile bool bleScanActive = false;

static void onBabyScanDone(BLEScanResults) {
  bleScanActive = false;
  if (pBLEScan != nullptr) pBLEScan->clearResults();
}

void loop() {
  uint32_t now = millis();

  if (doConnect) {
    if (bleScanActive && pBLEScan != nullptr) pBLEScan->stop();
    bleScanActive = false;
    doConnect = false;
    connectToRoomBle();
  } else if (!bleConnected && !bleScanActive && (now - lastScanAttemptMs >= BLE_RECONNECT_MS)) {
    lastScanAttemptMs = now;
    Serial.println(F("[BLE] Scanning for BabyGuardian-Room (0xFFE0)..."));
    bleScanActive = pBLEScan->start(3, onBabyScanDone, false);
  }

  processBleRx();
  updateDemoButton(now);
  updateFallDetector(now);
  updateCryDetector(now);

  if (bleConnected && (now - lastHeartbeatMs >= HEARTBEAT_MS)) {
    lastHeartbeatMs = now;
    sendBleLine("OK\n");
  }

  updateTelemetry(now);
}
