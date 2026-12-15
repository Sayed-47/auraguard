"""Simulation mode: run the gateway with no hardware attached.

Enabled with ``--simulate`` or ``AURAGUARD_SIMULATE=1`` (the hosted deployment
sets it in the Procfile). Instead of a serial port, this transport feeds the
monitor the same USB log lines the v2 ESP32 room unit prints, so the parser,
event store, dashboard and ChronicCare bridge run exactly as they do with
hardware.

What drives it:

- **Movement** is real: the labelled 50 Hz MPU6050 recordings in
  ``data/recordings/`` are replayed sample by sample through a port of the
  baby unit's fall logic and the shipped motion classifier
  (``server/ai/replay.py``). A FALL line is emitted only when that logic
  decides one, never on a script. The same samples are also reported as the
  baby unit's ``T`` telemetry lines (peak acceleration four times a second),
  so the dashboard graphs show the recording.
- **Sound level** in those lines is synthetic: quiet room noise between cries,
  and the peak-to-peak swing of the synthetic cry audio during a cry. While a
  cry plays, the lying-down recording supplies the acceleration.
- **Signal strength** in those lines is a scripted model: steady with small
  noise, fading in the seconds before the scripted link loss.
- **Cry episodes** are synthetic audio windows scored by the shipped cry
  classifier; CRY is sent only if the classifier's probability passes the
  firmware threshold.
- **Link loss** and the caregiver's ACK press are scripted.

Every snapshot carries a ``simulation`` object and every stored event detail
ends with a simulation marker, so nothing here can be mistaken for a live
device.
"""

from __future__ import annotations

import asyncio
import random

try:
    from .ai.features import audio_window_features
    from .ai.models import load_model
    from .ai.replay import FallReplay, load_recordings, magnitude
    from .ai.simulate import simulate_audio_window
    from .state import ROOM_V2_ACK, ROOM_V2_BANNER, ROOM_V2_LINK_LOST, Monitor
except ImportError:  # direct run: python server/app.py
    from ai.features import audio_window_features
    from ai.models import load_model
    from ai.replay import FallReplay, load_recordings, magnitude
    from ai.simulate import simulate_audio_window
    from state import ROOM_V2_ACK, ROOM_V2_BANNER, ROOM_V2_LINK_LOST, Monitor

try:
    from .ai.replay import WEIGHTS as MOTION_WEIGHTS
except ImportError:
    from ai.replay import WEIGHTS as MOTION_WEIGHTS

SAMPLES_PER_SECOND = 50
CRY_PROB_ALERT = 0.65
ACK_DELAY_SECONDS = 8
EVENT_MARKER = " [simulation: replayed recording, no hardware attached]"
SOURCE = (
    "Recorded MPU6050 bench data (data/recordings/imu_bench_50hz.csv) replayed through the baby unit's fall logic "
    "and motion classifier. Cry episodes are synthetic audio scored by the cry classifier. Link loss and ACK are scripted. "
    "In the graphs, motion is the recording; sound level is synthetic audio and signal strength is a scripted model."
)
PLAYLIST = (
    ("imu", "REST"), ("imu", "LYING_DOWN"), ("cry", 6), ("imu", "SITTING"), ("imu", "STANDING"), ("imu", "WALKING"),
    ("imu", "TURNING"), ("imu", "RUNNING"), ("link_loss", 8), ("imu", "SLIGHT_IMPACT"), ("imu", "HARD_IMPACT"), ("imu", "FALL_SIMULATION"),
)


