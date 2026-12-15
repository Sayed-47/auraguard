"""Roadmap A6 is a written plan. It must not look like a trained cry-cause model."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
STUB = ROOT / "server" / "ai" / "cry_cause"


class CryCausePlanTests(unittest.TestCase):
    def test_directory_is_only_a_readme(self):
        names = sorted(path.name for path in STUB.iterdir())
        self.assertEqual(names, ["README.md"])
        text = (STUB / "README.md").read_text(encoding="utf-8").lower()
        self.assertIn("not implemented", text)
        self.assertIn("donateacry_corpus", text)
        self.assertIn("457", text)
        self.assertIn("stratifiedgroupkfold", text)
        self.assertIn("odbl", text)
        roadmap = (ROOT / "docs" / "ROADMAP.md").read_text(encoding="utf-8").lower()
        self.assertIn("esc-50", roadmap)
        self.assertIn("not downloaded, not trained", roadmap)
        for banned in ("our accuracy", "our f1", "model is trained", "weights.json"):
            self.assertNotIn(banned, text)

    def test_audio_download_is_gitignored_and_status_pages_stay_honest(self):
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("data/donateacry_corpus/", ignore)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        not_built = readme.split("## What is and is not built", 1)[1].split("## Run with hardware", 1)[0]
        self.assertIn("A cry-cause classifier", not_built)
        self.assertIn("training scheduled next", not_built)
        limits = (ROOT / "docs" / "pitch" / "AIBC_PORTAL_ANSWERS.md").read_text(encoding="utf-8")
        self.assertIn("There is no cry-cause model.", limits)
        self.assertIn("Planned next milestone (Roadmap A6)", limits)
        chronic = (ROOT / "docs" / "CHRONICCARE.md").read_text(encoding="utf-8")
        self.assertIn("A cry-cause classifier", chronic.split("## What is not built", 1)[1])
