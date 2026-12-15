"""Tool implementations behind the AuraGuard MCP server.

Kept dependency-free (no ``mcp`` import) so the behavior is fully unit-tested;
``server/mcp_server.py`` is a thin FastMCP wrapper around these functions.

Permission model: the server runs in ``readonly`` mode by default. Any tool
that could change device or session state requires
``AURAGUARD_MCP_PERMISSIONS=full`` and still only works when the active
protocol actually supports hardware controls.
"""

from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
from typing import Any

try:
    from server.ai.docs_retrieval import Bm25Index, load_corpus
    from server.state import Monitor, Store
except ImportError:  # server/ on sys.path
    from ai.docs_retrieval import Bm25Index, load_corpus
    from state import Monitor, Store

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WEIGHTS_DIR = PROJECT_ROOT / "server" / "ai" / "weights"

READONLY_TOOLS = (
    "get_baby_status",
    "list_events",
    "get_history",
    "export_events_csv",
    "get_ai_insights",
    "search_auraguard_docs",
    "ask_auraguard",
    "get_risk_summary",
    "get_action_card",
    "get_24h_report",
    "get_eval_summary",
)
CONTROL_TOOLS = ("acknowledge_alerts",)


def permissions() -> str:
    value = os.getenv("AURAGUARD_MCP_PERMISSIONS", "readonly").strip().lower()
    return value if value in {"readonly", "full"} else "readonly"


