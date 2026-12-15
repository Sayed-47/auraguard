# BabyBand / Baby Guardian — Master Project Specification & AI Handoff Document

> **Repository note.** The two sketches in section 7 are also stored, unchanged,
> as `firmware/esp32_baby_unit_v2/esp32_baby_unit_v2.ino` and
> `firmware/esp32_room_unit_v2/esp32_room_unit_v2.ino`. The gateway reads the
> room unit's USB logs with `--protocol esp32-room-v2 --baud 115200`
> (see `docs/PROTOCOL.md`). Section 1 rule 1 concerns the firmware; the
> server-side ChronicCare layer in `server/care/` does not change it.

> **Document Purpose:** Single source of truth for the **BabyBand / Baby Guardian** dual-ESP32 baby-monitor project. Designed to be handed directly to any human engineer or AI agent so they have full context on hardware, electrical safety, direct ESP32-to-ESP32 BLE protocol, state machines, wiring, firmware, and verification status. Update Section 8 (Verification) and Section 9 (Changelog) after every hardware or firmware milestone.

| Field | Value |
| :--- | :--- |
| **Project Name** | BabyBand / Baby Guardian |
| **Document Version** | `v2.0` |
| **Last Updated** | `2026-12-12` |
| **Platform** | Dual ESP32 (`ESP32-D0WD-V3` / `NodeMCU-32S`), Arduino-ESP32 Core `3.3.x` |
| **Architecture** | **Direct Native ESP32-to-ESP32 BLE** (No HC-05 module, no UART bridge — Service `0xFFE0` / Char `0xFFE1`) |
| **Current Status** | **Compiled, flashed and BLE-linked on hardware (`v2.0`, 2026-12-15)** — alarm paths and calibration in Section 8 still pending |

## 1. AI Agent Handoff Rules & Non-Negotiable Constraints

Any engineer or AI agent continuing this project must follow these rules strictly:

1. **Approved Parts Only (No HC-05):** Both units are ESP32 boards with built-in BLE radios. The external BLE `"HC-05"` module and UART bridge (`Serial2` / `GPIO 16–17`) have been **permanently removed** in `v2.0`. Do not reintroduce external Bluetooth modules, displays, or cloud services unless requested.
2. **Protocol Lock (Direct Native BLE):**
   - **Room Unit ESP32** acts as a native **BLE GATT Server (Peripheral)** advertising name `"BabyGuardian-Room"` and Service UUID `0xFFE0`, exposing Characteristic `0xFFE1` (`WRITE` + `NOTIFY` with standard `BLE2902` CCCD).
   - **Baby Unit ESP32** acts as a native **BLE GATT Client (Central)** scanning for Service `0xFFE0` / name `"BabyGuardian-Room"`, subscribing via `registerForNotify()`, and exchanging LF-terminated ASCII lines (`"OK\n"`, `"FALL\n"`, `"CRY\n"`, `"ACK\n"`).
   - **Never touch `0xFFE2`** and **never manually write a 1-byte CCCD value**.
3. **Truthfulness & Test Status:** Clearly distinguish what is **designed/planned** versus **verified on physical hardware**. Never invent part numbers, UUIDs, or bench-test results.
4. **Live Alarm Safety Warning:** Pressing the Baby Unit `BOOT` (`GPIO 0`) demo button—or sending `"FALL\n"`—triggers the **real Room Unit alarm** (Red LED + active buzzer) whenever the Room Unit is armed and linked.
5. **Living Document Rule:** After any pin change, threshold calibration, bug fix, or bench test result, update the affected section(s) and append a dated entry to Section 9 (Changelog).

## 2. Hardware Bill of Materials (BOM) & Power Architecture

### 2.1 Baby Unit (Wearable — ESP32 BLE Client)

