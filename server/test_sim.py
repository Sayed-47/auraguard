"""Simulation mode and recorded-data replay. Run: python -m unittest discover -s server -p 'test_*.py'"""

from pathlib import Path
import tempfile
import unittest

from ai.replay import EVERYDAY, FallReplay, load_recordings, replay
from sim import EVENT_MARKER, PLAYLIST, SimulatedTransport
from state import Monitor, Store


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recordings = load_recordings()

    def test_recordings_are_complete(self):
        self.assertEqual(len(self.recordings), 10)
        self.assertEqual(sum(len(samples) for samples in self.recordings.values()), 5919)
        self.assertTrue(all(len(sample) == 6 for samples in self.recordings.values() for sample in samples))

    def test_everyday_recordings_raise_no_fall(self):
        for activity in EVERYDAY:
            for offset in (0, 17, 33):
                outcomes = [decision["outcome"] for decision in replay(self.recordings[activity][offset:])]
                self.assertNotIn("fall", outcomes, f"{activity} offset {offset}")

    def test_fall_recording_raises_a_fall(self):
        self.assertIn("fall", [decision["outcome"] for decision in replay(self.recordings["FALL_SIMULATION"])])

    def test_rest_never_opens_a_candidate(self):
        engine = FallReplay()
        self.assertEqual([decision for sample in self.recordings["REST"] if (decision := engine.feed(sample)) is not None], [])


class SimulationTests(unittest.TestCase):
    def run_loop(self):
        monitor = Monitor(Store(":memory:"), protocol="esp32-room-v2")
        transport = SimulatedTransport(monitor)
        while transport.loops == 0:
            transport.step()
        return monitor, transport

    def test_one_loop_produces_parsed_marked_events(self):
        monitor, transport = self.run_loop()
        self.assertEqual(monitor.invalid_packets, 0)
        events = monitor.store.events(500)
        self.assertTrue(all(event["detail"].endswith(EVENT_MARKER) for event in events))
        titles = {event["title"] for event in events}
        self.assertTrue({"Fall alert", "Alarm acknowledged", "Sound alert", "Room unit reports link lost", "Link restored"} <= titles)
        # the ACK for a fall near the end of the loop arrives 8 s later, in the next loop
        self.assertIn(monitor.receiver_counts["fall_reports"] - monitor.receiver_counts["acknowledgments"], (0, 1))

    def test_motion_telemetry_is_the_recording_and_nothing_else(self):
        monitor = Monitor(Store(":memory:"), protocol="esp32-room-v2")
        transport = SimulatedTransport(monitor)
        transport.step()  # boot, then the first second of the REST recording
        self.assertEqual(len(transport.pending_telemetry), 4)
        for line in transport.pending_telemetry:
            self.assertRegex(line, r"^T,\d{2,4},\d{1,4},-\d{2}$")
            self.assertTrue(monitor.ingest_line(f"[BLE RX] {line}"))
        sample = monitor.snapshot()["signals"]["samples"][-1]
        self.assertAlmostEqual(sample[1], 1.0, delta=0.15)  # at rest the recording reads about 1 g
        self.assertLess(sample[2], 650)            # synthetic room noise stays under the cry alert level
        self.assertTrue(-70 <= sample[3] <= -45)   # scripted signal strength

    def test_cry_phase_reports_loud_synthetic_audio_and_link_fades_before_loss(self):
        monitor = Monitor(Store(":memory:"), protocol="esp32-room-v2")
        transport = SimulatedTransport(monitor)
        loudest, weakest = 0, 0
        while transport.loops == 0:
            transport.step()
            for line in transport.pending_telemetry:
                _, _, swing, rssi = line.split(",")
                if transport.kind == "cry":
                    loudest = max(loudest, int(swing))
                weakest = min(weakest, int(rssi))
        self.assertGreater(loudest, 650)
        self.assertLess(weakest, -75)

    def test_falls_come_only_from_impact_recordings(self):
        monitor = Monitor(Store(":memory:"), protocol="esp32-room-v2")
        transport = SimulatedTransport(monitor)
        while transport.loops == 0:
            before = monitor.receiver_counts["fall_reports"]
            transport.step()
            if monitor.receiver_counts["fall_reports"] > before:
                self.assertIn(transport.status()["last_fall_decision"]["activity"], {"SLIGHT_IMPACT", "HARD_IMPACT", "FALL_SIMULATION"})

    def test_status_describes_itself(self):
        _, transport = self.run_loop()
        status = transport.status()
        self.assertTrue(status["active"])
        self.assertIn("data/recordings/imu_bench_50hz.csv", status["source"])
        self.assertEqual({kind for kind, _ in PLAYLIST}, {"imu", "cry", "link_loss"})

    def test_app_exposes_simulation_only_when_enabled(self):
        from fastapi.testclient import TestClient
        from app import Settings, create_app
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "docs.json"
            with TestClient(create_app(Settings(database=":memory:", docs_config=config))) as client:
                self.assertIsNone(client.get("/api/status").json()["simulation"])
                self.assertEqual(client.get("/healthz").json()["mode"], "live")
            with TestClient(create_app(Settings(database=":memory:", docs_config=config, simulate=True))) as client:
                self.assertEqual(client.get("/healthz").json(), {"ok": True, "mode": "simulation", "protocol": "esp32-room-v2"})
                self.assertEqual(client.app.state.care.device, "auraguard-sim-room")
                self.assertEqual(client.post("/api/control", json={"action": "acknowledge"}).status_code, 409)

    def test_app_starts_without_the_optional_vision_packages(self):
        # The hosted deploy installs server/requirements.txt only (no numpy / OpenCV).
        import sys
        from unittest import mock
        from fastapi.testclient import TestClient
        from app import Settings, create_app
        blocked = {name: None for name in ("numpy", "cv2")}
        blocked.update({name: None for name in list(sys.modules) if name.split(".")[0] == "vision" or name.startswith("server.vision")})
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(sys.modules, blocked):
            with TestClient(create_app(Settings(database=":memory:", docs_config=Path(folder) / "docs.json", simulate=True))) as client:
                self.assertEqual(client.get("/healthz").status_code, 200)
                self.assertTrue(client.get("/api/status").json()["simulation"]["active"])

    def test_documented_direct_run_imports_cleanly(self):
        import subprocess
        import sys
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run([sys.executable, "server/app.py", "--help"], cwd=root, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr[-400:])
        self.assertIn("--simulate", result.stdout)


if __name__ == "__main__":
    unittest.main()
