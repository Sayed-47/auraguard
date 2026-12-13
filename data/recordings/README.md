# Recorded sensor data

`imu_bench_50hz.csv` is real accelerometer and gyroscope data from the baby
unit's MPU6050, captured with the team's "BabyBand Data Collection Firmware"
while the unit was BLE-linked to the room unit.

| Column | Meaning |
| --- | --- |
| `activity` | Label selected on the device before recording |
| `session` | Session number printed by the firmware (restarts after a reboot) |
| `t_ms` | Device uptime in milliseconds; samples are 20 ms apart (50 Hz) |
| `ax_g`, `ay_g`, `az_g` | Acceleration in g (sensor range +/- 8 g) |
| `gx_dps`, `gy_dps`, `gz_dps` | Angular rate in degrees per second (sensor range +/- 2000) |

| Activity | Samples | Seconds |
| --- | --- | --- |
| REST | 638 | 12.8 |
| WALKING | 813 | 16.3 |
| RUNNING | 465 | 9.3 |
| SITTING | 463 | 9.3 |
| STANDING | 630 | 12.6 |
| LYING_DOWN | 436 | 8.7 |
| TURNING | 637 | 12.7 |
| SLIGHT_IMPACT | 694 | 13.9 |
| HARD_IMPACT | 458 | 9.2 |
| FALL_SIMULATION | 685 | 13.7 |

How it was prepared: the raw serial log contained boot messages, firmware
status lines, a crash dump and 19 truncated rows; only complete ten-field
`DATA` rows were kept (5,919 rows). Values are unchanged.

Limits to keep in mind:

- One short recording per activity, from a bench session. This is not data
  from an infant.
- The log does not say how each motion was performed or how many falls the
  `FALL_SIMULATION` recording contains, so it cannot be used to compute fall
  recall. `propose_fall_windows.py` writes
  `imu_bench_50hz_candidates.json` with `status: automatic_peaks_not_ground_truth`.
  Those peaks are not labels.
- In the impact recordings the accelerometer reaches its +/- 8 g limit and
  the gyroscope its +/- 2000 degrees-per-second limit, so peaks are clipped.

Used by `server/ai/replay.py` for two things: the `real_imu` evaluation suite
(`python -m evals.run_eval`) and the gateway's simulation mode
(`python server/app.py --simulate`).
