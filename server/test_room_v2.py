"""Gateway parsing of the v2 ESP32 room unit's USB logs (esp32-room-v2)."""

from datetime import datetime, timedelta, timezone
import unittest

from state import Monitor, Store


class TestClock:
    def __init__(self):
        self.mono = 100.0
        self.wall = datetime(2026, 12, 12, 3, 0, tzinfo=timezone.utc)

    def monotonic(self):
        return self.mono

    def now(self):
        return self.wall

    def advance(self, seconds):
        self.mono += seconds
        self.wall += timedelta(seconds=seconds)


def monitor():
    clock = TestClock()
    m = Monitor(Store(":memory:"), protocol="esp32-room-v2", clock=clock)
    m.set_serial(True)
    return m, clock


def boot(m):
    for line in ("=== BabyBand Room Unit (ESP32 Direct BLE Server) ===",
                 '[BLE] Advertising as "BabyGuardian-Room" (Service 0xFFE0 / Char 0xFFE1).',
                 "[STATE] ARMED"):
        assert m.ingest_line(line + "\r\n"), line


class RoomV2Tests(unittest.TestCase):
    def test_boot_arms_and_waits_for_baby(self):
        m, _ = monitor()
        boot(m)
        snap = m.snapshot()
        self.assertEqual(snap["protocol"], "esp32-room-v2")
        self.assertTrue(snap["receiver"]["armed"])
        self.assertFalse(snap["receiver"]["fall_active"])
        self.assertEqual(snap["connection"]["status"], "waiting")

    def test_heartbeat_links_and_silence_goes_offline(self):
        m, clock = monitor()
        boot(m)
        m.ingest_line("[BLE RX] OK")
        self.assertEqual(m.link_status(), "connected")
        clock.advance(7)
        self.assertEqual(m.link_status(), "offline")
        self.assertTrue(m.receiver_fresh())  # USB still open: room state stays known

    def test_fall_latches_once_and_ack_clears(self):
        m, clock = monitor()
        boot(m)
        for _ in range(3):  # baby resends FALL every 2 s until ACK
            m.ingest_line("[BLE RX] FALL")
            m.ingest_line("[ALARM] FALL latched!")
            clock.advance(2)
        self.assertTrue(m.receiver_fall_active)
        self.assertEqual(m.receiver_counts["fall_reports"], 1)
        m.ingest_line("[CTRL] ACK pressed -> clearing/muting alarms and sending BLE Notify ACK.")
        self.assertFalse(m.receiver_fall_active)
        self.assertEqual(m.receiver_counts["acknowledgments"], 1)

    def test_cry_episode_counts_once_and_clears(self):
        m, clock = monitor()
        boot(m)
        for _ in range(4):
            m.ingest_line("[BLE RX] CRY")
            clock.advance(1)
        self.assertTrue(m.receiver_cry_active)
        self.assertEqual(m.receiver_counts["cry_episodes"], 1)
        m.ingest_line("[CRY] Cleared (timeout).")
        self.assertFalse(m.receiver_cry_active)

    def test_link_loss_and_restore(self):
        m, _ = monitor()
        boot(m)
        m.ingest_line("[BLE RX] OK")
        m.ingest_line("[LINK] Lost connection to Baby Unit (>5s without message).")
        self.assertTrue(m.receiver_link_lost)
        self.assertEqual(m.link_status(), "offline")
        m.ingest_line("[BLE] Baby Unit disconnected \u2014 advertising restarted.")
        m.ingest_line("[BLE RX] OK")
        self.assertFalse(m.receiver_link_lost)
        self.assertEqual(m.link_status(), "connected")

    def test_disarmed_fall_does_not_latch(self):
        m, _ = monitor()
        boot(m)
        m.ingest_line("[STATE] DISARMED")
        m.ingest_line("[BLE RX] FALL")
        m.ingest_line("[INFO] FALL received while DISARMED.")
        self.assertFalse(m.receiver_fall_active)
        self.assertFalse(m.armed)

    def test_boot_rom_noise_is_rejected(self):
        m, _ = monitor()
        self.assertFalse(m.ingest_line("ets Jul 29 2019 12:21:46"))
        self.assertEqual(m.invalid_packets, 1)
        self.assertIsNone(m.last_base_mono)

    def test_telemetry_line_fills_the_signal_window(self):
        m, clock = monitor()
        boot(m)
        m.ingest_line("[BLE RX] OK")
        clock.advance(0.25)
        self.assertTrue(m.ingest_line("[BLE RX] T,102,37,-58"))
        # a room unit flashed before the T line existed echoes it; the echo is accepted and ignored
        self.assertTrue(m.ingest_line("[WARN] Unknown msg: T,102,37,-58"))
        clock.advance(0.75)
        m.ingest_line("[BLE RX] OK")
        signals = m.snapshot()["signals"]
        self.assertEqual([sample[1:] for sample in signals["samples"]], [[1.02, 37, -58]])
        self.assertEqual((signals["rssi_dbm"], signals["rssi_quality"]), (-58, "excellent"))
        self.assertEqual(signals["heartbeat"], {"expected_ms": 1000, "mean_ms": 1000, "jitter_ms": 0, "missed": 0})
        self.assertEqual(signals["motion"]["level"], "still")
        self.assertEqual(m.receiver_last_line, "[BLE RX] OK")
        self.assertEqual(m.invalid_packets, 0)

    def test_telemetry_keeps_empty_and_out_of_range_fields_unknown(self):
        m, clock = monitor()
        boot(m)
        self.assertTrue(m.ingest_line("[BLE RX] T,,,"))
        clock.advance(0.25)
        self.assertTrue(m.ingest_line("[BLE RX] T,9999,4096,5"))
        signals = m.snapshot()["signals"]
        self.assertEqual([sample[1:] for sample in signals["samples"]], [[None, None, None], [None, None, None]])
        self.assertIsNone(signals["rssi_dbm"])
        self.assertIsNone(signals["motion"]["g"])
        self.assertEqual(m.snapshot()["connection"]["status"], "connected")  # a T line still proves the link

    def test_signal_window_drops_old_readings_and_goes_stale(self):
        m, clock = monitor()
        boot(m)
        m.ingest_line("[BLE RX] T,100,20,-70")
        clock.advance(4)
        self.assertFalse(m.snapshot()["signals"]["available"])
        self.assertIsNone(m.snapshot()["signals"]["rssi_dbm"])
        clock.advance(60)
        self.assertEqual(m.snapshot()["signals"]["samples"], [])

    def test_other_protocols_carry_no_signal_window(self):
        m = Monitor(Store(":memory:"), protocol="uno-room-v1")
        self.assertIsNone(m.snapshot()["signals"])


if __name__ == "__main__":
    unittest.main()