| Component | Specification / Role | Power Rail | Notes |
| :--- | :--- | :--- | :--- |
| **Microcontroller** | ESP32 (`ESP32-D0WD-V3` / `NodeMCU-32S`) | USB `5 V` **OR** `VIN` `5.0 V` | Built-in BLE radio acts as **BLE Client** |
| **IMU Sensor** | MPU6050 (`GY-521` breakout) | `3V3` | I2C address `0x68` (`AD0 -> GND`) |
| **Sound Sensor** | Analog mic module (`AO` output) | `3V3` | Feeds `GPIO 34` (`ADC1_CH6`); never power at `5 V` |
| **Demo Fall Button** | Onboard `BOOT` tactile button | `GPIO 0` to `GND` | Active-LOW, `INPUT_PULLUP` |
| **Optional Battery Power** | `2x 18650` cells + `MP1584EN` buck converter | Set to `5.00 V` -> `VIN` | **CRITICAL:** Verify `5.00 V` before connecting; **never** connect USB and buck simultaneously |
| **Recommended Hardening** | `0.1 µF` ceramic cap, soldered headers, short twisted I2C wires | Across MPU6050 `VCC`–`GND` | Prevents I2C `ESP_ERR_INVALID_STATE` / reset glitches |

### 2.2 Room Unit (Base Station — Second ESP32 BLE Server, No HC-05)

> **Architecture Evolution:** Upgraded from Arduino Uno + HC-05 (`v0`) -> Dual ESP32 + HC-05 UART (`v1.0`) -> **Direct Native ESP32-to-ESP32 BLE (`v2.0`)**. Removing the HC-05 eliminates UART wiring, `Serial2` baud mismatches, `TXD` 5 V voltage-divider hazards, and `GPIO 16/17` PSRAM conflicts.

| Component | Specification / Role | Power Rail | Notes |
| :--- | :--- | :--- | :--- |
| **Microcontroller** | Second ESP32 (`ESP32-D0WD-V3` / `NodeMCU-32S`) | USB `5 V` | Built-in BLE radio acts as **BLE GATT Server** |
| **Red LED + Resistor** | Fall alarm indicator + `220–330 Ω` resistor | `GPIO 25` -> `GND` | Fast blink on latched fall alarm |
| **Yellow LED + Resistor** | Cry / Link-loss indicator + `220–330 Ω` resistor | `GPIO 26` -> `GND` | Solid on cry; slow blink on link loss |
| **Green LED + Resistor** | Armed / Link-OK indicator + `220–330 Ω` resistor | `GPIO 27` -> `GND` | Solid when armed & linked; slow blink when disarmed |
| **Active Buzzer** | Audible alarm | `GPIO 32` -> `GND` | Verify current `<= 15–20 mA` (use transistor driver if `> 20 mA` or `5 V` magnetic) |
| **ACK Button** | Momentary push-button | `GPIO 18` to `GND` | `INPUT_PULLUP`; clears/mutes alarm and sends BLE Notify `"ACK\n"` |
| **ARM Switch / Button** | Push-button or SPST toggle switch | `GPIO 19` to `GND` | `INPUT_PULLUP`; configurable via `ARM_IS_TOGGLE_SWITCH` |
| **Optional Local Mic** | Analog sound sensor (`AO`) | `3V3` -> `GPIO 34` | Disabled by default (`LOCAL_MIC = false`) |

## 3. System Architecture & Direct BLE Protocol Specification

### 3.1 System Data Flow Diagram

```mermaid
flowchart LR
    subgraph BABY["Baby Unit (ESP32 — Native BLE Client)"]
        MPU["MPU6050 GY-521 (I2C 100 kHz, GPIO 21/22)"]
        MIC["Sound Sensor AO (ADC1, GPIO 34)"]
        BOOT["BOOT Demo Button (GPIO 0)"]
        B_MCU["Baby ESP32 Firmware"]
        MPU --> B_MCU
        MIC --> B_MCU
        BOOT --> B_MCU
    end

    subgraph ROOM["Room Unit (ESP32 — Native BLE Server)"]
        R_MCU["Room ESP32 Firmware (GATT 0xFFE0 / 0xFFE1)"]
        LEDS["Red / Yellow / Green LEDs (GPIO 25/26/27)"]
        BUZZ["Active Buzzer (GPIO 32)"]
        BTNS["ACK & ARM Controls (GPIO 18/19)"]
        R_MCU --> LEDS
        R_MCU --> BUZZ
        BTNS --> R_MCU
    end

    B_MCU -->|"Direct BLE Write w/ Resp: OK\n, FALL\n, CRY\n"| R_MCU
    R_MCU -->|"Direct BLE Notify: ACK\n"| B_MCU
```

