"""Per-infant baseline and anomaly detection over hourly telemetry features.

Two detectors are implemented from scratch (standard library only) so they can
be compared on the same data in ``evals/run_eval.py``:

- :class:`ZScoreDetector` compares an hour with the same time of day across the
  baseline days (a rolling, time-of-day-aware z-score).
- :class:`IsolationForest` is an implementation of Liu, Ting and Zhou's
  isolation forest; its threshold is the ``1 - contamination`` quantile of the
  baseline scores.

``detect`` runs one of them or a combination; the default is whichever scored
best in the committed eval report.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import math
import random
from typing import Sequence

FEATURES = ("cry_minutes", "cry_episodes", "agitation_spikes", "link_drops")
STD_FLOOR = {"cry_minutes": 1.0, "cry_episodes": 0.6, "agitation_spikes": 1.0, "link_drops": 0.5}
Z_THRESHOLD = 3.5
CONTAMINATION = 0.08
AGITATION_LOW_G, AGITATION_HIGH_G = 1.5, 2.6
METHODS = ("zscore", "iforest", "either", "both")
# Chosen by the anomaly suite in evals/latest_eval_report.json.
DEFAULT_METHOD = "zscore"
MIN_BASELINE_HOURS = 48


def hourly_rows(events: Sequence[dict], start: datetime, end: datetime) -> list[dict]:
    """Aggregate events into one feature row per whole hour in [start, end)."""
    start = start.replace(minute=0, second=0, microsecond=0)
    count = max(0, int((end - start).total_seconds() // 3600))
    rows = [
        {"hour_start": start + timedelta(hours=i), "hour_of_day": (start + timedelta(hours=i)).hour, **{name: 0.0 for name in FEATURES}}
        for i in range(count)
    ]
    for event in events:
        index = int((event["ts"] - start).total_seconds() // 3600)
        if not 0 <= index < count:
            continue
        row = rows[index]
        if event["event_type"] == "CRY":
            row["cry_episodes"] += 1
            row["cry_minutes"] += (event.get("cry_duration_sec") or 0.0) / 60.0
        elif event["event_type"] == "LINK_LOST":
            row["link_drops"] += 1
        peak = event.get("imu_g_peak")
        if peak is not None and AGITATION_LOW_G <= peak < AGITATION_HIGH_G:
            row["agitation_spikes"] += 1
    return rows


def _mean_std(values: Sequence[float]) -> tuple[float, float]:
    mean = sum(values) / len(values)
    return mean, math.sqrt(sum((value - mean) ** 2 for value in values) / len(values))


class ZScoreDetector:
    def __init__(self, baseline: Sequence[dict], threshold: float = Z_THRESHOLD):
        self.baseline = list(baseline)
        self.threshold = threshold

    def _reference(self, hour_of_day: int, feature: str) -> tuple[float, float]:
        near = [row[feature] for row in self.baseline if min((row["hour_of_day"] - hour_of_day) % 24, (hour_of_day - row["hour_of_day"]) % 24) <= 1]
        values = near if len(near) >= 4 else [row[feature] for row in self.baseline]
        mean, std = _mean_std(values)
        return mean, max(std, STD_FLOOR[feature])

    def score(self, row: dict) -> dict:
        best = {"z": 0.0, "feature": None, "mean": 0.0}
        for feature in FEATURES:
            mean, std = self._reference(row["hour_of_day"], feature)
            z = (row[feature] - mean) / std
            if z > best["z"]:
                best = {"z": z, "feature": feature, "mean": mean}
        return {"score": round(best["z"], 3), "is_anomalous": best["z"] >= self.threshold, "feature": best["feature"], "baseline_mean": best["mean"]}


def _average_path(n: int) -> float:
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    return 2.0 * (math.log(n - 1) + 0.5772156649) - 2.0 * (n - 1) / n


class IsolationForest:
    def __init__(self, n_trees: int = 100, sample_size: int = 64, contamination: float = CONTAMINATION, seed: int = 42):
        self.n_trees, self.sample_size, self.contamination, self.seed = n_trees, sample_size, contamination, seed
        self.trees: list = []
        self.threshold = 1.0
        self._c = 1.0

    def _grow(self, points: list[list[float]], depth: int, limit: int, rng: random.Random):
        if depth >= limit or len(points) <= 1:
            return len(points)
        dims = [d for d in range(len(points[0])) if min(p[d] for p in points) < max(p[d] for p in points)]
        if not dims:
            return len(points)
        dim = rng.choice(dims)
        low, high = min(p[dim] for p in points), max(p[dim] for p in points)
        split = rng.uniform(low, high)
        return (dim, split, self._grow([p for p in points if p[dim] < split], depth + 1, limit, rng), self._grow([p for p in points if p[dim] >= split], depth + 1, limit, rng))

    def fit(self, points: Sequence[Sequence[float]]) -> "IsolationForest":
        points = [list(point) for point in points]
        rng = random.Random(self.seed)
        size = min(self.sample_size, len(points))
        limit = max(1, math.ceil(math.log2(max(2, size))))
        self._c = _average_path(size) or 1.0
        self.trees = [self._grow(rng.sample(points, size), 0, limit, rng) for _ in range(self.n_trees)]
        ordered = sorted(self.score(point) for point in points)
        self.threshold = ordered[min(len(ordered) - 1, int(len(ordered) * (1 - self.contamination)))]
        return self

    def _path(self, node, point: Sequence[float], depth: int) -> float:
        while isinstance(node, tuple):
            node = node[2] if point[node[0]] < node[1] else node[3]
            depth += 1
        return depth + _average_path(node)

    def score(self, point: Sequence[float]) -> float:
        mean_path = sum(self._path(tree, point, 0) for tree in self.trees) / len(self.trees)
        return 2.0 ** (-mean_path / self._c)

    def is_anomalous(self, point: Sequence[float]) -> bool:
        return self.score(point) > self.threshold


def _vector(row: dict) -> list[float]:
    return [row[name] for name in FEATURES]


def detect(baseline: Sequence[dict], target: Sequence[dict], method: str = DEFAULT_METHOD, z_threshold: float = Z_THRESHOLD, contamination: float = CONTAMINATION) -> list[dict]:
    """Score each target hour against the baseline hours."""
    if method not in METHODS:
        raise ValueError(f"unknown anomaly method: {method}")
    if len(baseline) < MIN_BASELINE_HOURS:
        return [{"hour_start": row["hour_start"], "is_anomalous": False, "score": 0.0, "summary": None, "insufficient_baseline": True} for row in target]
    zscore = ZScoreDetector(baseline, z_threshold)
    forest = IsolationForest(contamination=contamination).fit([_vector(row) for row in baseline]) if method != "zscore" else None
    results = []
    for row in target:
        z = zscore.score(row)
        flags = {"zscore": z["is_anomalous"]}
        if forest is not None:
            flags["iforest"] = forest.is_anomalous(_vector(row))
        flagged = (
            flags["zscore"] if method == "zscore" else flags["iforest"] if method == "iforest"
            else flags["zscore"] or flags["iforest"] if method == "either" else flags["zscore"] and flags["iforest"]
        )
        summary = None
        if flagged and z["feature"]:
            feature, mean = z["feature"], z["baseline_mean"]
            label = feature.replace("_", " ")
            ratio = row[feature] / mean if mean >= 1.0 else None
            change = "" if ratio is None else f" (about {ratio:.0f}x)" if ratio >= 3 else f" ({(ratio - 1) * 100:+.0f}%)"
            summary = f"{label} {row[feature]:.1f} against a 7-day baseline of {mean:.1f} for this time of day{change}"
        elif flagged:
            summary = "unusual combination of hourly features vs the 7-day baseline"
        results.append({
            "hour_start": row["hour_start"], "is_anomalous": flagged, "score": z["score"],
            "iforest_score": round(forest.score(_vector(row)), 3) if forest is not None else None,
            "feature": z["feature"], "summary": summary, "insufficient_baseline": False,
        })
    return results
