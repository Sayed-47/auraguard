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


if __name__ == "__main__":
    unittest.main()
