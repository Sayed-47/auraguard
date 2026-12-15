"""Vision monitor: run a frame source in a thread and turn the analyzer's
output into AuraGuard events and a live status dict.

Thread-safety: the monitor never touches the gateway's Monitor/Store. It
accumulates transition events in :attr:`pending_events`, which the app's
async watchdog drains onto the event-loop thread (same pattern as the serial
transport).
"""

from __future__ import annotations

import threading
import time

try:
    from .analyze import MotionAnalyzer
    from .stream import FrameSource, SourceLost
except ImportError:  # direct run with server/ on sys.path
    from vision.analyze import MotionAnalyzer
    from vision.stream import FrameSource, SourceLost

NO_MOTION_DEFAULT_SECONDS = 15.0
CAMERA_LOST_GRACE_SECONDS = 4.0


class VisionMonitor(threading.Thread):
    def __init__(
        self,
        source: FrameSource,
        analyzer: MotionAnalyzer | None = None,
        fps: float = 5.0,
        no_motion_seconds: float = NO_MOTION_DEFAULT_SECONDS,
    ):
        super().__init__(daemon=True, name="auraguard-vision")
        self.source = source
        self.analyzer = analyzer or MotionAnalyzer()
        self.interval = 1.0 / max(0.5, fps)
        self.no_motion_limit = no_motion_seconds
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self.pending_events: list[tuple[str, str, str, str]] = []
        self._camera_ok: bool | None = None
        self._camera_lost_since: float | None = None
        self._no_motion_sent = False
        self._high_active = False
        self._last_status: dict = {}

    def _emit(self, kind: str, severity: str, title: str, detail: str) -> None:
        with self._lock:
            self.pending_events.append((kind, severity, title, detail))

    def drain_events(self) -> list[tuple[str, str, str, str]]:
        with self._lock:
            events = self.pending_events[:]
            self.pending_events.clear()
        return events

    def stop(self) -> None:
        self._stop_event.set()
        self.source.close()
        if self.is_alive() and threading.current_thread() is not self:
            self.join(timeout=2)

    def _set_camera(self, ok: bool) -> None:
        if ok and self._camera_ok is not True:
            self._camera_ok = True
            self._camera_lost_since = None
            self._emit("connection", "info", "Camera feed connected", f"Video activity monitoring is running on {self.source.name}.")
        elif not ok:
            if self._camera_ok is not False and self._camera_lost_since is None:
                self._camera_lost_since = time.time()
            if self._camera_lost_since is not None and time.time() - self._camera_lost_since >= CAMERA_LOST_GRACE_SECONDS:
                if self._camera_ok is not False:
                    self._emit("connection", "warning", "Camera feed lost", f"No frames from {self.source.name} for {int(CAMERA_LOST_GRACE_SECONDS)}+ seconds. Video activity monitoring is unavailable.")
                self._camera_ok = False

    def _evaluate(self, status: dict) -> None:
        activity = status["activity"]
        if activity == "HIGH" and not self._high_active:
            self._high_active = True
            self._emit("system", "warning", "High activity on camera", "The nursery camera sees sustained vigorous movement (playing/running).")
        elif activity in {"STILL", "CALM"} and self._high_active:
            self._high_active = False
            self._emit("system", "info", "Camera activity settled", "Movement on the nursery camera has settled.")

        if status["no_motion_seconds"] >= self.no_motion_limit and not self._no_motion_sent:
            self._no_motion_sent = True
            self._emit(
                "system",
                "critical",
                "No movement detected by camera",
                f"The camera has seen a completely still scene for {int(self.no_motion_limit)}+ seconds. Check the baby. This is a vision cue, not a medical assessment.",
            )
        elif status["no_motion_seconds"] < self.no_motion_limit and self._no_motion_sent:
            self._no_motion_sent = False
            self._emit("system", "info", "Movement seen again on camera", "The nursery camera sees movement again.")

    def run(self) -> None:
        while not self._stop_event.is_set():
            started = time.time()
            try:
                frame, _ = self.source.read()
            except SourceLost:
                self._set_camera(False)
                with self._lock:
                    self._last_status = {**self.analyzer.status(), "activity": "NO_SIGNAL", "camera": False}
                self._stop_event.wait(self.interval)
                continue
            self._set_camera(True)
            status = self.analyzer.update(frame, self.interval)
            status["camera"] = True
            status["source"] = self.source.name
            with self._lock:
                self._last_status = status
            self._evaluate(status)
            elapsed = time.time() - started
            self._stop_event.wait(max(0.0, self.interval - elapsed))

    def status(self) -> dict:
        with self._lock:
            base = dict(self._last_status) if self._last_status else {**self.analyzer.status(), "camera": False}
        base.update(
            source=self.source.name,
            camera=base.get("camera", False),
            no_motion_limit_seconds=self.no_motion_limit,
        )
        return base
