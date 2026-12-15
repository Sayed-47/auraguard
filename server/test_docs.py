"""Docs-module tests. Run: python -m unittest discover -s server -p 'test_*.py' -v"""

from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest

from app import Settings, create_app

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class DocsTestCase(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.config_path = Path(self.tempdir.name) / "docs-config.json"
        settings = Settings(database=":memory:", docs_config=self.config_path)
        self.client = TestClient(create_app(settings))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.token = json.loads(self.config_path.read_text(encoding="utf-8"))["admin_token"]

    def admin(self, method: str, path: str, token: str | None = None, **kwargs):
        headers = kwargs.pop("headers", {})
        headers["X-Admin-Token"] = self.token if token is None else token
        return getattr(self.client, method)(path, headers=headers, **kwargs)

    def set_visibility(self, **fields):
        response = self.admin("put", "/api/docs/admin", json=fields)
        self.assertEqual(response.status_code, 200, response.text)
        return response


class VisibilityTests(DocsTestCase):
    def test_public_page_is_on_by_default(self):
        self.assertEqual(self.client.get("/docs").status_code, 200)
        payload = self.client.get("/api/docs").json()
        for key in ("pitch", "team", "visibility", "live"):
            self.assertIn(key, payload)

    def test_disabled_page_returns_404_everywhere_public(self):
        self.set_visibility(enabled=False)
        for path in ("/docs", "/api/docs", "/api/docs/live", "/api/docs/team-image/tm-x"):
            self.assertEqual(self.client.get(path).status_code, 404, path)

    def test_future_window_keeps_page_closed(self):
        self.set_visibility(enabled=True, visible_from=iso(datetime.now(timezone.utc) + timedelta(hours=1)))
        self.assertEqual(self.client.get("/docs").status_code, 404)

    def test_covering_window_opens_page(self):
        now = datetime.now(timezone.utc)
        self.set_visibility(enabled=True, visible_from=iso(now - timedelta(hours=1)), visible_until=iso(now + timedelta(hours=1)))
        self.assertEqual(self.client.get("/docs").status_code, 200)

    def test_past_window_closes_page(self):
        self.set_visibility(enabled=True, visible_until=iso(datetime.now(timezone.utc) - timedelta(hours=1)))
        self.assertEqual(self.client.get("/api/docs").status_code, 404)

    def test_invalid_schedule_is_rejected(self):
        response = self.admin("put", "/api/docs/admin", json={"visible_from": "not-a-date"})
        self.assertEqual(response.status_code, 422)

    def test_admin_page_stays_reachable_when_public_page_is_off(self):
        self.set_visibility(enabled=False)
        self.assertEqual(self.client.get("/docs/admin").status_code, 200)


class AdminAuthTests(DocsTestCase):
    def test_admin_endpoints_require_the_token(self):
        for path in ("/api/docs/admin",):
            self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self.admin("get", "/api/docs/admin", token="wrong").status_code, 403)
        self.assertEqual(self.admin("get", "/api/docs/admin").status_code, 200)

    def test_token_is_not_exposed_in_public_payload(self):
        payload = self.client.get("/api/docs").text
        self.assertNotIn(self.token, payload)

    def test_env_token_overrides_the_file_token(self):
        import os
        os.environ["AURAGUARD_DOCS_TOKEN"] = "env-token-for-test"
        self.addCleanup(os.environ.pop, "AURAGUARD_DOCS_TOKEN")
        self.assertEqual(self.admin("get", "/api/docs/admin", token="env-token-for-test").status_code, 200)
        self.assertEqual(self.admin("get", "/api/docs/admin", token=self.token).status_code, 403)


class PitchTests(DocsTestCase):
    def test_pitch_edit_reflects_immediately_on_public_payload(self):
        response = self.admin("put", "/api/docs/admin", json={
            "pitch": {"tagline": "Edited tagline for the judges.", "features": ["first", "second"]},
        })
        self.assertEqual(response.status_code, 200, response.text)
        payload = self.client.get("/api/docs").json()
        self.assertEqual(payload["pitch"]["tagline"], "Edited tagline for the judges.")
        self.assertEqual(payload["pitch"]["features"], ["first", "second"])
        # Untouched fields keep their defaults.
        self.assertTrue(payload["pitch"]["problem"])

    def test_pitch_config_survives_a_config_reload(self):
        self.admin("put", "/api/docs/admin", json={"pitch": {"product_name": "AuraGuard X"}})
        from docs_module import DocsConfigStore
        reloaded = DocsConfigStore(self.config_path)
        self.assertEqual(reloaded.config["pitch"]["product_name"], "AuraGuard X")

    def test_bad_urls_are_rejected(self):
        response = self.admin("put", "/api/docs/admin", json={"pitch": {"repo_url": "javascript:alert(1)"}})
        self.assertEqual(response.status_code, 422)


