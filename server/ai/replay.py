"""Replay recorded MPU6050 data through the baby unit's fall logic.

``data/recordings/imu_bench_50hz.csv`` holds labelled 50 Hz accelerometer and
gyroscope recordings captured from the real baby-unit hardware with the data
collection firmware. :class:`FallReplay` is a Python port of ``fallLogic`` and
``evaluateCandidate`` in ``firmware/esp32_baby_unit_ai``: impact or free-fall
trigger, a stillness check 1.8 s later, then the motion classifier decides
(confirmed fall, play/running veto, or the stillness gate when uncertain).

Two users: the evaluation harness (how the shipped model behaves on real
sensor data) and the gateway's simulation mode (a hosted demo with no
hardware attached replays these recordings instead of inventing readings).
"""

from __future__ import annotations

from collections import OrderedDict, deque
import csv
import math
from pathlib import Path

try:
    from .features import MOTION_WINDOW_SAMPLES, motion_window_features
    from .models import SoftmaxRegression, load_model
except ImportError:  # server/ on sys.path
    from ai.features import MOTION_WINDOW_SAMPLES, motion_window_features
    from ai.models import SoftmaxRegression, load_model

RECORDINGS = Path(__file__).resolve().parents[2] / "data" / "recordings" / "imu_bench_50hz.csv"
WEIGHTS = Path(__file__).resolve().parent / "weights" / "motion.json"
SAMPLE_MS = 20
# Constants copied from firmware/esp32_baby_unit_ai/esp32_baby_unit_ai.ino
IMPACT_G, FREEFALL_G, STILL_SWING, STILL_DEV = 1.8, 0.5, 0.35, 0.3
FREEFALL_N = 2
IGNORE_MS, WATCH_END_MS, RESTART_LIMIT_MS = 600, 1800, 3000
COOLDOWN_MS, CANDIDATE_MAX_MS = 5000, 5500
AI_FALL_PROB, AI_ACTIVE_VETO = 0.55, 0.60
EVERYDAY = ("REST", "SITTING", "STANDING", "LYING_DOWN", "WALKING", "RUNNING", "TURNING")
STATIONARY = ("REST", "SITTING", "STANDING", "LYING_DOWN")


def load_recordings(path: Path | None = None) -> "OrderedDict[str, list[tuple[float, ...]]]":
    """Activity name -> list of (ax, ay, az, gx, gy, gz); g and degrees/second."""
    recordings: OrderedDict[str, list[tuple[float, ...]]] = OrderedDict()
    with open(path or RECORDINGS, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            recordings.setdefault(row["activity"], []).append(tuple(float(row[key]) for key in ("ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps")))
    return recordings


def magnitude(sample: tuple[float, ...]) -> float:
    return math.sqrt(sample[0] ** 2 + sample[1] ** 2 + sample[2] ** 2)


class FallReplay:
    """Sample-by-sample port of the AI sketch's fall path. Feed 50 Hz samples."""

    def __init__(self, model: SoftmaxRegression | None = None):
        self.model = model or load_model(WEIGHTS)
        self.window: deque[tuple[float, ...]] = deque(maxlen=MOTION_WINDOW_SAMPLES)
        self.now = 0
        self.cooldown_until = 0
        self.watching = False
        self.window_started = False
        self.watch_start = self.trig_start = 0
        self.freefall_count = 0
        self.a_min = self.a_max = 1.0
        self.probs: list[float] | None = None

    def classify(self) -> list[float] | None:
        if len(self.window) < MOTION_WINDOW_SAMPLES:
            return None
        self.probs = self.model.predict_proba(motion_window_features(list(self.window)))
        return self.probs

    def _evaluate(self, still_ok: bool, trigger: str) -> dict:
        probs = self.classify() or [1.0, 0.0, 0.0]
        if probs[2] >= AI_FALL_PROB:
            outcome, reason = "fall", "AI confirmed fall"
        elif probs[1] >= AI_ACTIVE_VETO:
            outcome, reason = "veto", "AI veto: motion looks like play/running"
        elif still_ok:
            outcome, reason = "fall", "classifier uncertain; impact-then-stillness gate confirmed"
        else:
            outcome, reason = "ignored", "classifier uncertain and not still enough"
        self.cooldown_until = self.now + (COOLDOWN_MS if outcome == "fall" else 1000)
        return {"t_ms": self.now, "outcome": outcome, "reason": reason, "trigger": trigger, "still_ok": still_ok,
                "probs": {name: round(value, 3) for name, value in zip(self.model.class_names, probs)}}

    def feed(self, sample: tuple[float, ...]) -> dict | None:
        """Advance 20 ms. Returns a decision record when a candidate resolves."""
        self.now += SAMPLE_MS
        self.window.append(sample)
        a = magnitude(sample)
        if self.now < self.cooldown_until:
            return None
        if not self.watching:
            trigger = None
            if a > IMPACT_G:
                trigger = "impact"
            elif a < FREEFALL_G:
                self.freefall_count += 1
                if self.freefall_count >= FREEFALL_N:
                    trigger = "free-fall"
            else:
                self.freefall_count = 0
            if trigger:
                self.watching, self.window_started = True, False
                self.watch_start = self.trig_start = self.now
                self.freefall_count = 0
                self.trigger = trigger
            return None
        if self.now - self.trig_start > CANDIDATE_MAX_MS:
            self.watching = False
            self.cooldown_until = self.now + 1000
            return {"t_ms": self.now, "outcome": "ignored", "reason": "candidate expired", "trigger": self.trigger, "still_ok": False, "probs": None}
        if a > IMPACT_G and self.now - self.trig_start < RESTART_LIMIT_MS:
            self.watch_start, self.window_started = self.now, False
            return None
        elapsed = self.now - self.watch_start
        if elapsed < IGNORE_MS:
            return None
        if not self.window_started:
            self.window_started, self.a_min, self.a_max = True, a, a
        self.a_min, self.a_max = min(self.a_min, a), max(self.a_max, a)
        if elapsed >= WATCH_END_MS:
            self.watching = False
            return self._evaluate(self.a_max - self.a_min < STILL_SWING and abs(a - 1.0) < STILL_DEV, self.trigger)
        return None


def replay(samples: list[tuple[float, ...]], model: SoftmaxRegression | None = None) -> list[dict]:
    engine = FallReplay(model)
    return [decision for sample in samples if (decision := engine.feed(sample)) is not None]


def window_predictions(samples: list[tuple[float, ...]], predict, step: int = 50) -> list[int]:
    return [predict(motion_window_features(samples[start:start + MOTION_WINDOW_SAMPLES])) for start in range(0, len(samples) - MOTION_WINDOW_SAMPLES + 1, step)]
