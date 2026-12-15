/*
 * BabyBand / Baby Guardian — Room Unit (Second ESP32 — Native BLE Server)
 * Architecture: v2.0 Direct Native ESP32-to-ESP32 BLE (No HC-05, No UART)
 * Target: Arduino-ESP32 Core 3.3.x
 *
 * Pinout:
 *   Red LED         -> GPIO 25 (+ 220-330 ohm resistor to GND)
 *   Yellow LED      -> GPIO 26 (+ 220-330 ohm resistor to GND)
 *   Green LED       -> GPIO 27 (+ 220-330 ohm resistor to GND)
 *   Active Buzzer   -> GPIO 32 (Buzzer +; Buzzer - to GND)
 *   ACK Button      -> GPIO 18 (INPUT_PULLUP, active-LOW to GND)
 *   ARM Btn/Switch  -> GPIO 19 (INPUT_PULLUP, active-LOW to GND)
 *   Optional Mic AO -> GPIO 34 (ADC1_CH6, disabled by default: LOCAL_MIC = false)
 *
 * Direct BLE Protocol (GATT Server):
 *   Advertised Name : "BabyGuardian-Room"
 *   Service UUID    : 0xFFE0
 *   Char UUID       : 0xFFE1 (PROPERTY_WRITE | PROPERTY_NOTIFY + BLE2902)
 *   RX Lines (Write): "OK\n", "FALL\n", "CRY\n"
 *   TX Lines (Notify): "ACK\n" (sent when caregiver presses ACK)
 */

#include <Arduino.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>

// ===================== PIN & HARDWARE CONFIG =====================
static constexpr int LED_RED_PIN       = 25;
static constexpr int LED_YELLOW_PIN    = 26;
static constexpr int LED_GREEN_PIN     = 27;
static constexpr int BUZZER_PIN        = 32;

static constexpr int BTN_ACK_PIN       = 18;
static constexpr int BTN_ARM_PIN       = 19;

// Set true if ARM is an SPST toggle switch (LOW = Armed); false for momentary push-button
static constexpr bool ARM_IS_TOGGLE_SWITCH = false;

// Optional local mic on Room Unit (disabled by default; cry comes from Baby Unit via "CRY\n")
static constexpr bool LOCAL_MIC        = false;
static constexpr int  LOCAL_MIC_PIN    = 34;

// ===================== DIRECT BLE SERVER CONFIG ==================
static const char* BLE_SERVER_NAME     = "BabyGuardian-Room";
static const char* SERVICE_UUID_STR    = "0000ffe0-0000-1000-8000-00805f9b34fb";
static const char* CHAR_UUID_STR       = "0000ffe1-0000-1000-8000-00805f9b34fb";

// ===================== TIMING CONSTANTS ==========================
static constexpr uint32_t LINK_TIMEOUT_MS   = 5000;  // No OK/FALL/CRY for 5 s -> link lost
static constexpr uint32_t CRY_TIMEOUT_MS    = 3500;  // Clear cryActive 3.5 s after last "CRY\n"
static constexpr uint32_t BTN_DEBOUNCE_MS   = 50;
static constexpr uint32_t ADV_RESTART_DELAY = 300;   // Delay before restarting BLE advertising

// ===================== BLE STATE & RX RING BUFFER ================
static BLEServer*         pServer            = nullptr;
static BLECharacteristic* pTxRxChar          = nullptr;
static volatile bool      bleClientConnected = false;
static volatile bool      restartAdvPending  = false;
static volatile uint32_t  disconnectMs       = 0;

static constexpr size_t RX_RING_SIZE = 128;
static volatile char    rxRing[RX_RING_SIZE];
static volatile size_t  rxHead = 0;
static volatile size_t  rxTail = 0;
static char             rxLineBuf[64];
static size_t           rxLineLen = 0;

// ===================== SYSTEM STATE ==============================
static bool     systemArmed       = true;
static bool     hasEverLinked     = false;
static bool     linkAlive         = false;
static uint32_t lastLinkMsgMs     = 0;

static bool     fallAlarmActive   = false;

static bool     cryActive         = false;
static bool     cryMuted          = false;
static uint32_t lastCryMsgMs      = 0;

static bool     linkLossMuted     = false;

struct DebouncedBtn {
  int      pin;
  bool     lastRaw;
  bool     stable;
  uint32_t lastChangeMs;
};

static DebouncedBtn ackBtn = {BTN_ACK_PIN, HIGH, HIGH, 0};
static DebouncedBtn armBtn = {BTN_ARM_PIN, HIGH, HIGH, 0};

// ===================== BLE SERVER CALLBACKS ======================
class RoomServerCallbacks : public BLEServerCallbacks {
  void onConnect(BLEServer* /*server*/) override {
    bleClientConnected = true;
    restartAdvPending  = false;
  }
  void onDisconnect(BLEServer* /*server*/) override {
    bleClientConnected = false;
    disconnectMs       = millis();
    restartAdvPending  = true;
  }
};