### 3.2 Direct BLE GATT Parameters

| Parameter | Value | Notes |
| :--- | :--- | :--- |
| **Server Advertised Name** | `BabyGuardian-Room` | Advertised directly by Room Unit ESP32 |
| **Discovery Method** | Service UUID `0xFFE0` **or** Name `BabyGuardian-Room` | Zero hardcoded MAC address required (plug-and-play) |
| **Service UUID** | `0000ffe0-0000-1000-8000-00805f9b34fb` (`0xFFE0`) | Kept identical for simplicity & nRF Connect debugging |
| **Characteristic UUID** | `0000ffe1-0000-1000-8000-00805f9b34fb` (`0xFFE1`) | Properties: `PROPERTY_WRITE \| PROPERTY_NOTIFY` + `BLE2902` |
| **Forbidden Actions** | Do not access `0xFFE2`; do not write 1-byte CCCD | Use `registerForNotify()` (Client) and `BLE2902` (Server) |

### 3.3 Wire Protocol (LF-Terminated ASCII Lines)

| Direction | Message | Cadence / Trigger | Receiver Behavior |
| :--- | :--- | :--- | :--- |
| Baby -> Room | `"OK\n"` | Every `1000 ms` while linked | Updates `lastLinkMsgMs`, sets `linkAlive = true`, clears `linkLossMuted` |
| Baby -> Room | `"FALL\n"` | Immediate on confirmed fall or `BOOT` press; repeats every `2000 ms` until ACK | Updates `lastLinkMsgMs`; if `systemArmed`, latches `fallAlarmActive = true` |
| Baby -> Room | `"CRY\n"` | Every `1000 ms` while `cryActive == true` | Updates `lastLinkMsgMs` and `lastCryMsgMs`, sets `cryActive = true` |
| Baby -> Room | `"T,<g*100>,<mic p2p>,<rssi dBm>\n"` | Every `250 ms` while linked | Display telemetry only: logged for the gateway, updates `lastLinkMsgMs`, never changes an alarm. An empty field means no reading |
| Room -> Baby | `"ACK\n"` | Sent immediately via `BLE Notify` on Room `ACK` button press | Clears `fallState` to `FALL_IDLE` on Baby Unit |

### 3.4 Timing & Threshold Constants

| Constant | Unit | Value | Purpose |
| :--- | :--- | :--- | :--- |
| `HEARTBEAT_MS` | Baby | `1000 ms` | `"OK\n"` transmission interval |
| `CRY_SEND_MS` | Baby | `1000 ms` | `"CRY\n"` repeat interval while crying |
| `FALL_RESEND_MS` | Baby | `2000 ms` | `"FALL\n"` retry interval until `"ACK\n"` received |
| `IMPACT_G_THRESH` | Baby | `2.6 g` | Acceleration magnitude spike threshold (bench-tune) |
| `STILL_LOW_G` / `STILL_HIGH_G` | Baby | `0.75 g` – `1.25 g` | Post-impact stillness acceleration band |
| `STILLNESS_WIN_MS` | Baby | `2000 ms` | Required continuous stillness duration to confirm fall |
| `FALL_CANDIDATE_MAX` | Baby | `6000 ms` | Cancels unconfirmed candidate if continuous motion persists |
| `CRY_P2P_THRESH` | Baby | `650` (12-bit ADC) | Peak-to-peak audio delta per `50 ms` window (bench-tune) |
| `CRY_TRIGGER_HITS` | Baby | `8` windows (`~400 ms`) | Consecutive loud windows required to activate cry |
| `CRY_HOLD_MS` | Baby | `2500 ms` | Hold duration after last loud window before clearing cry |
| `LINK_TIMEOUT_MS` | Room | `5000 ms` | Triggers link-loss warning if no valid line arrives |
| `CRY_TIMEOUT_MS` | Room | `3500 ms` | Auto-clears `cryActive` if `"CRY\n"` stops arriving |
| `BTN_DEBOUNCE_MS` | Both | `50 ms` | Software debounce window for `BOOT`, `ACK`, and `ARM` |

