"""Classical motion/activity analysis for the baby camera.

Frame-to-frame absolute-difference energy, sampled at a few fps on
downscaled grayscale frames. Consecutive-frame differencing avoids the
ghost-trail inflation of EMA background models, so the energy maps directly
to scene-change fraction:

- ``activity``: NO_SIGNAL (no frames), STILL (<0.5% changed — noise),
  CALM (0.5-2.5% — breathing, stirring), ACTIVE (2.5-6% — crawling,
  playing), HIGH (>6% — sustained vigorous movement, running around)
- ``no_motion_seconds``: how long the scene has been continuously STILL —
  the input for the no-movement safety timer
- ``energy``: normalized 0..1 motion energy (EMA-smoothed)

States use enter/exit hysteresis so a single noisy frame cannot flap the
classification. All thresholds are constructor parameters; the defaults are
tuned for a crib/cot at 1-3 m distance, and ``docs/VISION.md`` explains how
to re-tune them.
"""

from __future__ import annotations

import numpy as np

ACTIVITY_LEVELS = ("NO_SIGNAL", "STILL", "CALM", "ACTIVE", "HIGH")

_RANK = {name: i for i, name in enumerate(ACTIVITY_LEVELS)}


class MotionAnalyzer:
    def __init__(
        self,
        diff_threshold: int = 25,
        calm_energy: float = 0.005,
        active_energy: float = 0.025,
        high_energy: float = 0.060,
        energy_alpha: float = 0.35,
        hysteresis_frames: int = 3,
    ):
        self.diff_threshold = diff_threshold
        self.calm_energy = calm_energy
        self.active_energy = active_energy
        self.high_energy = high_energy
        self.energy_alpha = energy_alpha
        self.hysteresis_frames = hysteresis_frames
        self._prev: np.ndarray | None = None
        self._energy = 0.0
        self._activity = "NO_SIGNAL"
        self._candidate = "NO_SIGNAL"
        self._candidate_frames = 0
        self.no_motion_seconds = 0.0

    @property
    def activity(self) -> str:
        return self._activity

    @property
    def energy(self) -> float:
        return self._energy

    def _classify(self, energy: float) -> str:
        if energy < self.calm_energy:
            return "STILL"
        if energy < self.active_energy:
            return "CALM"
        if energy < self.high_energy:
            return "ACTIVE"
        return "HIGH"

    def update(self, frame_gray: np.ndarray, dt_seconds: float) -> dict:
        """Feed one grayscale frame (2-D ndarray). Returns the status dict."""
        if frame_gray.ndim != 2 or frame_gray.size == 0:
            raise ValueError("frame must be a non-empty 2-D grayscale array")
        dt = max(1e-3, min(float(dt_seconds), 10.0))
        frame = frame_gray.astype(np.float32)

        if self._prev is None:
            self._prev = frame
            self._set("STILL")
            self.no_motion_seconds += dt
            return self.status()

        diff = np.abs(frame - self._prev)
        changed = diff > self.diff_threshold
        instant = float(changed.mean())
        self._energy = (1 - self.energy_alpha) * self._energy + self.energy_alpha * instant
        self._prev = frame

        target = self._classify(self._energy)
        if target == self._activity:
            self._candidate = target
            self._candidate_frames = 0
        elif target == self._candidate:
            self._candidate_frames += 1
            if self._candidate_frames >= self.hysteresis_frames:
                self._set(target)
        else:
            self._candidate = target
            self._candidate_frames = 1

        if self._activity == "STILL":
            self.no_motion_seconds += dt
        else:
            self.no_motion_seconds = 0.0
        return self.status()

    def _set(self, activity: str) -> None:
        self._activity = activity
        self._candidate = activity
        self._candidate_frames = 0

    def status(self) -> dict:
        return {
            "activity": self._activity,
            "activity_rank": _RANK[self._activity],
            "energy": round(self._energy, 4),
            "no_motion_seconds": round(self.no_motion_seconds, 1),
        }