class RoomCharCallbacks : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic* pCharacteristic) override {
    String val = pCharacteristic->getValue();
    size_t len = val.length();
    for (size_t i = 0; i < len; ++i) {
      size_t nextHead = (rxHead + 1) % RX_RING_SIZE;
      if (nextHead != rxTail) {
        rxRing[rxHead] = val[i];
        rxHead = nextHead;
      }
    }
  }
};

// ===================== BUTTON HELPER =============================
static bool updateButton(DebouncedBtn& b, uint32_t now, bool& fellEdge) {
  fellEdge = false;
  bool raw = digitalRead(b.pin);
  if (raw != b.lastRaw) {
    b.lastChangeMs = now;
    b.lastRaw = raw;
  }
  if ((now - b.lastChangeMs) >= BTN_DEBOUNCE_MS && raw != b.stable) {
    b.stable = raw;
    if (b.stable == LOW) {
      fellEdge = true;
    }
  }
  return b.stable;
}

// ===================== PROTOCOL HANDLER ==========================
static void handleLine(const char* line, uint32_t now) {
  Serial.print(F("[BLE RX] "));
  Serial.println(line);

  if (strcmp(line, "OK") == 0) {
    hasEverLinked = true;
    linkAlive     = true;
    linkLossMuted = false;
    lastLinkMsgMs = now;
  } else if (strcmp(line, "FALL") == 0) {
    hasEverLinked = true;
    linkAlive     = true;
    linkLossMuted = false;
    lastLinkMsgMs = now;
    if (systemArmed) {
      fallAlarmActive = true;
      Serial.println(F("[ALARM] FALL latched!"));
    } else {
      Serial.println(F("[INFO] FALL received while DISARMED."));
    }
  } else if (strcmp(line, "CRY") == 0) {
    hasEverLinked = true;
    linkAlive     = true;
    linkLossMuted = false;
    lastLinkMsgMs = now;
    lastCryMsgMs  = now;
    if (!cryActive) {
      cryMuted = false;
    }
    cryActive = true;
  } else if (line[0] == 'T' && line[1] == ',') {
    // Display telemetry from the Baby Unit ("T,<g*100>,<mic p2p>,<rssi>").
    // Logged above for the gateway; it proves the link but drives no alarm.
    hasEverLinked = true;
    linkAlive     = true;
    linkLossMuted = false;
    lastLinkMsgMs = now;
  } else {
    Serial.print(F("[WARN] Unknown msg: "));
    Serial.println(line);
  }
}

static void processBleRx(uint32_t now) {
  while (rxTail != rxHead) {
    char c = rxRing[rxTail];
    rxTail = (rxTail + 1) % RX_RING_SIZE;

    if (c == '\r') continue;
    if (c == '\n') {
      rxLineBuf[rxLineLen] = '\0';
      if (rxLineLen > 0) {
        handleLine(rxLineBuf, now);
      }
      rxLineLen = 0;
    } else if (rxLineLen < sizeof(rxLineBuf) - 1) {
      rxLineBuf[rxLineLen++] = c;
    } else {
      rxLineLen = 0;
    }
  }
}

static void onAckPressed() {
  Serial.println(F("[CTRL] ACK pressed -> clearing/muting alarms and sending BLE Notify ACK."));
  fallAlarmActive = false;
  if (cryActive) {
    cryMuted = true;
  }
  if (!linkAlive) {
    linkLossMuted = true;
  }
  if (bleClientConnected && pTxRxChar != nullptr) {
    const char* ackMsg = "ACK\n";
    pTxRxChar->setValue(reinterpret_cast<uint8_t*>(const_cast<char*>(ackMsg)), strlen(ackMsg));
    pTxRxChar->notify();
  }
}

// ===================== OUTPUTS (LEDs & BUZZER) ===================
static void updateOutputs(uint32_t now) {
  bool redOn    = false;
  bool yellowOn = false;
  bool greenOn  = false;
  bool buzzOn   = false;

  if (!systemArmed) {
    greenOn = ((now / 1000) % 2 == 0);
  } else if (fallAlarmActive) {
    bool fastPhase = ((now / 150) % 2 == 0);
    redOn  = fastPhase;
    buzzOn = fastPhase;
  } else if (!linkAlive) {
    yellowOn = ((now / 500) % 2 == 0);
    if (hasEverLinked && !linkLossMuted) {
      uint32_t mod = now % 5000;
      buzzOn = (mod < 120) || (mod >= 220 && mod < 340);
    }
  } else if (cryActive) {
    yellowOn = true;
    greenOn  = true;
    if (!cryMuted) {
      uint32_t mod = now % 2000;
      buzzOn = (mod < 150);
    }
  } else {
    greenOn = true;
  }

  digitalWrite(LED_RED_PIN,    redOn    ? HIGH : LOW);
  digitalWrite(LED_YELLOW_PIN, yellowOn ? HIGH : LOW);
  digitalWrite(LED_GREEN_PIN,  greenOn  ? HIGH : LOW);
  digitalWrite(BUZZER_PIN,     buzzOn   ? HIGH : LOW);
}

