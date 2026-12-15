"""HTTP routes for the ChronicCare layer (mounted by server/app.py under /api/v1)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import asyncio
import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from . import simulate
from .access import gate_mode, require_ingest, require_report
from .anomaly import DEFAULT_METHOD
from .guardrails import DISCLAIMER
from .notify import Notifier
from .kb import DEFAULT_STRATEGY, Retriever
from .router import DETERMINISTIC_MODEL, ModelRouter
from .schemas import SimulateRequest, TelemetryEvent, TriageRequest
from .store import CareStore
from .tokens import ResponseCache
from .triage import BASELINE_DAYS, TriageService, build_context, report_24h, report_markdown

HERE = Path(__file__).resolve().parent
EVAL_REPORT = HERE.parents[1] / "evals" / "latest_eval_report.json"
DEFAULT_DB = HERE.parent / "data" / "care.sqlite3"
MAX_BATCH = 500
# Receiver events (server/state.py) that map onto telemetry event types.
_BRIDGE = {
    ("fall", "critical"): "FALL",
    ("cry", "warning"): "CRY",
}
_BRIDGE_TITLES = {"Alarm acknowledged": "ACK", "Room unit reports link lost": "LINK_LOST", "Link restored": "OK", "Wearable connected": "OK"}
_METRIC_KEYS = ("imu_g_peak", "stillness_ms", "audio_p2p_adc", "cry_prob", "cry_duration_sec")


class CareService:
    def __init__(self, database: str | Path = ":memory:", router: ModelRouter | None = None):
        self.store = CareStore(database)
        self.router = router if router is not None else ModelRouter(on_call=self.store.log_call, spend_usd=self.store.spend_usd)
        self.triage = TriageService(Retriever(), self.router, ResponseCache())
        self.notifier = Notifier()
        self.infant = os.getenv("AURAGUARD_INFANT_ID", "anon_infant_demo")
        self.device = "auraguard-room-01"

    def ingest(self, event: TelemetryEvent) -> bool:
        return self.store.add_event(event.row())

    def bridge_event(self, event: dict) -> None:
        """Mirror a live receiver event into the telemetry store."""
        if event.get("title") == "Sound alert ended" and event.get("cry_duration_sec") is not None:
            self.store.set_latest_cry_duration(self.infant, float(event["cry_duration_sec"]))
            return
        kind = _BRIDGE_TITLES.get(event.get("title", "")) or _BRIDGE.get((event.get("type"), event.get("severity")))
        if kind is None:
            return
        try:
            ts = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            ts = datetime.now(timezone.utc)
        row = {"infant": self.infant, "device": self.device, "ts": ts, "event_type": kind,
               "ble_link_alive": kind != "LINK_LOST", "system_armed": True if kind in {"FALL", "LINK_LOST"} else None}
        for key in _METRIC_KEYS:
            if event.get(key) is not None:
                row[key] = event[key]
        self.store.add_event(row)

    def context(self, infant: str, window_hours: int, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        events = self.store.events(infant, now - timedelta(hours=window_hours, days=BASELINE_DAYS), now + timedelta(seconds=1))
        return build_context(events, now, window_hours)

    def close(self) -> None:
        self.store.close()


def _public(result: dict, context: dict, notification: dict | None = None) -> dict:
    data = {
        "card": result["card"], "model_id": result["model_id"],
        "risk": context["risk"], "window_totals": context["stats"], "baseline_for_same_window": context["baseline"],
        "anomalous_hours": [{"hour": item["hour_start"].strftime("%Y-%m-%dT%H:00Z"), "score": item["score"], "summary": item["summary"]} for item in context["anomalies"] if item["is_anomalous"]],
        "insufficient_baseline": any(item.get("insufficient_baseline") for item in context["anomalies"]),
        "sources": result["sources"], "citations": result.get("citations"), "guardrails": result["guardrails"], "usage": result["usage"],
        "disclaimer": DISCLAIMER,
        "trace": result.get("trace"),
    }
    if result.get("language_note"):
        data["language_note"] = result["language_note"]
    if notification is not None:
        data["notification"] = notification
    return data


def register_care_routes(app: FastAPI, settings: Any) -> None:
    """Open the care store. ``settings.database`` is the dashboard session file and is not reused.

    ``:memory:`` keeps care rows in memory for tests. ``settings.care_database`` or
    ``AURAGUARD_CARE_DB`` selects the care file. Mixing the two schemas in the
    session file is not what this route does.
    """
    care_database = getattr(settings, "care_database", None)
    session = getattr(settings, "database", None)
    if care_database is not None:
        path = care_database
    elif str(session) == ":memory:" and not os.getenv("AURAGUARD_CARE_DB"):
        path = ":memory:"
    else:
        path = Path(os.getenv("AURAGUARD_CARE_DB") or DEFAULT_DB)
    service = CareService(path)
    app.state.care = service

    @app.post("/api/v1/telemetry", status_code=202, summary="Ingest one validated telemetry event or a batch")
    async def ingest(request: Request):
        require_ingest(request)
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(400, "JSON body required.")
        items = body if isinstance(body, list) else [body]
        if not 1 <= len(items) <= MAX_BATCH:
            raise HTTPException(413, f"Send between 1 and {MAX_BATCH} events per request.")
        try:
            events = [TelemetryEvent.model_validate(item) for item in items]
        except Exception as exc:
            raise HTTPException(422, f"Telemetry failed schema validation: {str(exc)[:400]}")
        accepted = sum(1 for event in events if service.ingest(event))
        return {"accepted": accepted, "duplicates": len(events) - accepted}

    @app.post("/api/v1/triage/summary", summary="Risk score and guardrailed caregiver action card")
    async def triage(body: TriageRequest, request: Request):
        mode, note = gate_mode(request, body.mode, "triage")
        context = service.context(body.baby_profile_id, body.window_hours)
        result = await asyncio.to_thread(service.triage.generate, context, body.caregiver_note, mode, "optimized", "fast", None, True, body.language)
        if note and result["guardrails"]["fallback_reason"] is None:
            result["guardrails"]["fallback_reason"] = note
        report_id = service.store.add_report(body.baby_profile_id, body.window_hours, result)
        data = {"report_id": report_id, **_public(result, context, service.notifier.maybe_send(result["card"]))}
        if note:
            data["access_note"] = note
        return data

    @app.get("/api/v1/report/24h", summary="24-hour handoff report (JSON or Markdown)")
    async def report(request: Request, baby_profile_id: str = Query(default="anon_infant_demo", pattern=r"^[a-z0-9][a-z0-9_-]{2,39}$"), format: str = Query(default="json", pattern="^(json|markdown)$")):
        require_report(request)
        context = service.context(baby_profile_id, 24)
        result = service.triage.generate(context, mode="deterministic")
        data = report_24h(baby_profile_id, context, result)
        if format == "markdown":
            return PlainTextResponse(report_markdown(data), media_type="text/markdown; charset=utf-8")
        return data

    @app.post("/api/v1/demo/simulate", summary="Run a labelled synthetic scenario through the full pipeline")
    async def demo(body: SimulateRequest, request: Request):
        mode, note = gate_mode(request, body.mode, "demo")
        events, now = simulate.generate(body.scenario, body.seed)
        context = build_context(events, now, 24)
        result = await asyncio.to_thread(service.triage.generate, context, body.caregiver_note, mode, "optimized", "fast", None, True, body.language)
        if note and result["guardrails"]["fallback_reason"] is None:
            result["guardrails"]["fallback_reason"] = note
        data = report_24h(simulate.INFANT, context, result)
        payload = {
            "scenario": body.scenario, "description": simulate.SCENARIOS[body.scenario],
            "synthetic": True, "note": "All telemetry in this response is simulated. cry_prob values are real outputs of the shipped cry classifier on synthetic audio.",
            **_public(result, context, {"sent": False, "reason": "synthetic"}), "hourly": data["hourly"], "notable_events": data["notable_events"],
            "report_markdown": report_markdown(data),
        }
        if note:
            payload["access_note"] = note
        return payload

    @app.get("/api/v1/models", summary="Model registry, routing order, and per-model call statistics")
    async def models():
        return {
            **service.router.describe(),
            "cache": service.triage.cache.stats(),
            "retrieval_strategy": DEFAULT_STRATEGY,
            "anomaly_method": DEFAULT_METHOD,
            "deterministic_model": DETERMINISTIC_MODEL,
            "telemetry_events_stored": service.store.count(),
        }

    @app.get("/api/v1/evals/latest", summary="Latest committed evaluation report")
    async def evals():
        if not EVAL_REPORT.is_file():
            raise HTTPException(404, "No evaluation report has been generated. Run: python -m evals.run_eval")
        return json.loads(EVAL_REPORT.read_text(encoding="utf-8"))
