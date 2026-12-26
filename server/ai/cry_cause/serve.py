"""Serving wrapper for the classical cry-cause model (Roadmap A6).

The served artifact is ``classical_weights.json`` (exported exactly from
``classical_model.pkl``; verified probability-identical): 489-d MFCC/log-mel/spectral
features (``improve_classical.extract``) + StandardScaler + balanced
LogisticRegression, trained offline on the Donate-a-Cry corpus (457 clips).
Grouped StratifiedGroupKFold OOF (seed 42): Macro-F1 0.2276, accuracy
0.7659. The majority-class baseline is Macro-F1 0.1821 / accuracy 0.8359,
so accuracy must never be quoted without Macro-F1. Non-diagnostic caregiver
support only; not a medical device. The CLAP round-4 model (Macro-F1
~0.242) is experimental and is not served here.

The model is a lazy singleton: loaded once (warmed up at app startup in a
background thread) and reused for every request, so per-request latency is
feature extraction + one matrix multiply, not a reload.
"""

from __future__ import annotations

import io
import json
import threading
import time
from math import gcd
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL_PATH = HERE / "classical_weights.json"
CLASSES = ["hungry", "discomfort", "tired", "belly_pain", "burping"]
DISCLAIMER = (
    "Non-diagnostic caregiver support only. Not a medical device; "
    "do not use to diagnose or to decide whether a baby needs care."
)
METRICS = {
    "model": "classical 489-d features + balanced LogisticRegression",
    "evaluation": "5-fold StratifiedGroupKFold by app-instance UUID, OOF, seed 42",
    "macro_f1": 0.2276,
    "accuracy": 0.7659,
    "majority_baseline_macro_f1": 0.1821,
    "majority_baseline_accuracy": 0.8359,
    "clips": 457,
    "clap_experimental_macro_f1": 0.242,
    "clap_served": False,
}
MAX_SECONDS = 60.0
MIN_SECONDS = 0.1

_lock = threading.Lock()
_bundle = None
_load_error: str | None = None
_loaded_at: float | None = None


def _load():
    global _bundle, _load_error, _loaded_at
    if _bundle is not None:
        return _bundle
    with _lock:
        if _bundle is None:
            try:
                import numpy as np

                raw = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
                if list(raw["classes"]) != CLASSES:
                    raise ValueError(f"unexpected classes in model bundle: {raw['classes']!r}")
                bundle = {
                    "classes": raw["classes"],
                    "mean": np.asarray(raw["scaler_mean"], dtype=np.float64),
                    "scale": np.asarray(raw["scaler_scale"], dtype=np.float64),
                    "coef": np.asarray(raw["coef"], dtype=np.float64),
                    "intercept": np.asarray(raw["intercept"], dtype=np.float64),
                }
                if bundle["coef"].shape != (len(CLASSES), 489):
                    raise ValueError(f"unexpected coef shape {bundle['coef'].shape}")
                _bundle = bundle
                _load_error = None
                _loaded_at = time.time()
            except Exception as exc:  # surfaced as 503 by the endpoint, never faked
                _load_error = f"{type(exc).__name__}: {exc}"
                raise
    return _bundle


def _probs(features):
    """StandardScaler + multinomial LogisticRegression, exactly as trained."""
    import numpy as np

    bundle = _load()
    z = (np.asarray(features, dtype=np.float64) - bundle["mean"]) / bundle["scale"]
    logits = bundle["coef"] @ z + bundle["intercept"]
    exp = np.exp(logits - logits.max())
    return exp / exp.sum()


def warmup() -> bool:
    """Load the model once. Safe to call repeatedly / from a thread."""
    try:
        _load()
        # One tiny forward pass so sklearn/numpy lazy paths are hot.
        import numpy as np

        from .improve_classical import extract

        _probs(extract(np.zeros(8000)))
        return True
    except Exception:
        return False


def status() -> dict:
    return {
        "ready": _bundle is not None,
        "load_error": _load_error,
        "classes": CLASSES,
        "metrics": METRICS,
        "disclaimer": DISCLAIMER,
    }


def predict_wav_bytes(data: bytes) -> dict:
    """Predict cry cause from WAV bytes. Raises ValueError on bad audio."""
    import numpy as np
    from scipy.io import wavfile
    from scipy.signal import resample_poly

    try:
        sr, x = wavfile.read(io.BytesIO(data))
    except Exception as exc:
        raise ValueError("Could not read audio. Upload a WAV file.") from exc
    if sr <= 0 or x.size == 0:
        raise ValueError("Audio file is empty.")
    if x.ndim > 1:
        x = x[:, 0]
    duration = len(x) / float(sr)
    if duration < MIN_SECONDS:
        raise ValueError(f"Audio is too short ({duration:.2f}s); send at least {MIN_SECONDS}s.")
    if duration > MAX_SECONDS:
        raise ValueError(f"Audio is too long ({duration:.1f}s); send at most {MAX_SECONDS:.0f}s.")

    if x.dtype == np.uint8:
        wave = (x.astype(np.float64) - 128.0) / 128.0
    elif np.issubdtype(x.dtype, np.integer):
        wave = x.astype(np.float64) / float(np.iinfo(x.dtype).max + 1)
    else:
        wave = x.astype(np.float64)
        peak = float(np.abs(wave).max()) if wave.size else 0.0
        if peak > 1.0:
            wave = wave / peak
    if not np.all(np.isfinite(wave)):
        raise ValueError("Audio contains non-finite samples.")
    if sr != 8000:
        g = gcd(int(sr), 8000)
        wave = resample_poly(wave, 8000 // g, int(sr) // g)

    warnings = []
    if float(np.sqrt(np.mean(wave**2))) < 1e-4:
        warnings.append("Audio is near-silent; prediction is unreliable.")

    from .improve_classical import extract

    started = time.perf_counter()
    bundle = _load()
    probs = _probs(extract(wave))
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    prob_map = {c: round(float(v), 4) for c, v in zip(bundle["classes"], probs)}
    return {
        "label": max(prob_map, key=prob_map.get),
        "probs": prob_map,
        "model": METRICS["model"],
        "macro_f1": METRICS["macro_f1"],
        "disclaimer": DISCLAIMER,
        "warnings": warnings,
        "audio": {"sample_rate": int(sr), "duration_seconds": round(duration, 3)},
        "latency_ms": latency_ms,
    }