class ToolBox:
    """Shared state for tool calls: one monitor over one session database."""

    def __init__(self, monitor: Monitor, docs_root: Path | None = None):
        self.monitor = monitor
        self._docs_root = docs_root
        self._index: Bm25Index | None = None

    @classmethod
    def from_database(cls, database: str | Path, protocol: str = "uno-room-v1") -> "ToolBox":
        return cls(Monitor(Store(database), protocol=protocol))

    def _docs_index(self) -> Bm25Index:
        if self._index is None:
            root = self._docs_root or PROJECT_ROOT
            self._index = Bm25Index(load_corpus(root))
        return self._index

    # ----- read-only tools -----
    def get_baby_status(self) -> dict[str, Any]:
        snapshot = self.monitor.snapshot()
        status: dict[str, Any] = {
            "protocol": snapshot["protocol"],
            "connection": snapshot["connection"]["status"],
            "serial": snapshot["connection"]["serial"],
            "diagnostics": snapshot["diagnostics"],
        }
        receiver = snapshot.get("receiver")
        status["live_serial"] = snapshot["connection"]["serial"]
        if not snapshot["connection"]["serial"]:
            status["note"] = "No serial port is open in this process. Live flags stay waiting until a gateway is attached. Stored events are still readable."
        if receiver:
            status["receiver"] = {
                "status": receiver["status"],
                "armed": receiver["armed"],
                "fall_active": receiver["fall_active"],
                "cry_active": receiver["cry_active"],
                "wander_active": receiver.get("wander_active"),
                "link_lost": receiver["link_lost"],
                "counters": receiver["counters"],
                "last_line": receiver["last_line"],
            }
        return status

    def list_events(self, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 2000))
        return self.monitor.store.events(limit)

    def get_history(self, limit: int = 120) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 86400))
        return self.monitor.store.history(limit)

    def export_events_csv(self, limit: int = 2000) -> str:
        rows = self.list_events(limit)
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["timestamp", "type", "severity", "title", "detail", "acknowledged"])
        for row in rows:
            writer.writerow([row["timestamp"], row["type"], row["severity"], row["title"], row["detail"], row["acknowledged"]])
        return output.getvalue()

    def get_ai_insights(self) -> dict[str, Any]:
        insights: dict[str, Any] = {"models": {}, "fusion": {}, "range": {}}
        for name in ("motion", "cry"):
            path = WEIGHTS_DIR / f"{name}.json"
            if path.is_file():
                payload = json.loads(path.read_text(encoding="utf-8"))
                insights["models"][name] = {
                    "kind": payload["kind"],
                    "classes": payload["class_names"],
                    "features": payload["feature_names"],
                }
        from server.ai import fusion, proximity

        insights["fusion"] = {
            "fall_prob_alert": fusion.FALL_PROB_ALERT,
            "active_prob_veto": fusion.ACTIVE_PROB_VETO,
            "cry_prob_alert": fusion.CRY_PROB_ALERT,
            "rule": "AI may veto a play-like trigger; it can never silence the stillness gate.",
        }
        insights["range"] = {
            "near_dbm": proximity.NEAR_ENTER_DBM,
            "far_dbm": proximity.FAR_ENTER_DBM,
            "hysteresis_db": proximity.HYSTERESIS_DB,
            "wander_after_seconds": proximity.WANDER_AFTER_SECONDS,
        }
        return insights

    def search_auraguard_docs(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")
        return self._docs_index().search(query.strip(), limit)

    def ask_auraguard(self, question: str, limit: int = 6) -> dict[str, Any]:
        """Grounded answer over the docs and the recent event history."""
        try:
            from .ai.rag import GroundedAssistant
        except ImportError:
            from ai.rag import GroundedAssistant

        if not isinstance(limit, int) or not 1 <= limit <= 12:
            raise ValueError("limit must be an integer between 1 and 12")
        assistant = getattr(self, "_assistant", None)
        if assistant is None:
            try:
                from server.care.router import ModelRouter
            except ImportError:
                from care.router import ModelRouter
            assistant = GroundedAssistant(docs_root=self._docs_root, router=ModelRouter())
            self._assistant = assistant
        return assistant.answer(question, events=self.monitor.store.events(200), limit=limit)

    def _triage(self):
        service = getattr(self, "_triage_service", None)
        if service is None:
            try:
                from server.care.triage import TriageService
            except ImportError:
                from care.triage import TriageService
            service = TriageService()
            self._triage_service = service
        return service

    def _synthetic(self, scenario: str):
        try:
            from server.care import simulate as care_simulate
            from server.care.triage import build_context
        except ImportError:
            from care import simulate as care_simulate
            from care.triage import build_context
        if scenario not in care_simulate.SCENARIOS:
            raise ValueError(f"scenario must be one of: {', '.join(care_simulate.SCENARIOS)}")
        events, now = care_simulate.generate(scenario, 7)
        context = build_context(events, now, 24)
        result = self._triage().generate(context, mode="deterministic")
        return context, result

    def get_risk_summary(self, scenario: str = "normal_night") -> dict[str, Any]:
        """Risk score for a labelled synthetic scenario. Not a connected infant."""
        context, _result = self._synthetic(scenario)
        return {"synthetic": True, "scenario": scenario, "risk": context["risk"], "note": "Computed from a labelled synthetic scenario, not from a connected infant."}

    def get_action_card(self, scenario: str = "normal_night") -> dict[str, Any]:
        """Deterministic caregiver card for a labelled synthetic scenario."""
        _context, result = self._synthetic(scenario)
        return {"synthetic": True, "scenario": scenario, "model_id": result["model_id"], "card": result["card"], "citations": result["citations"]}

    def get_24h_report(self, scenario: str = "normal_night") -> dict[str, Any]:
        """24-hour handoff for a labelled synthetic scenario."""
        try:
            from server.care.triage import report_24h
        except ImportError:
            from care.triage import report_24h
        context, result = self._synthetic(scenario)
        report = report_24h("anon_infant_demo", context, result)
        report["synthetic"] = True
        report["scenario"] = scenario
        return report

    def get_eval_summary(self) -> dict[str, Any]:
        """Selected defaults and timestamp from the committed evaluation report."""
        path = PROJECT_ROOT / "evals" / "latest_eval_report.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        return {"generated_at": report.get("generated_at"), "selected": report.get("selected"), "quick": report.get("quick")}

    # ----- permission-gated control tool -----
    def acknowledge_alerts(self) -> dict[str, Any]:
        if permissions() != "full":
            return {
                "ok": False,
                "error": "permission_denied",
                "detail": "acknowledge_alerts requires AURAGUARD_MCP_PERMISSIONS=full. Read-only mode is the default.",
            }
        if not self.monitor.hardware_controls:
            return {
                "ok": False,
                "error": "controls_unsupported",
                "detail": "The active protocol has no verified hardware-control path. Use the receiver's physical ACK button or the dashboard.",
            }
        try:
            command = self.monitor.prepare_command("acknowledge")
        except (ConnectionError, RuntimeError, ValueError) as exc:
            return {"ok": False, "error": "unavailable", "detail": str(exc)}
        return {"ok": True, "command_id": command["id"], "status": "pending",
                "detail": "Acknowledge prepared; complete it through the gateway's serial transport."}


def tool_manifest() -> list[dict[str, str]]:
    """Names and permission tier of every exposed tool (for docs/tests)."""
    rows = [{"name": name, "tier": "readonly"} for name in READONLY_TOOLS]
    rows += [{"name": name, "tier": "full"} for name in CONTROL_TOOLS]
    return rows
