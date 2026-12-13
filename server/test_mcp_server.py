"""Tests for the AuraGuard MCP tool implementations and docs retrieval."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
import unittest
from unittest.mock import patch

from server.ai.docs_retrieval import Bm25Index, MAX_CHUNK_CHARS, chunk_markdown, load_corpus
from server.mcp_tools import CONTROL_TOOLS, READONLY_TOOLS, ToolBox, tool_manifest
from server.state import Clock, Monitor, Store

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


class TestClock(Clock):
    def __init__(self):
        self.value = 100.0

    def monotonic(self):
        return self.value

    def now(self):
        return datetime(2026, 11, 1, tzinfo=timezone.utc) + timedelta(seconds=self.value)


def make_box() -> ToolBox:
    monitor = Monitor(Store(":memory:"), protocol="uno-room-v1", clock=TestClock())
    monitor.set_serial(True)
    monitor.ingest_line("Room unit ready. Cry detection comes from the baby unit (CRY messages).")
    monitor.ingest_line("!!! FALL ALERT from baby unit !!!")
    monitor.ingest_line("!!! WANDER - baby near Bluetooth range limit !!!")
    return ToolBox(monitor, docs_root=ROOT)


class RetrievalTests(unittest.TestCase):
    def test_chunking_respects_size_and_overlap(self):
        long_body = ("Paragraph one. " * 40 + "\n\n") * 12
        chunks = chunk_markdown(f"# Title\n\n{long_body}", "test.md")
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk["text"]), MAX_CHUNK_CHARS + 300)  # overlap allowance
        self.assertEqual(chunks[0]["heading"], "Title")

    def test_corpus_loads_project_docs(self):
        chunks = load_corpus(ROOT)
        sources = {c["source"] for c in chunks}
        self.assertIn("README.md", sources)
        self.assertIn("docs/AI.md", sources)
        self.assertIn("docs/PROTOCOL.md", sources)

    def test_search_finds_relevant_sections(self):
        index = Bm25Index(load_corpus(ROOT))
        results = index.search("fall detection gyroscope running veto", 5)
        self.assertTrue(results)
        self.assertTrue(any("AI.md" in r["source"] for r in results))
        results = index.search("wander bluetooth range RSSI", 5)
        self.assertTrue(any("AI.md" in r["source"] or "PROTOCOL" in r["source"] for r in results))
        self.assertEqual(index.search("", 5), [])
        self.assertEqual(index.search("zzzqqq nonexistentterm", 5), [])


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.box = make_box()

    def test_get_baby_status_shape(self):
        status = self.box.get_baby_status()
        self.assertEqual(status["protocol"], "uno-room-v1")
        self.assertIn("receiver", status)
        self.assertTrue(status["receiver"]["fall_active"])
        self.assertTrue(status["receiver"]["wander_active"])
        self.assertEqual(status["receiver"]["counters"]["fall_reports"], 1)
        self.assertEqual(status["receiver"]["counters"]["wander_reports"], 1)

    def test_list_events_and_csv(self):
        events = self.box.list_events(10)
        titles = {e["title"] for e in events}
        self.assertIn("Fall alert", titles)
        self.assertIn("Baby near Bluetooth range limit", titles)
        csv_text = self.box.export_events_csv(10)
        self.assertTrue(csv_text.startswith("timestamp,type,severity,title,detail,acknowledged"))
        self.assertIn("Fall alert", csv_text)

    def test_get_ai_insights_reads_shipped_weights(self):
        insights = self.box.get_ai_insights()
        self.assertEqual(insights["models"]["motion"]["classes"], ["normal", "active", "fall"])
        self.assertEqual(insights["models"]["cry"]["classes"], ["other", "cry"])
        self.assertEqual(insights["fusion"]["fall_prob_alert"], 0.55)
        self.assertEqual(insights["range"]["wander_after_seconds"], 8.0)

    def test_search_docs_tool(self):
        results = self.box.search_auraguard_docs("how does the cry classifier work", 3)
        self.assertTrue(results)
        self.assertIn("snippet", results[0])
        with self.assertRaises(ValueError):
            self.box.search_auraguard_docs("   ")

    def test_acknowledge_gated_by_permission(self):
        with patch.dict(os.environ, {"AURAGUARD_MCP_PERMISSIONS": "readonly"}):
            result = self.box.acknowledge_alerts()
            self.assertFalse(result["ok"])
            self.assertEqual(result["error"], "permission_denied")

    def test_acknowledge_full_mode_uno_room(self):
        with patch.dict(os.environ, {"AURAGUARD_MCP_PERMISSIONS": "full"}):
            result = self.box.acknowledge_alerts()
            self.assertFalse(result["ok"])  # uno-room-v1 has no verified control path
            self.assertEqual(result["error"], "controls_unsupported")

    def test_acknowledge_full_mode_control_protocol(self):
        monitor = Monitor(Store(":memory:"), protocol="json-v1", clock=TestClock())
        box = ToolBox(monitor)
        with patch.dict(os.environ, {"AURAGUARD_MCP_PERMISSIONS": "full"}):
            result = box.acknowledge_alerts()
            self.assertFalse(result["ok"])  # no serial connection yet
            self.assertEqual(result["error"], "unavailable")
            monitor.set_serial(True)
            monitor.ingest({"type": "telemetry", "state": "fall", "bt_connected": True, "wearable_age_ms": 10})
            result = box.acknowledge_alerts()
            self.assertTrue(result["ok"])
            self.assertEqual(result["status"], "pending")

    def test_care_tools_use_a_labelled_synthetic_scenario(self):
        card = self.box.get_action_card("fall_emergency")
        self.assertTrue(card["synthetic"])
        self.assertEqual(card["card"]["severity_tier"], "CRITICAL")
        self.assertTrue(all(item["bullet_id"] for item in card["citations"]))
        summary = self.box.get_risk_summary("fall_emergency")
        self.assertEqual(summary["risk"]["severity_tier"], "CRITICAL")
        self.assertTrue(summary["synthetic"])
        report = self.box.get_24h_report("normal_night")
        self.assertTrue(report["synthetic"])
        self.assertIn("card", report)
        evaluation = self.box.get_eval_summary()
        self.assertIn("selected", evaluation)
        with self.assertRaises(ValueError):
            self.box.get_action_card("not-a-scenario")

    def test_ask_auraguard_tool(self):
        result = self.box.ask_auraguard("was there a fall alert?")
        self.assertIn("answer", result)
        self.assertTrue(any(c["source"] == "events" for c in result["citations"]))
        with self.assertRaises(ValueError):
            self.box.ask_auraguard("ok", limit=99)

    def test_manifest_covers_all_tools(self):
        names = {row["name"] for row in tool_manifest()}
        self.assertEqual(names, set(READONLY_TOOLS) | set(CONTROL_TOOLS))
        tiers = {row["name"]: row["tier"] for row in tool_manifest()}
        for name in CONTROL_TOOLS:
            self.assertEqual(tiers[name], "full")

    def test_fastmcp_server_module_builds(self):
        try:
            from server import mcp_server
        except ImportError:
            self.skipTest("mcp package not installed")
        mcp_server.configure(make_box())
        self.assertIsNotNone(mcp_server.toolbox())


if __name__ == "__main__":
    unittest.main()