class SimulatedTransport:
    def __init__(self, monitor: Monitor, seed: int = 7, speed: float = 1.0):
        self.monitor = monitor
        self.speed = speed
        self.rng = random.Random(seed)
        self.display_rng = random.Random(seed + 1)  # separate stream, so display values never change what the models see
        self.recordings = load_recordings()
        self.engine = FallReplay()
        self.cry_model = load_model(MOTION_WEIGHTS.with_name("cry.json"))
        self.index = -1          # playlist position
        self.second = 0          # seconds into the current item
        self.loops = 0
        self.started = False
        self.fall_pending = False
        self.ack_in: int | None = None
        self.cry_active = False
        self.cry_prob: float | None = None
        self.sample = self.recordings["REST"][0]
        self.motion_probs: list[float] | None = None
        self.last_decision: dict | None = None
        self.kind, self.argument = "boot", None
        self.pending_telemetry: list[str] = []  # T lines for the second just stepped; run() spreads them out

    def _line(self, text: str) -> None:
        self.monitor.ingest_line(text)

    def _rssi(self) -> int:
        """Scripted link strength in dBm: steady, fading over the 4 s before a scripted link loss."""
        following = PLAYLIST[(self.index + 1) % len(PLAYLIST)][0]
        remaining = self._length() - self.second
        fade = (5 - remaining) * 7 if following == "link_loss" and remaining <= 4 else 0
        return max(-95, min(-40, round(self.display_rng.gauss(-58, 2.5)) - fade))

    def _telemetry(self, second: list, swings: list[int]) -> None:
        """Queue the four T lines for one second: recorded acceleration, the given mic swings, scripted RSSI."""
        quarter = max(1, len(second) // 4)
        for index in range(4):
            window = [magnitude(sample) for sample in second[index * quarter:(index + 1) * quarter]]
            if window:  # the firmware reports the sample furthest from 1 g in each 250 ms
                peak = round(max(window, key=lambda g: abs(g - 1.0)) * 100)
                self.pending_telemetry.append(f"T,{peak},{min(4095, swings[index])},{self._rssi()}")

    def _advance(self) -> None:
        self.index += 1
        if self.index >= len(PLAYLIST):
            self.index = 0
            self.loops += 1
        self.kind, self.argument = PLAYLIST[self.index]
        self.second = 0

    def _length(self) -> int:
        if self.kind == "imu":
            return len(self.recordings[self.argument]) // SAMPLES_PER_SECOND
        return int(self.argument)

    def step(self) -> None:
        """Advance the simulation by one second of device time."""
        self.pending_telemetry = []
        if not self.started:
            self.started = True
            self.monitor.port = "simulation"
            self.monitor.event_suffix = EVENT_MARKER
            self.monitor.set_serial(True)
            self._line(ROOM_V2_BANNER)
            self._line('[BLE] Advertising as "BabyGuardian-Room" (Service 0xFFE0 / Char 0xFFE1).')
            self._line("[STATE] ARMED")
            self._advance()
        elif self.second >= self._length():
            if self.kind == "cry" and self.cry_active:
                self.cry_active = False
                self._line("[CRY] Cleared (timeout).")
            self._advance()

        link_up = True
        if self.kind == "imu":
            samples = self.recordings[self.argument]
            second = samples[self.second * SAMPLES_PER_SECOND:(self.second + 1) * SAMPLES_PER_SECOND]
            self._telemetry(second, [max(5, min(90, round(self.display_rng.gauss(28, 8)))) for _ in range(4)])
            for sample in second:
                self.sample = sample
                decision = self.engine.feed(sample)
                if decision is not None:
                    self.last_decision = {**decision, "activity": self.argument}
                    if decision["outcome"] == "fall":
                        self.fall_pending, self.ack_in = True, ACK_DELAY_SECONDS
            self.motion_probs = self.engine.classify()
        elif self.kind == "cry":
            lying = self.recordings["LYING_DOWN"]
            start = (self.second * SAMPLES_PER_SECOND) % max(1, len(lying) - SAMPLES_PER_SECOND)
            second_samples = lying[start:start + SAMPLES_PER_SECOND]
            if self.second == 0:
                bursts = simulate_audio_window(1, self.rng)
                self.cry_prob = self.cry_model.predict_proba(audio_window_features(bursts))[1]
                self.cry_active = self.cry_prob >= CRY_PROB_ALERT
                simulate_audio_window(1, self.display_rng)  # keep later display draws on the old stream
            else:
                bursts = simulate_audio_window(1, self.display_rng)
            swings = [round(max(max(burst) - min(burst) for burst in bursts[index:index + 2])) for index in range(0, 8, 2)]
            self._telemetry(second_samples, swings)
            if second_samples:
                self.sample = second_samples[-1]
            self.motion_probs = None
        elif self.kind == "link_loss":
            link_up = False
            self.motion_probs = None
            if self.second == 5:
                self._line(ROOM_V2_LINK_LOST)

        if link_up:
            self._line("[BLE RX] OK")
            if self.kind == "cry" and self.cry_active:
                self._line("[BLE RX] CRY")
            if self.fall_pending and self.second % 2 == 0:  # the baby unit resends FALL every 2 s until ACK
                self._line("[BLE RX] FALL")
                self._line("[ALARM] FALL latched!")
        if self.ack_in is not None:
            self.ack_in -= 1
            if self.ack_in <= 0:
                self.ack_in, self.fall_pending = None, False
                self._line(ROOM_V2_ACK)
        self.second += 1
        self.monitor.tick()

    async def run(self) -> None:
        while True:
            self.step()
            lines, self.pending_telemetry = self.pending_telemetry, []
            if not lines:
                await asyncio.sleep(1.0 / self.speed)
            for line in lines:
                self._line(f"[BLE RX] {line}")
                await asyncio.sleep(1.0 / self.speed / len(lines))

    async def send(self, command: dict) -> None:
        raise RuntimeError("Simulation mode has no hardware to control.")

    def status(self) -> dict:
        names = self.engine.model.class_names
        return {
            "active": True,
            "source": SOURCE,
            "phase": self.kind,
            "activity": self.argument if self.kind == "imu" else {"cry": "CRY_EPISODE", "link_loss": "LINK_LOSS"}.get(self.kind, "STARTING"),
            "second": self.second,
            "loops_completed": self.loops,
            "accel_g": round(magnitude(self.sample), 3),
            "sample": {key: round(value, 3) for key, value in zip(("ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps"), self.sample)},
            "motion_probs": {name: round(value, 3) for name, value in zip(names, self.motion_probs)} if self.motion_probs else None,
            "cry_prob": round(self.cry_prob, 3) if self.cry_prob is not None and self.kind == "cry" else None,
            "fall_pending_ack": self.fall_pending,
            "last_fall_decision": self.last_decision,
        }