## 4. Master Pin Allocation & Electrical Safety Audit (Cross-Check A)

### 4.1 Baby Unit Pin Map

| Signal | ESP32 Pin | Direction / Type | Connected To | Electrical Rule |
| :--- | :--- | :--- | :--- | :--- |
| `I2C_SDA_PIN` | `GPIO 21` | Open-drain I2C (`100 kHz`) | MPU6050 `SDA` | `3.3 V` logic only |
| `I2C_SCL_PIN` | `GPIO 22` | Open-drain I2C (`100 kHz`) | MPU6050 `SCL` | `3.3 V` logic only |
| `MIC_AO_PIN` | `GPIO 34` | `ADC1_CH6` (input-only) | Sound Sensor `AO` | `3.3 V` max; safe with BLE active |
| `DEMO_BTN_PIN` | `GPIO 0` | `INPUT_PULLUP` (active-LOW) | Onboard `BOOT` button | Do not hold LOW during power-on reset |
| Sensor Power | `3V3` / `GND` | Power rail | MPU6050 `VCC`/`GND`/`AD0`, Mic `VCC`/`GND` | Never power sensors from `5 V` |
| Battery Power | `VIN` / `GND` | `5.00 V` input | `MP1584EN` `OUT+` / `OUT-` | **Never** attach while USB is plugged in |

### 4.2 Room Unit Pin Map (Second ESP32 — No HC-05 / No UART Pins Needed)

| Signal | ESP32 Pin | Direction / Type | Connected To | Electrical Rule |
| :--- | :--- | :--- | :--- | :--- |
| `LED_RED_PIN` | `GPIO 25` | Digital `OUTPUT` | `220–330 Ω` -> Red LED -> `GND` | Clean non-strapping GPIO |
| `LED_YELLOW_PIN` | `GPIO 26` | Digital `OUTPUT` | `220–330 Ω` -> Yellow LED -> `GND` | Clean non-strapping GPIO |
| `LED_GREEN_PIN` | `GPIO 27` | Digital `OUTPUT` | `220–330 Ω` -> Green LED -> `GND` | Clean non-strapping GPIO |
| `BUZZER_PIN` | `GPIO 32` | Digital `OUTPUT` | Active Buzzer `+` (`-` to `GND`) | Clean GPIO (no boot pulse); check current `<= 20 mA` |
| `BTN_ACK_PIN` | `GPIO 18` | `INPUT_PULLUP` (active-LOW) | `ACK` button -> `GND` | Clean non-strapping GPIO |
| `BTN_ARM_PIN` | `GPIO 19` | `INPUT_PULLUP` (active-LOW) | `ARM` button/switch -> `GND` | Clean non-strapping GPIO |
| `LOCAL_MIC_PIN` | `GPIO 34` | `ADC1_CH6` (input-only) | Optional local mic `AO` | Disabled by default (`LOCAL_MIC = false`) |

### 4.3 Critical Hardware & Safety Traps Verified

