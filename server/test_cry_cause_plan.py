"""Roadmap A6 honesty guard.

The classical cry-cause model is trained offline and served at
POST /api/cry-cause. This test keeps the public wording honest: real
grouped-split numbers with the majority baseline, non-diagnostic, the
better CLAP model labelled experimental/not served, no corpus audio in
the repo, and no inflated accuracy claim anywhere.
"""

import io
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
CRY = ROOT / "server" / "ai" / "cry_cause"


def read(*parts: str) -> str:
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


class CryCauseHonestyTests(unittest.TestCase):
    def test_served_classical_artifact_and_numbers(self):
        self.assertTrue((CRY / "classical_weights.json").is_file())
        self.assertTrue((CRY / "serve.py").is_file())
        text = read("server", "ai", "cry_cause", "README.md")
        lower = text.lower()
        self.assertIn("457", text)
        self.assertIn("stratifiedgroupkfold", lower)
        self.assertIn("odbl", lower)
        self.assertIn("non-diagnostic", lower)
        # Headline classical number always travels with the majority baseline.
        self.assertIn("0.2276", text)
        self.assertIn("0.1821", text)
        # CLAP is better but experimental / not served.
        self.assertIn("0.242", text)
        self.assertIn("not served", lower)
        for banned in ("95% accuracy is achievable", "our accuracy is 95", "clinically validated"):
            self.assertNotIn(banned, lower)

    def test_no_corpus_audio_committed(self):
        audio = [p.name for p in CRY.rglob("*") if p.suffix.lower() in {".wav", ".mp3", ".flac", ".ogg"}]
        self.assertEqual(audio, [])
        self.assertIn("data/donateacry_corpus/", read(".gitignore"))

    def test_status_pages_match_reality(self):
        readme = read("README.md")
        built = readme.split("## What is and is not built", 1)[1].split("## Run with hardware", 1)[0]
        self.assertIn("/api/cry-cause", built)
        self.assertIn("0.2276", built)
        self.assertNotIn("training scheduled next", built)

        roadmap = read("docs", "ROADMAP.md")
        self.assertIn("esc-50", roadmap.lower())
        self.assertIn("classical model trained and served", roadmap.lower())
        self.assertNotIn("server/ai/cry_cause/` is a readme only", roadmap.lower())

        ai = read("docs", "AI.md")
        self.assertIn("/api/cry-cause", ai)
        self.assertIn("0.2276", ai)
        self.assertNotIn("no weights, training run, or metric exist", ai.lower())

        pitch = read("docs", "pitch", "AIBC_PORTAL_ANSWERS.md")
        self.assertNotIn("There is no cry-cause model.", pitch)
        self.assertIn("0.2276", pitch)
        self.assertIn("non-diagnostic", pitch.lower())

        chronic = read("docs", "CHRONICCARE.md")
        not_built = chronic.split("## What is not built", 1)[1]
        self.assertIn("care does not read a cry-cause label", not_built.lower())
        self.assertNotIn("no model is trained", not_built.lower())

    def test_predict_synthetic_wav(self):
        import numpy as np
        from scipy.io import wavfile

        from server.ai.cry_cause.serve import CLASSES, predict_wav_bytes, warmup

        self.assertTrue(warmup())
        sr = 8000
        t = np.arange(sr * 2) / sr
        wave = (0.3 * np.sin(2 * np.pi * 440 * t) * 32767).astype(np.int16)
        buf = io.BytesIO()
        wavfile.write(buf, sr, wave)
        result = predict_wav_bytes(buf.getvalue())
        self.assertIn(result["label"], CLASSES)
        self.assertEqual(sorted(result["probs"]), sorted(CLASSES))
        self.assertAlmostEqual(sum(result["probs"].values()), 1.0, places=2)
        self.assertIn("Non-diagnostic", result["disclaimer"])
        with self.assertRaises(ValueError):
            predict_wav_bytes(b"not a wav")


if __name__ == "__main__":
    unittest.main()
