# AuraGuard camera / vision pipeline

The vision layer adds a third sensing modality next to sound and motion: a
video feed analyzed **on the gateway computer** for activity level and
movement absence. It is deliberately classical computer vision
(frame-to-frame differencing) — no cloud vision API, no frames stored, no
video ever leaves the nursery. Same privacy rule as the rest of the project.

## What it detects

| Signal | Meaning | Event |
| --- | --- | --- |
| Activity level | STILL < 0.5% changed pixels, CALM 0.5–2.5% (breathing, stirring), ACTIVE 2.5–6% (crawling, playing), HIGH > 6% (running around) | "High activity on camera" at HIGH start, "Camera activity settled" when it ends |
| No movement | Scene continuously STILL for `--camera-no-motion-seconds` (default 15 s) | **"No movement detected by camera"** (critical), "Movement seen again" when motion resumes |
| Feed health | No frames for 4+ seconds | "Camera feed lost" / connected notice |

The no-movement alert is a vision cue layered on top of the existing sound,
motion, and range signals — it is not a medical or breathing assessment.

## Hardware options

1. **USB webcam** on the gateway machine: `--camera 0` (or another index).
2. **ESP32-CAM** (the natural baby-unit companion): flash the stock
   CameraWebServer sketch, then point the gateway at its stream:
   `--camera http://192.168.1.50/stream`. The MJPEG stream is parsed with
   the standard library; OpenCV is only needed for local webcams and
   downscaling.

## Run

```bash
python -m pip install -r server/requirements-vision.txt
python server/app.py --port COM4 --camera 0
# or a remote ESP32-CAM:
python server/app.py --port COM4 --camera http://192.168.1.50/stream --camera-no-motion-seconds 20
```

The camera status appears in `GET /api/status` and the `/ws` stream under
`vision` (activity, energy, no_motion_seconds, camera, source). Camera events
flow into the same event history, dashboard, CSV export, and MCP tools as
receiver events. `AURAGUARD_CAMERA` sets the camera when running via uvicorn
(e.g., on Heroku — note dynos have no camera; this is a local-gateway feature).

## Tuning

Thresholds live in `server/vision/analyze.py` (`MotionAnalyzer`):

- `diff_threshold` (25): per-pixel change required to count — raise for noisy
  low-light sensors.
- `calm_energy` / `active_energy` / `high_energy`: fraction of frame changed
  per level. Defaults are tuned for a crib at 1–3 m; a closer camera sees
  larger fractions — raise `active_energy` if rolling over reads as ACTIVE.
- `--camera-no-motion-seconds`: the still-scene timer. Shorter is more
  sensitive but noisier (a sleeping baby is legitimately still).

## Tests

`python -m unittest server.test_vision` — synthetic scenes (static, stirring,
running, feed loss) drive the analyzer and monitor deterministically; no
camera required.