- **3.3 V GPIO Tolerance:** ESP32 GPIOs are **not 5 V tolerant**. Keeping MPU6050 and sound sensor on `3V3` prevents over-voltage on `SDA`, `SCL`, and `GPIO 34`. On GY-521 modules with an onboard 3.3 V LDO, `3.3 V` input yields `~3.1 V` at the MPU6050 IC (within its `2.375–3.46 V` spec).
- **Zero UART / Voltage-Divider Hazard:** Removing the HC-05 eliminates external `TXD`/`RXD` level-shifting risks and frees `GPIO 16/17` completely (fully compatible with both WROOM-32 and WROVER/PSRAM ESP32 boards).
- **Strapping, Flash & Input-Only Pin Audit:** No external peripherals use strapping pins (`0, 2, 5, 12, 15` — only onboard `BOOT` uses `GPIO 0`), SPI flash pins (`6–11`), or `GPIO 14` (boot glitch). Input-only `GPIO 34` is used strictly for analog `AO`, never for outputs or `INPUT_PULLUP` switches.
- **ADC1 vs. ADC2 with BLE:** `GPIO 34` is on `ADC1`, ensuring `analogRead()` works reliably while the ESP32 BLE radio is active (`ADC2` fails when BLE/Wi-Fi is on).
- **Buzzer Current Limit:** Verify your active buzzer draws `<= 15–20 mA` at `3.3 V`; if it is a `5 V` or `> 20 mA` magnetic buzzer, drive it via an NPN transistor/MOSFET rather than directly from `GPIO 32`.
- **Dual-Power Protection:** Never connect USB and the `MP1584EN` `5.0 V` buck output simultaneously on the Baby Unit.

## 5. State Machines, Protocol & Edge-Case Analysis (Cross-Checks B & C)

### 5.1 Baby Unit Fall State Machine & I2C Fault Resilience (v5 Standard)

1. **`FALL_IDLE`:** Samples MPU6050 at `100 kHz` I2C (`±8 g` scale = `4096 LSB/g`). If `gMag >= 2.6 g`, transitions to `FALL_WAIT_STILLNESS` and records `fallCandidateMs` and `stillnessStartMs`.
2. **`FALL_WAIT_STILLNESS`:** Monitors whether `gMag` stays within `0.75 g–1.25 g` for `2000 ms`. Movement resets `stillnessStartMs`; continuous movement past `6000 ms` cancels back to `FALL_IDLE`.
3. **MPU6050 I2C Recovery (`ESP_ERR_INVALID_STATE` / Error `259` / All-Zero Reads / Sleep-Bit Resets):**
   - `Wire.setTimeOut(50)` prevents bus hangs.
   - Every `1000 ms` (or immediately on read failure / all-zero `(0, 0, 0)` sample), firmware checks `PWR_MGMT_1` (`0x6B`) bit 6 (`0x40`).
   - On fault, runs `i2cBusClear()` (`Wire.end()`, 9 `SCL` pulses to release a stuck slave, `Wire.begin(21, 22)`, re-init MPU6050).
   - **Critical Preservation Rule:** If `fallState == FALL_WAIT_STILLNESS` during an I2C reset, the candidate is **preserved** and `stillnessStartMs` is restarted upon recovery so a real fall that jarred the wiring is never dropped.
4. **`FALL_ALARM_ACTIVE`:** Sends `"FALL\n"` immediately via `FFE1` write-with-response and resends every `2000 ms` until `"ACK\n"` arrives via `FFE1` notification.

### 5.2 Room Unit Alarm Priority State Machine