class TeamTests(DocsTestCase):
    def add_member(self, name="Afnan Rahman", role="Hardware lead", email="afnan@example.com"):
        response = self.admin("post", "/api/docs/admin/team", json={"name": name, "role": role, "email": email})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["member"]

    def test_team_crud_reflects_on_public_payload(self):
        member = self.add_member()
        team = self.client.get("/api/docs").json()["team"]
        self.assertEqual([m["name"] for m in team], ["Afnan Rahman"])
        self.assertEqual(team[0]["role"], "Hardware lead")
        self.assertEqual(team[0]["email"], "afnan@example.com")
        self.assertIsNone(team[0]["image_url"])

        response = self.admin("put", f"/api/docs/admin/team/{member['id']}", json={"name": "Afnan R.", "role": "Firmware", "email": ""})
        self.assertEqual(response.status_code, 200)
        team = self.client.get("/api/docs").json()["team"]
        self.assertEqual(team[0]["name"], "Afnan R.")

        response = self.admin("delete", f"/api/docs/admin/team/{member['id']}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/docs").json()["team"], [])

    def test_blank_name_is_rejected(self):
        response = self.admin("post", "/api/docs/admin/team", json={"name": "   ", "role": "", "email": ""})
        self.assertEqual(response.status_code, 422)

    @unittest.skipUnless(HAS_PIL, "Pillow is required for image resizing")
    def test_uploaded_image_is_center_cropped_and_resized(self):
        member = self.add_member()
        source = Image.new("RGB", (400, 200), (120, 30, 40))
        buffer = BytesIO()
        source.save(buffer, format="PNG")
        buffer.seek(0)
        response = self.client.post(
            f"/api/docs/admin/team/{member['id']}/image",
            files={"image": ("photo.png", buffer, "image/png")},
            headers={"X-Admin-Token": self.token},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["size"], 256)

        served = self.client.get(f"/api/docs/team-image/{member['id']}")
        self.assertEqual(served.status_code, 200)
        resized = Image.open(BytesIO(served.content))
        self.assertEqual(resized.size, (256, 256))
        self.assertEqual(resized.format, "PNG")

        member_public = self.client.get("/api/docs").json()["team"][0]
        self.assertIn(f"/api/docs/team-image/{member['id']}?v=1", member_public["image_url"])

    @unittest.skipUnless(HAS_PIL, "Pillow is required for image resizing")
    def test_non_image_upload_is_rejected(self):
        member = self.add_member()
        response = self.client.post(
            f"/api/docs/admin/team/{member['id']}/image",
            files={"image": ("notes.txt", BytesIO(b"definitely not an image"), "text/plain")},
            headers={"X-Admin-Token": self.token},
        )
        self.assertEqual(response.status_code, 415)


class LiveDataTests(DocsTestCase):
    def test_live_payload_is_assembled_from_the_running_server(self):
        payload = self.client.get("/api/docs/live").json()
        self.assertEqual(payload["protocol"], "uno-room-v1")
        self.assertIn(payload["connection"]["status"], {"waiting", "connected", "stale", "offline"})
        self.assertIn("event_counts_by_type", payload)
        self.assertIn("diagnostics", payload)
        paths = {row["path"] for row in payload["api_routes"]}
        self.assertIn("/api/status", paths)
        self.assertIn("/api/docs", paths)  # the module lists itself
        self.assertTrue(payload["tech_stack"])

    def test_ai_model_cards_come_from_shipped_weight_files(self):
        payload = self.client.get("/api/docs/live").json()
        models = {model["id"]: model for model in payload["ai_models"]}
        self.assertIn("cry", models)
        self.assertIn("motion", models)
        self.assertEqual(models["cry"]["n_classes"], 2)
        self.assertEqual(models["motion"]["n_classes"], 3)
        self.assertTrue(models["cry"]["feature_names"])

    def test_docs_library_lists_real_files(self):
        payload = self.client.get("/api/docs/live").json()
        paths = {row["path"] for row in payload["docs_library"]}
        self.assertIn("docs/AI.md", paths)
        self.assertIn("docs/PROTOCOL.md", paths)
        self.assertIn("docs/RAG.md", paths)
        self.assertIn("docs/VISION.md", paths)


