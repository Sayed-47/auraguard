"""Tests for the camera/vision activity pipeline.

Deterministic: synthetic grayscale frames (static scene, small movement,
vigorous movement, scene loss) drive the analyzer and monitor without any
camera hardware.
"""

from __future__ import annotations

import unittest

try:
    import numpy as np
    from server.vision.analyze import MotionAnalyzer
    from server.vision.monitor import VisionMonitor
    from server.vision.stream import ReplaySource
except ImportError:
    np = None
    MotionAnalyzer = VisionMonitor = ReplaySource = None

W, H = 96, 54


def scene_with_blob(blob_x: int | None, blob_w: int = 0, intensity: int = 220) -> np.ndarray:
    frame = np.full((H, W), 40, dtype=np.uint8)
    if blob_x is not None:
        frame[20:34, blob_x : blob_x + 8 + blob_w] = intensity
    return frame


def still_frames(n: int) -> list[np.ndarray]:
    return [scene_with_blob(40) for _ in range(n)]


def moving_frames(n: int, step: int = 8, blob_w: int = 0, wrap: bool = False) -> list[np.ndarray]:
    if wrap:
        return [scene_with_blob(10 + (i * step) % 50, blob_w) for i in range(n)]
    return [scene_with_blob(10 + i * step, blob_w) for i in range(n)]


@unittest.skipUnless(np is not None, "numpy is not installed; vision tests need the optional camera extra")
class AnalyzerTests(unittest.TestCase):
    def test_static_scene_settles_to_still(self):
        analyzer = MotionAnalyzer()
        for frame in still_frames(30):
            status = analyzer.update(frame, 0.2)
        self.assertEqual(status["activity"], "STILL")
        self.assertGreater(status["no_motion_seconds"], 5.0)
        self.assertLess(status["energy"], 0.01)

    def test_small_movement_is_calm_not_active(self):
        analyzer = MotionAnalyzer()
        for frame in still_frames(20):
            analyzer.update(frame, 0.2)
        for frame in moving_frames(25, step=3):
            status = analyzer.update(frame, 0.2)
        self.assertEqual(status["activity"], "CALM")

    def test_vigorous_movement_reaches_high(self):
        analyzer = MotionAnalyzer()
        for frame in still_frames(20):
            analyzer.update(frame, 0.2)
        for frame in moving_frames(40, step=14, blob_w=26, wrap=True):
            status = analyzer.update(frame, 0.2)
        self.assertEqual(status["activity"], "HIGH")

    def test_no_motion_timer_resets_on_movement(self):
        analyzer = MotionAnalyzer()
        for frame in still_frames(30):
            analyzer.update(frame, 0.2)
        for frame in moving_frames(10, step=9, blob_w=26, wrap=True):
            status = analyzer.update(frame, 0.2)
        self.assertEqual(status["no_motion_seconds"], 0.0)

    def test_frame_validation(self):
        analyzer = MotionAnalyzer()
        with self.assertRaises(ValueError):
            analyzer.update(np.zeros((3, 3, 3), dtype=np.uint8), 0.2)
        with self.assertRaises(ValueError):
            analyzer.update(np.zeros((0, 0), dtype=np.uint8), 0.2)


@unittest.skipUnless(np is not None, "numpy is not installed; vision tests need the optional camera extra")
class MonitorTests(unittest.TestCase):
    def run_monitor(self, frames, **kwargs):
        source = ReplaySource(frames)
        monitor = VisionMonitor(source, no_motion_seconds=kwargs.pop("no_motion_seconds", 3.0), **kwargs)
        monitor.run = lambda: None  # run synchronously below
        for _ in frames:
            try:
                frame, _ = source.read()
            except Exception:
                monitor._set_camera(False)
                continue
            monitor._set_camera(True)
            status = monitor.analyzer.update(frame, source.dt)
            status["camera"] = True
            status["source"] = source.name
            monitor._evaluate(status)
        return monitor

    def test_no_motion_alert_and_recovery(self):
        frames = still_frames(30) + moving_frames(10, step=9, blob_w=26, wrap=True)
        monitor = self.run_monitor(frames)
        events = monitor.drain_events()
        titles = [e[2] for e in events]
        self.assertIn("No movement detected by camera", titles)
        self.assertIn("Movement seen again on camera", titles)
        no_motion = next(e for e in events if e[2] == "No movement detected by camera")
        self.assertEqual(no_motion[1], "critical")

    def test_high_activity_alert(self):
        frames = still_frames(20) + moving_frames(40, step=14, blob_w=26, wrap=True)
        monitor = self.run_monitor(frames)
        titles = [e[2] for e in monitor.drain_events()]
        self.assertIn("High activity on camera", titles)

    def test_camera_lost_event(self):
        frames = still_frames(10)
        source = ReplaySource(frames)
        monitor = VisionMonitor(source)
        monitor._camera_ok = True
        monitor._set_camera(False)
        monitor._camera_lost_since = 0  # force past grace
        monitor._camera_ok = None
        monitor._set_camera(False)
        monitor._camera_lost_since = 0
        monitor._camera_ok = True
        monitor._set_camera(False)
        titles = [e[2] for e in monitor.drain_events()]
        self.assertIn("Camera feed lost", titles)

    def test_status_shape(self):
        monitor = self.run_monitor(still_frames(5))
        status = monitor.status()
        for key in ("activity", "energy", "no_motion_seconds", "camera", "source", "no_motion_limit_seconds"):
            self.assertIn(key, status)


if __name__ == "__main__":
    unittest.main()