// ===================== SETUP & LOOP ==============================
void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println(F("\n=== BabyBand Room Unit (ESP32 Direct BLE Server) ==="));

  pinMode(LED_RED_PIN,    OUTPUT);
  pinMode(LED_YELLOW_PIN, OUTPUT);
  pinMode(LED_GREEN_PIN,  OUTPUT);
  pinMode(BUZZER_PIN,     OUTPUT);
  digitalWrite(LED_RED_PIN,    LOW);
  digitalWrite(LED_YELLOW_PIN, LOW);
  digitalWrite(LED_GREEN_PIN,  LOW);
  digitalWrite(BUZZER_PIN,     LOW);

  pinMode(BTN_ACK_PIN, INPUT_PULLUP);
  pinMode(BTN_ARM_PIN, INPUT_PULLUP);

  // LOCAL_MIC only prepares the ADC. The pin is not read; cry detection stays on the baby unit.
  if (LOCAL_MIC) {
    analogReadResolution(12);
    analogSetPinAttenuation(LOCAL_MIC_PIN, ADC_11db);
  }

  // Initialize native BLE GATT Server (0xFFE0 / 0xFFE1)
  BLEDevice::init(BLE_SERVER_NAME);
  pServer = BLEDevice::createServer();
  pServer->setCallbacks(new RoomServerCallbacks());

  BLEService* pService = pServer->createService(SERVICE_UUID_STR);
  pTxRxChar = pService->createCharacteristic(
      CHAR_UUID_STR,
      BLECharacteristic::PROPERTY_WRITE | BLECharacteristic::PROPERTY_NOTIFY);
  pTxRxChar->addDescriptor(new BLE2902());
  pTxRxChar->setCallbacks(new RoomCharCallbacks());

  pService->start();

  BLEAdvertising* pAdvertising = BLEDevice::getAdvertising();
  pAdvertising->addServiceUUID(SERVICE_UUID_STR);
  pAdvertising->setScanResponse(true);
  BLEDevice::startAdvertising();
  Serial.println(F("[BLE] Advertising as \"BabyGuardian-Room\" (Service 0xFFE0 / Char 0xFFE1)."));

  if (ARM_IS_TOGGLE_SWITCH) {
    systemArmed = (digitalRead(BTN_ARM_PIN) == LOW);
  }
  Serial.println(systemArmed ? F("[STATE] ARMED") : F("[STATE] DISARMED"));
}

void loop() {
  uint32_t now = millis();

  // Restart BLE advertising cleanly after client disconnects
  // disconnectMs is written on the other core and can be slightly ahead of now.
  // A signed delta waits; an unsigned subtract would underflow and skip the delay.
  if (restartAdvPending && static_cast<int32_t>(now - disconnectMs) >= static_cast<int32_t>(ADV_RESTART_DELAY)) {
    restartAdvPending = false;
    BLEDevice::startAdvertising();
    Serial.println(F("[BLE] Baby Unit disconnected — advertising restarted."));
  }

  // Process incoming BLE writes ("OK\n", "FALL\n", "CRY\n")
  processBleRx(now);

  // Evaluate link and cry timeouts
  if (linkAlive && (now - lastLinkMsgMs >= LINK_TIMEOUT_MS)) {
    linkAlive = false;
    Serial.println(F("[LINK] Lost connection to Baby Unit (>5s without message)."));
  }
  if (cryActive && (now - lastCryMsgMs >= CRY_TIMEOUT_MS)) {
    cryActive = false;
    cryMuted  = false;
    Serial.println(F("[CRY] Cleared (timeout)."));
  }

  // Handle ACK & ARM controls
  bool ackPressed = false;
  updateButton(ackBtn, now, ackPressed);
  if (ackPressed) {
    onAckPressed();
  }

  bool armPressed = false;
  bool armLevel = updateButton(armBtn, now, armPressed);
  if (ARM_IS_TOGGLE_SWITCH) {
    bool desired = (armLevel == LOW);
    if (desired != systemArmed) {
      systemArmed = desired;
      if (!systemArmed) fallAlarmActive = false;
      Serial.println(systemArmed ? F("[STATE] ARMED") : F("[STATE] DISARMED"));
    }
  } else if (armPressed) {
    systemArmed = !systemArmed;
    if (!systemArmed) fallAlarmActive = false;
    Serial.println(systemArmed ? F("[STATE] ARMED") : F("[STATE] DISARMED"));
  }

  updateOutputs(now);
}