| Priority | Condition | Red LED (`GPIO 25`) | Yellow LED (`GPIO 26`) | Green LED (`GPIO 27`) | Active Buzzer (`GPIO 32`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **0 (Override)** | `systemArmed == false` | OFF | OFF | Slow blink (`1 s`) | OFF |
| **1 (Highest)** | `fallAlarmActive == true` | Fast blink (`150 ms`) | OFF | OFF | Rapid pulse (`150 ms`) |
| **2** | `linkAlive == false` (`> 5 s` silent) | OFF | Slow blink (`500 ms`) | OFF | Double-beep every `5 s` (after first link; mutable via ACK) |
| **3** | `cryActive == true` (`< 3.5 s` since `"CRY"`) | OFF | Solid ON | Solid ON | Short chirp every `2 s` (mutable via ACK per episode) |
| **4 (Normal)** | Armed & linked, no alerts | OFF | OFF | Solid ON | OFF |

### 5.3 Direct BLE Auto-Reconnect & Core 3.3.x Safety Cross-Check

- **Automatic Advertising Restart (Room Server):** Whenever the Baby Unit disconnects (power cycle or out-of-range), `RoomServerCallbacks::onDisconnect()` sets `restartAdvPending = true`, and `loop()` calls `BLEDevice::startAdvertising()` after `300 ms` so the Baby Unit reconnects automatically without rebooting either board.
- **Callback Thread Safety:** Both the Baby Client `notifyCallback()` and the Room Server `onWrite()` callback copy raw bytes into lock-free ring buffers (`rxRing`) and return immediately—all parsing, Serial printing, and state transitions run safely in `loop()`.
- **Arduino-ESP32 Core 3.3.x String Types:** Both `advertisedDevice.getName()` and `pCharacteristic->getValue()` return Arduino `String` in Core `3.3.x` and are handled natively.

## 6. Wiring Connections & Step-by-Step Reassembly Guide

### 6.1 Baby Unit Pin-to-Pin Wiring Schematic

```text
[MPU6050 / GY-521]               [BABY UNIT — ESP32]               [Sound Sensor Module]
  VCC -------------------------> 3V3          3V3 <--------------- VCC
  GND -------------------------> GND          GND <--------------- GND
  AD0 -------------------------> GND       GPIO34 <--------------- AO (Analog Out)
  SDA -------------------------> GPIO21
  SCL -------------------------> GPIO22    GPIO0  <--------------- Onboard BOOT Button
                                                                   (Active-LOW to GND)
[Optional Battery Power*]
  2x 18650 -> MP1584EN (5.00V) -> VIN (5V)
  MP1584EN OUT- ---------------> GND

*CRITICAL: Adjust MP1584EN to 5.00 V with a multimeter BEFORE connecting to ESP32.
           NEVER connect USB and MP1584EN at the same time.
```

### 6.2 Room Unit Pin-to-Pin Wiring Schematic (No HC-05 Needed)

```text
                                 [ROOM UNIT — ESP32]               [Status LEDs -> GND]
  (Built-in BLE Server)          (USB 5V)   GPIO25 --[220-330R]--> Red LED    -> GND
  (No external BLE module!)                 GPIO26 --[220-330R]--> Yellow LED -> GND
                                            GPIO27 --[220-330R]--> Green LED  -> GND

[Optional Local Mic]                        GPIO32 --------------> Active Buzzer (+)
  AO (disabled) ---------------> GPIO34     GND <----------------- Active Buzzer (-)

                                            GPIO18 --[ACK Btn]---> GND
                                            GPIO19 --[ARM Sw]----> GND
```

### 6.3 Reassembly Procedure

1. **Baby Unit Power Prep:** Keep USB unplugged and battery disconnected. If using `2x 18650` + `MP1584EN`, trim `OUT+`/`OUT-` to exactly `5.00 V` under a multimeter before connecting to the ESP32; keep disconnected while flashing over USB.
2. **Baby Unit I2C Hardening:** Solder GY-521 headers, keep `SDA`/`SCL`/`GND` wires short (`< 10 cm`) and twisted together, add a `0.1 µF` ceramic decoupling cap across `VCC`–`GND` if available, and rigidly mount the GY-521.
3. **Baby Unit Wiring:** Connect MPU6050 (`VCC -> 3V3`, `GND -> GND`, `AD0 -> GND`, `SDA -> GPIO 21`, `SCL -> GPIO 22`) and Sound Sensor (`VCC -> 3V3`, `GND -> GND`, `AO -> GPIO 34`).
4. **Room Unit Wiring (Much Simpler — No HC-05):** Wire Red/Yellow/Green LEDs (each with a `220–330 Ω` series resistor) to `GPIO 25/26/27` -> `GND`, Active Buzzer `+` to `GPIO 32` (`-` to `GND`), `ACK` button between `GPIO 18` and `GND`, and `ARM` switch/button between `GPIO 19` and `GND`.
5. **Flash & Bring-Up:** Flash `RoomUnit_ESP32.ino` to the Room ESP32 first (confirm it prints `[BLE] Advertising as "BabyGuardian-Room"`), then flash `BabyUnit_ESP32.ino` to the Baby ESP32 and verify automatic connection and `"OK\n"` heartbeat.

## 7. Complete Firmware Source Code (Arduino-ESP32 Core 3.3.x)

### 7.1 Baby Unit Firmware (`BabyUnit_ESP32.ino` — Native BLE Client)

```cpp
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
```

### 7.2 Room Unit Firmware (`RoomUnit_ESP32.ino` — Native BLE Server, No HC-05)

```cpp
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
```

## 8. Staged Bench Verification & Calibration Checklist

Check off each step only after testing on physical hardware:

- [ ] **Power Check:** `MP1584EN` adjusted to `5.00 V` disconnected from Baby ESP32; USB never plugged in simultaneously.
- [ ] **Room Unit Server Boot:** Room ESP32 prints `[BLE] Advertising as "BabyGuardian-Room"` (no HC-05 attached).
- [ ] **Baby Unit Bring-Up:** MPU6050 initializes at `0x68` (`~1.0 g` at rest); `GPIO 34` shows quiet ADC baseline.
- [ ] **Direct BLE Link Lock:** Baby ESP32 auto-discovers `BabyGuardian-Room` (`0xFFE0`/`0xFFE1`), connects directly, and Room Green LED turns solid ON (`"OK"` every `1 s`).
- [ ] **Cry Path Test:** Loud sound near Baby mic triggers `"CRY\n"`; Room logs `CRY`, lights Yellow LED, and auto-clears `3.5 s` after quiet.
- [ ] **Fall Demo & ACK Round-Trip:** Pressing Baby `BOOT` (`GPIO 0`) latches Room Red LED + buzzer; pressing Room `ACK` (`GPIO 18`) silences alarm and Baby logs `[BLE RX] ACK`.
- [ ] **ARM Toggle Test:** Disarming Room Unit suppresses buzzer/Red LED and blinks Green LED slowly.
- [ ] **Link-Loss & Auto-Reconnect Test:** Powering off Baby Unit triggers Room Yellow blink + double-beep after `5 s`; powering Baby Unit back on automatically reconnects without rebooting Room Unit.
- [ ] **I2C Fault Injection:** Briefly interrupting MPU6050 recovers bus automatically and preserves any pending `FALL_WAIT_STILLNESS` state.

### Bench Log 2026-12-15 (first bring-up, USB-powered boards)

Observed over USB serial and the gateway log; LEDs and buzzer were not watched, so no item above is ticked yet.

| Checklist item | Observed | Still open |
| :--- | :--- | :--- |
| Compile | Both sketches build without warnings on Arduino-ESP32 `3.3.11`, board `esp32:esp32:nodemcu-32s` (baby 86 % of flash, room 83 %). | — |
| Room Unit Server Boot | Room unit prints `[BLE] Advertising as "BabyGuardian-Room" (Service 0xFFE0 / Char 0xFFE1).` and `[STATE]` lines. It was already carrying this firmware and was not reflashed from this build. | Confirm no HC-05 is attached. |
| Baby Unit Bring-Up | Baby unit flashed from this build (hashes verified); prints `[MPU] Initialized at 0x68.` | `~1.0 g` at rest and the `GPIO 34` baseline were not measured. |
| Direct BLE Link Lock | Baby unit discovers the room unit, links on `0xFFE0`/`0xFFE1` and sends `OK` every `1 s`; room unit logs `[BLE RX] OK`. | Green LED not observed. |
| Link-Loss & Auto-Reconnect | While the baby unit was being reflashed the link dropped, and it relinked without the room unit being rebooted. | Yellow blink and double-beep not observed. |
| Cry Path Test | Loud sound near the mic produced `CRY`; the gateway logged two sound alerts that each cleared after quiet. | Yellow LED and the `3.5 s` clear time not observed. |
| Fall Demo & ACK Round-Trip | Baby `BOOT` produced `FALL`; the room unit printed `[ALARM] FALL latched!` when armed and `[INFO] FALL received while DISARMED.` when not. | ACK round trip not run (no ACK button was found on the bench build); red LED and buzzer not observed. |
| ARM Toggle Test | `[STATE] ARMED` / `[STATE] DISARMED` followed the ARM control. The unit printed `DISARMED` right after boot, which suggests a latching switch on `GPIO 19` while `ARM_IS_TOGGLE_SWITCH` is `false`. | LED behaviour not observed; confirm the switch type. |
| Display telemetry (`T` line) | Baby unit reflashed with the `T` line; readings arrived every `~250 ms` (for example `1.05 g`, mic `34`, `-57 dBm`) and the `OK` heartbeat stayed at `1000 ms ± 7 ms`. The room unit still ran the earlier build and echoed each line as `[WARN] Unknown msg`, which the gateway ignores. | Room unit not reflashed with the `T` branch. Effect of the extra BLE writes on fall detection not measured. |
| I2C Fault Injection, Power Check | Not run. | All. |

Flashing note: on these NodeMCU-32S boards the automatic download-mode reset did not work (`Wrong boot mode detected (0x13)`); hold `BOOT` while the upload connects.

### Measured Bench Calibration Log (Fill After Testing)

| Parameter | Default Value | Bench-Measured Value | Date Verified | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `CRY_P2P_THRESH` | `650` | `[Pending]` | — | Record quiet vs. cry p2p ADC delta |
| `IMPACT_G_THRESH` | `2.6 g` | `[Pending]` | — | Verify drop test vs. normal handling |
| `ARM_IS_TOGGLE_SWITCH` | `false` | `[Pending]` | — | Set `true` if using latching SPST switch |

## 9. Living Project Changelog

| Version | Date | Summary of Changes | Verified on Hardware? |
| :--- | :--- | :--- | :--- |
| `v1.0` | `2026-12-12` | Created full dual-ESP32 architecture (migrated Room Unit from Arduino Uno to second ESP32), fixed Room Unit `"CRY\n"` handling, locked pin maps & 3.3 V safety checks, added v5 MPU6050 I2C recovery preserving fall candidates, and wrote complete Arduino-ESP32 Core `3.3.x` sketches for both units. | No (Designed) |
| `v2.0` | `2026-12-12` | **Removed BLE `"HC-05"` module completely.** Upgraded to **Direct Native ESP32-to-ESP32 BLE** (Room ESP32 = GATT Server advertising `"BabyGuardian-Room"` on `0xFFE0`/`0xFFE1`; Baby ESP32 = GATT Client auto-discovering `0xFFE0`). Removed `Serial2` (`GPIO 16/17`), UART baud config, and `TXD` voltage-divider requirement; added automatic BLE re-advertising on disconnect; updated both sketches, diagrams, and verification checklist. | No (Designed) |
| `v2.0` | `2026-12-15` | First hardware bring-up, no code change: both sketches compiled on core `3.3.11`, baby unit flashed, BLE link and `OK` heartbeat observed, gateway `esp32-room-v2` read the room unit live. See Bench Log in Section 8. | Partly (link only; alarm paths open) |
| `v2.1` | `2026-12-15` | Added the display telemetry line `T,<g*100>,<mic p2p>,<rssi dBm>` (baby unit, every `250 ms`, peak-hold between lines, RSSI polled each second) and a room-unit branch that accepts it without a warning. Alarm logic unchanged. Sections 3.3 and 7 updated. | Baby unit: yes, readings observed. Room unit branch: compiled, not flashed |
