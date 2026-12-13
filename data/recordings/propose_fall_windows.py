"""Propose impact windows in the bench recording. These are not fall labels.

The script finds high peaks in acceleration magnitude and writes
``imu_bench_50hz_candidates.json``. A person still has to mark which peaks
are falls. Do not use the file to compute recall.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "imu_bench_50hz.csv"
OUTPUT = HERE / "imu_bench_50hz_candidates.json"
PEAK_G = 3.5
REFRACTORY = 100  # samples, 2 seconds at 50 Hz


def main() -> None:
    rows = []
    with SOURCE.open(newline="", encoding="utf-8") as handle:
        for index, row in enumerate(csv.DictReader(handle)):
            ax, ay, az = float(row["ax_g"]), float(row["ay_g"]), float(row["az_g"])
            rows.append({"i": index, "activity": row["activity"], "mag": math.sqrt(ax * ax + ay * ay + az * az)})
    peaks = []
    last = -REFRACTORY
    for index, row in enumerate(rows):
        if row["mag"] < PEAK_G or index - last < REFRACTORY:
            continue
        neighbourhood = rows[max(0, index - 25): index + 26]
        if row["mag"] < max(item["mag"] for item in neighbourhood):
            continue
        last = index
        peaks.append({
            "start_idx": max(0, index - 50),
            "impact_idx": index,
            "end_idx": min(len(rows) - 1, index + 75),
            "activity": row["activity"],
            "peak_g": round(row["mag"], 3),
        })
    payload = {
        "status": "automatic_peaks_not_ground_truth",
        "source": "data/recordings/imu_bench_50hz.csv",
        "note": "Peaks of acceleration magnitude at or above 3.5 g, at least 2 seconds apart. These are not labelled falls. Fall recall is still unknown.",
        "samples": len(rows),
        "candidates": peaks,
    }
    OUTPUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(peaks)} candidates to {OUTPUT.name}")


if __name__ == "__main__":
    main()