class DocsShellTests(DocsTestCase):
    def test_page_uses_the_dashboard_palette_and_sidebar(self):
        page = self.client.get("/docs")
        self.assertEqual(page.status_code, 200)
        self.assertIn("docs-sidebar", page.text)
        self.assertIn('id="docs-search"', page.text)
        self.assertIn('id="guide-view"', page.text)
        self.assertIn("side-tools", page.text)
        self.assertIn('id="ask-form"', page.text)
        self.assertNotIn("docs-top", page.text)
        self.assertLess(page.text.find("docs-sidebar"), page.text.find('id="status-pill"'))
        self.assertLess(page.text.find('id="status-pill"'), page.text.find("docs-body"))
        css = self.client.get("/docs-assets/docs.css").text
        self.assertIn("--accent:#1f6b3a", css)
        self.assertIn("--bg:#f4faf5", css)
        self.assertIn("--sidebar:#1f4a2c", css)
        self.assertIn("--brand-red:#e31637", css)
        self.assertNotIn("#1e2f62", css)
        self.assertNotIn("#141433", css)
        self.assertNotIn("#aa563d", css)

    def test_page_uses_dashboard_shape_bangla_and_bengali_font(self):
        from docs_module import DEFAULT_PITCH

        page = self.client.get("/docs").text
        i18n_pos = page.find("/docs-assets/docs-i18n.js")
        docs_pos = page.find("/docs-assets/docs.js")
        self.assertGreater(i18n_pos, 0)
        self.assertLess(i18n_pos, docs_pos)
        self.assertIn("noto-sans-bengali.woff2", page)
        self.assertIn('data-i18n="built.11.name"', page)

        css = self.client.get("/docs-assets/docs.css").text
        self.assertIn("--radius:16px", css)
        self.assertIn("border-radius:30px", css)
        self.assertIn('font-family:"Noto Sans Bengali"', css)
        self.assertIn("unicode-range:U+0980-09FF", css)
        self.assertIn("html[lang=bn] body{line-height:1.7}", css)

        script = self.client.get("/docs-assets/docs-i18n.js")
        self.assertEqual(script.status_code, 200)
        text = script.text
        self.assertIn("সারসংক্ষেপ", text)
        self.assertIn("তৈরি নয়", text)
        self.assertIn("Not built. A Bangla request is answered in English", text)
        self.assertIn("They are not a Bangla clinical translation.", text)
        for key in ("tagline", "problem", "users", "approach"):
            value = DEFAULT_PITCH[key]
            escaped = json.dumps(value)[1:-1]
            self.assertTrue(value in text or escaped in text, key)
        for feature in DEFAULT_PITCH["features"]:
            escaped = json.dumps(feature)[1:-1]
            self.assertTrue(feature in text or escaped in text, feature[:48])

        font = self.client.get("/assets/noto-sans-bengali.woff2")
        self.assertEqual(font.status_code, 200)
        self.assertEqual(font.content[:4], b"wOF2")

    def test_guide_source_is_allowlisted(self):
        response = self.client.get("/api/docs/source", params={"path": "docs/CHRONICCARE.md"})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["path"], "docs/CHRONICCARE.md")
        self.assertIn("# ChronicCare", body["markdown"])
        self.assertEqual(self.client.get("/api/docs/source", params={"path": "../server/app.py"}).status_code, 404)
        self.assertEqual(self.client.get("/api/docs/source", params={"path": "docs/../server/app.py"}).status_code, 404)
        self.assertEqual(self.client.get("/api/docs/source", params={"path": "server/app.py"}).status_code, 404)

    def test_guide_asset_is_an_image_under_docs(self):
        ok = self.client.get("/api/docs/asset", params={"path": "docs/hardware/dual-esp32-ble-wiring.png"})
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(ok.headers["content-type"], "image/png")
        self.assertEqual(self.client.get("/api/docs/asset", params={"path": "../server/app.py"}).status_code, 404)
        self.assertEqual(self.client.get("/api/docs/asset", params={"path": "docs/CHRONICCARE.md"}).status_code, 404)
        self.assertEqual(self.client.get("/api/docs/asset", params={"path": "server/data/care.sqlite3"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
