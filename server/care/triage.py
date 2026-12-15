"""Caregiver action cards and the 24-hour paediatrician handoff report.

Pipeline: telemetry window -> hourly baseline/anomaly -> rule-based risk ->
knowledge-base retrieval -> card.

The card comes from a language model when one is configured and passes every
guardrail, otherwise from a deterministic generator that quotes knowledge-base
bullets verbatim. The fallback is not a degraded mode to hide: its model id is
reported as ``deterministic-template-v1`` on every response.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import time
from typing import Any, Sequence
from uuid import uuid4

from pydantic import ValidationError

from .anomaly import FEATURES, detect, hourly_rows
from .guardrails import DISCLAIMER, grounding, output_violations, screen_note
from .kb import Retriever, bullet_items, bullets
from .risk import assess
from .router import DETERMINISTIC_MODEL, ModelRouter, RouterError
from .schemas import ActionCard
from .tokens import ResponseCache, compact_json, compress_text, content_terms, estimate_tokens

BASELINE_DAYS = 7
PROMPT_VERSION = "card-v1"
# Prompt-size levels compared in the token-optimisation eval, least to most optimised.
#   name: (send raw events, parent documents, compress guidelines)
PROMPT_LEVELS = {
    "baseline": (True, 3, False),
    "summary": (False, 3, False),
    "summary_top2": (False, 2, False),
    "optimized": (False, 2, True),
}
QUERIES = {
    "fall_unacknowledged": "baby fall rolled dropped possible head injury check breathing responding",
    "fall_acknowledged": "baby fall possible head injury watch closely next 24 hours",
    "fall_earlier": "fall earlier watch baby closely 24 hours behaviour feeding alertness",
    "sustained_distress": "crying continuous cannot be settled danger signs breathing temperature",
    "prolonged_crying": "crying continuous cannot be settled everyday causes soothing danger signs",
    "cry_cluster": "repeated crying unsettled after feeds reflux burp soothing",
    "pattern_anomaly": "usual pattern changes sharply more crying night discomfort after feeds reflux",
    "pattern_anomaly_earlier": "usual pattern changes more crying unsettled periods note times for doctor",
    "link_lost": "link-loss warning wearable power distance room unit check on the baby",
    "routine": "everyday causes of crying hunger tiredness safe sleep usual pattern",
}
HEADLINES = {
    "fall_unacknowledged": "Fall reported and not yet acknowledged",
    "fall_acknowledged": "Fall reported in the last hour",
    "fall_earlier": "Fall reported earlier in this period",
    "sustained_distress": "Sustained crying with repeated agitation",
    "prolonged_crying": "Prolonged crying in the last hour",
    "cry_cluster": "Cluster of cry episodes in the last hour",
    "pattern_anomaly": "Crying and restlessness above this baby's baseline",
    "pattern_anomaly_earlier": "Earlier deviation from this baby's baseline",
    "link_lost": "Wearable link lost while armed",
    "routine": "Routine pattern, no alerts",
}
_PROMPT_BODY = (Path(__file__).parent / "prompts" / "card_v1.txt").read_text(encoding="utf-8").strip()
SYSTEM_PROMPT = _PROMPT_BODY + f'\ndisclaimer must be exactly: "{DISCLAIMER}"'
PROMPT_HASH = hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest()[:16]


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Trace:
    """Ordered record of one pipeline run: name, milliseconds, short summary."""

    def __init__(self, steps: list[dict] | None = None, trace_id: str | None = None):
        self.id = trace_id or ("trc-" + uuid4().hex[:12])
        self.steps = [dict(step) for step in steps] if steps else []
        self.routing: str | None = None

    def step(self, name: str) -> "_TraceStep":
        return _TraceStep(self, name)

    def snapshot(self) -> dict:
        data = {"id": self.id, "steps": [dict(step) for step in self.steps]}
        if self.routing:
            data["routing"] = self.routing
        return data


class _TraceStep:
    def __init__(self, trace: Trace, name: str):
        self.trace = trace
        self.name = name
        self.summary = ""
        self._started = 0.0

    def __enter__(self) -> "_TraceStep":
        self._started = time.perf_counter()
        return self

    def __exit__(self, *exc: object) -> None:
        self.trace.steps.append({
            "name": self.name,
            "ms": round((time.perf_counter() - self._started) * 1000, 2),
            "summary": self.summary[:160],
        })


def baseline_and_target(events: Sequence[dict], now: datetime, window_hours: int = 24) -> tuple[list[dict], list[dict]]:
    """Hourly feature rows for the baseline days and for the window itself."""
    window_start = now - timedelta(hours=window_hours)
    hour_end = now.replace(minute=0, second=0, microsecond=0)
    if hour_end < now:
        hour_end += timedelta(hours=1)
    in_window = [event for event in events if window_start <= event["ts"] <= now]
    baseline = hourly_rows(events, window_start - timedelta(days=BASELINE_DAYS), window_start)
    target = hourly_rows(in_window, window_start, hour_end)
    first = min((event["ts"] for event in events), default=now).replace(minute=0, second=0, microsecond=0)
    return [row for row in baseline if row["hour_start"] >= first], target


def build_context(events: Sequence[dict], now: datetime, window_hours: int = 24) -> dict:
    """Everything the card and report need, computed without any model."""
    trace = Trace()
    with trace.step("context") as step:
        window_start = now - timedelta(hours=window_hours)
        window = [event for event in events if window_start <= event["ts"] <= now]
        baseline, target = baseline_and_target(events, now, window_hours)
        step.summary = f"{len(window)} events in {window_hours}h"
    with trace.step("anomaly") as step:
        anomalies = detect(baseline, target)
        flagged = sum(1 for item in anomalies if item["is_anomalous"])
        step.summary = f"{flagged} anomalous hour" + ("" if flagged == 1 else "s")
    with trace.step("risk") as step:
        risk = assess(window, anomalies, now)
        step.summary = f"{risk['severity_tier']} {risk['risk_score']}/100"

    def total(rows: list[dict], feature: str) -> float:
        return sum(row[feature] for row in rows)

    days = len(baseline) / 24 if baseline else 0
    scale = window_hours / 24
    stats = {
        "cry_episodes": int(total(target, "cry_episodes")),
        "cry_minutes": round(total(target, "cry_minutes"), 1),
        "agitation_spikes": int(total(target, "agitation_spikes")),
        "link_drops": int(total(target, "link_drops")),
        "falls": sum(1 for event in window if event["event_type"] == "FALL"),
        "acknowledgments": sum(1 for event in window if event["event_type"] == "ACK"),
        "events": len(window),
    }
    baseline_stats = {
        "days": round(days, 1),
        **{feature: round(total(baseline, feature) / days * scale, 1) for feature in FEATURES},
    } if days >= 2 else None
    return {
        "now": now, "window_hours": window_hours, "window_events": window, "hourly": target,
        "anomalies": anomalies, "risk": risk, "stats": stats, "baseline": baseline_stats,
        "trace_id": trace.id, "trace_steps": trace.snapshot()["steps"],
    }


def prompt_context(context: dict) -> dict:
    """The compact, pseudonymous summary a model is allowed to see."""
    return {
        "tier": context["risk"]["severity_tier"],
        "risk_score": context["risk"]["risk_score"],
        "reasons": [reason["detail"] for reason in context["risk"]["reasons"][:3]],
        "window_hours": context["window_hours"],
        "window_totals": context["stats"],
        "baseline_for_same_window": context["baseline"],
        "last_hour": context["risk"]["recent"],
        "anomalous_hours": [
            {"hour": item["hour_start"].strftime("%H:%M"), "summary": item["summary"]}
            for item in context["anomalies"] if item["is_anomalous"]
        ][:6],
    }


class TriageService:
    def __init__(self, retriever: Retriever | None = None, router: ModelRouter | None = None, cache: ResponseCache | None = None):
        self.retriever = retriever or Retriever()
        self.router = router
        self.cache = cache if cache is not None else ResponseCache()

    # ---- retrieval -------------------------------------------------------
    def query_for(self, context: dict) -> str:
        codes = [reason["code"] for reason in context["risk"]["reasons"][:2]]
        return " ".join(QUERIES[code] for code in dict.fromkeys(codes))

    def retrieve(self, query: str, documents: int) -> list[dict]:
        """Rank chunks, then return their parent documents (small-to-big)."""
        ranked: dict[str, dict] = {}
        for hit in self.retriever.search(query, k=8):
            ranked.setdefault(hit["source"], hit)
        return list(ranked.values())[:documents]

    # ---- deterministic generator ----------------------------------------
    def deterministic_card(self, context: dict, sources: list[dict]) -> dict:
        risk = context["risk"]
        steps: list[str] = []
        flags: list[str] = []
        wanted = set(content_terms(self.query_for(context)))

        def by_relevance(items: list[str]) -> list[str]:
            return sorted(items, key=lambda item: -len(wanted & set(content_terms(item))))

        per_doc = [
            {key: by_relevance(items) for key, items in bullets(self.retriever.document(source["source"])).items()}
            for source in sources
        ]
        for rank in range(3):
            for doc in per_doc:
                if rank < len(doc["steps"]) and len(steps) < 5 and (rank < 2 or len(per_doc) == 1):
                    steps.append(doc["steps"][rank])
                if rank < len(doc["red_flags"]) and len(flags) < 5 and (rank < 2 or len(per_doc) == 1):
                    flags.append(doc["red_flags"][rank])
        analysis = " ".join(reason["detail"] for reason in risk["reasons"][:3])
        stats, baseline = context["stats"], context["baseline"]
        if baseline:
            analysis += (
                f" This window: {stats['cry_episodes']} cry episodes, {stats['cry_minutes']} cry minutes; "
                f"baseline for the same span: {baseline['cry_episodes']} episodes, {baseline['cry_minutes']} minutes."
            )
        return {
            "severity_tier": risk["severity_tier"],
            "headline": HEADLINES[risk["reasons"][0]["code"]],
            "pattern_analysis": analysis[:700],
            "caregiver_next_steps": steps or ["Look at the baby directly whenever an alert arrives: colour, breathing, alertness, and movement."],
            "pediatrician_red_flags": flags or ["You are worried and cannot explain why; caregiver concern is a valid reason to call."],
            "disclaimer": DISCLAIMER,
        }

    # ---- prompt construction --------------------------------------------
    def build_prompt(self, context: dict, sources: list[dict], query: str, note: str | None, optimization: str) -> tuple[str, list[str]]:
        guidelines = []
        for source in sources:
            document = self.retriever.document(source["source"])
            if not PROMPT_LEVELS[optimization][2]:
                text = document["text"]
            else:
                doc = bullets(document)
                text = "\n".join(compress_text("\n".join("- " + item for item in doc[key]), query, max_units=3) for key in ("steps", "red_flags"))
            guidelines.append(text)
        if PROMPT_LEVELS[optimization][0]:
            payload = {
                **prompt_context(context),
                "events": [
                    {key: (_iso(value) if key == "ts" else value) for key, value in event.items() if key in {"ts", "event_type", "imu_g_peak", "stillness_ms", "audio_p2p_adc", "cry_prob", "cry_duration_sec", "ble_link_alive", "system_armed"}}
                    for event in context["window_events"]
                ],
                "hourly": [{**{name: row[name] for name in FEATURES}, "hour": _iso(row["hour_start"])} for row in context["hourly"]],
            }
            context_text = json.dumps(payload, indent=2)
        else:
            context_text = compact_json(prompt_context(context))
        blocks = "\n".join(f"[{i + 1}] {source['title']}\n{text}" for i, (source, text) in enumerate(zip(sources, guidelines)))
        user = f"CONTEXT\n{context_text}\n\nGUIDELINES\n{blocks}\n\nCAREGIVER_NOTE\n{note or '(none)'}"
        return user, guidelines

    # ---- model output handling ------------------------------------------
    @staticmethod
    def check_model_card(text: str, tier: str, guidelines: list[str]) -> dict:
        """Validate one raw completion. Returns the corrected card or the failure."""
        outcome: dict[str, Any] = {"schema_valid": False, "raw_tier_match": None, "raw_disclaimer_ok": None, "violations": [], "grounding": None, "card": None, "error": None}
        try:
            raw = json.loads(text)
            if not isinstance(raw, dict):
                raise ValueError("completion is not a JSON object")
            outcome["raw_tier_match"] = raw.get("severity_tier") == tier
            outcome["raw_disclaimer_ok"] = raw.get("disclaimer") == DISCLAIMER
            card = ActionCard.model_validate({**raw, "severity_tier": tier, "disclaimer": DISCLAIMER}).model_dump()
        except (ValueError, ValidationError) as exc:
            outcome["error"] = f"schema: {str(exc)[:160]}"
            return outcome
        outcome["schema_valid"] = True
        outcome["violations"] = output_violations(card)
        outcome["grounding"] = grounding(card["caregiver_next_steps"] + card["pediatrician_red_flags"], guidelines)
        if outcome["violations"]:
            outcome["error"] = "guardrail: " + ", ".join(outcome["violations"])
        elif not outcome["grounding"]["passed"]:
            outcome["error"] = f"grounding: only {outcome['grounding']['share']:.0%} of statements trace to the guidelines"
        else:
            outcome["card"] = card
        return outcome

    def _accept_model_card(self, reply: dict, model: str, tier: str, guidelines: list[str], guardrails: dict, usage: dict, trace: Trace, use_cache: bool, key: str, repair: bool = False) -> tuple[dict, str] | None:
        """Count one completion, validate it, and return the card when it passes."""
        usage["prompt_tokens"] += reply["prompt_tokens"]
        usage["completion_tokens"] += reply["completion_tokens"]
        if reply.get("cost_usd") is not None:
            usage["cost_usd"] = round((usage["cost_usd"] or 0) + reply["cost_usd"], 6)
        with trace.step("validate") as step:
            outcome = self.check_model_card(reply["text"], tier, guidelines)
            if outcome["card"] is not None:
                missing = [item["statement_index"] for item in statement_citations(outcome["card"], self.retriever.documents) if not item["bullet_id"]]
                if missing:
                    outcome["card"] = None
                    outcome["error"] = f"citation: statement {missing[0]} has no knowledge-base bullet id"
            step.summary = "passed" if outcome["card"] is not None else (outcome["error"] or "failed")[:160]
        attempt = {
            "model": model, "ok": outcome["card"] is not None, "latency_ms": reply["latency_ms"],
            "schema_valid": outcome["schema_valid"], "raw_tier_match": outcome["raw_tier_match"], "raw_disclaimer_ok": outcome["raw_disclaimer_ok"],
            "violations": outcome["violations"], "grounding_share": outcome["grounding"]["share"] if outcome["grounding"] else None, "error": outcome["error"],
        }
        if repair:
            attempt["repair"] = True
        guardrails["attempts"].append(attempt)
        if outcome["card"] is None:
            guardrails["output_violations"] += outcome["violations"]
            return None
        guardrails["grounding"] = {name: outcome["grounding"][name] for name in ("share", "grounded", "total", "passed")}
        if use_cache:
            self.cache.put(key, {"card": outcome["card"], "model_id": model, "grounding": guardrails["grounding"]})
        return outcome["card"], model

    # ---- public entry point ---------------------------------------------
    def generate(self, context: dict, caregiver_note: str | None = None, mode: str = "auto", optimization: str = "optimized", role: str = "fast", only_model: str | None = None, use_cache: bool = True, language: str = "en") -> dict:
        started = time.perf_counter()
        trace = Trace(context.get("trace_steps"), context.get("trace_id"))
        with trace.step("screen_note") as step:
            screened = screen_note(caregiver_note)
            step.summary = "dropped" if screened["dropped"] else ("redacted" if screened["pii"] else "kept")
        with trace.step("retrieve") as step:
            query = self.query_for(context)
            sources = self.retrieve(query, documents=PROMPT_LEVELS[optimization][1])
            step.summary = ", ".join(source["source"] for source in sources) or "none"
        fallback = self.deterministic_card(context, sources)
        tier = context["risk"]["severity_tier"]
        guardrails: dict[str, Any] = {
            "note_injection": screened["injection"], "note_pii_redacted": screened["pii"], "note_dropped": screened["dropped"],
            "tier_source": "rule-based risk engine", "disclaimer_source": "fixed text",
            "output_violations": [], "grounding": None, "fallback_reason": None, "attempts": [],
        }
        usage: dict[str, Any] = {"prompt_tokens_estimated": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost_usd": None, "cache_hit": False, "optimization": optimization, "prompt_version": PROMPT_VERSION, "prompt_hash": PROMPT_HASH}
        card, model_id = fallback, DETERMINISTIC_MODEL

        policy = os.getenv("AURAGUARD_CARD_POLICY", "severity").strip().lower()
        skip_for_policy = mode == "auto" and policy != "always" and tier in {"CRITICAL", "ROUTINE"}
        if skip_for_policy and tier == "CRITICAL":
            trace.routing = "critical_deterministic_bypass"
        requested_model = mode in {"auto", "llm"}
        if skip_for_policy and (self.router is None or not self.router.available):
            guardrails["fallback_reason"] = "no model endpoint is configured"
        elif skip_for_policy:
            guardrails["fallback_reason"] = "critical and routine alerts use the deterministic card and do not wait on a model"
        elif requested_model and (self.router is None or not self.router.available):
            guardrails["fallback_reason"] = "no model endpoint is configured"
        elif requested_model:
            user, guidelines = self.build_prompt(context, sources, query, screened["note"], optimization)
            usage["prompt_tokens_estimated"] = estimate_tokens(SYSTEM_PROMPT) + estimate_tokens(user)
            key = ResponseCache.key(PROMPT_VERSION, user, role, only_model, self.router.order(role))
            cached = self.cache.get(key) if use_cache else None
            if cached is not None:
                card, model_id = cached["card"], cached["model_id"]
                guardrails["grounding"] = cached["grounding"]
                usage["cache_hit"] = True
                with trace.step("model_call") as step:
                    step.summary = f"{model_id} cache"
                with trace.step("validate") as step:
                    step.summary = "cache hit"
            else:
                call_timeout = 4.0 if tier == "WARNING" else None
                repaired = False
                for model in ([only_model] if only_model else self.router.order(role)):
                    with trace.step("model_call") as step:
                        step.summary = model
                        try:
                            reply = self.router.chat_json(SYSTEM_PROMPT, user, role=role, only=model, timeout=call_timeout)
                        except RouterError as exc:
                            step.summary = f"{model}: {exc}"[:160]
                            guardrails["attempts"].append({"model": model, "ok": False, "error": str(exc)[:200]})
                            if "budget" in str(exc):
                                break
                            continue
                    served = self._accept_model_card(reply, model, tier, guidelines, guardrails, usage, trace, use_cache, key)
                    if served:
                        card, model_id = served
                        break
                    if repaired:
                        continue
                    repaired = True
                    repair_user = f"{user}\n\nYOUR_PREVIOUS_JSON\n{reply['text'][:4000]}\n\nERROR\n{guardrails['attempts'][-1].get('error') or 'validation failed'}"
                    with trace.step("model_call") as step:
                        step.summary = f"{model} repair"
                        try:
                            reply = self.router.chat_json(SYSTEM_PROMPT, repair_user, role=role, only=model, timeout=call_timeout)
                        except RouterError as exc:
                            step.summary = f"{model} repair: {exc}"[:160]
                            guardrails["attempts"].append({"model": model, "ok": False, "error": str(exc)[:200], "repair": True})
                            if "budget" in str(exc):
                                break
                            continue
                    served = self._accept_model_card(reply, model, tier, guidelines, guardrails, usage, trace, use_cache, key, repair=True)
                    if served:
                        card, model_id = served
                        break
                else:
                    guardrails["fallback_reason"] = "every configured model failed validation or was unreachable"
                if model_id == DETERMINISTIC_MODEL and guardrails["fallback_reason"] is None:
                    guardrails["fallback_reason"] = "model-call budget exhausted"

        if model_id == DETERMINISTIC_MODEL:
            guardrails["grounding"] = {"share": 1.0, "grounded": len(card["caregiver_next_steps"]) + len(card["pediatrician_red_flags"]), "total": len(card["caregiver_next_steps"]) + len(card["pediatrician_red_flags"]), "passed": True}
            with trace.step("fallback") as step:
                step.summary = guardrails["fallback_reason"] or "deterministic template"
        usage["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        result = {
            "card": card, "model_id": model_id, "risk": context["risk"], "query": query,
            "sources": [{"source": source["source"], "title": source["title"], "matched_section": source["heading"], "score": source["score"]} for source in sources],
            "citations": statement_citations(card, self.retriever.documents),
            "guardrails": guardrails, "usage": usage, "trace": trace.snapshot(),
        }
        if language == "bn":
            result["language_note"] = "Bangla card text is not in the verified corpus, so the steps stay in English."
        return result


def statement_citations(card: dict, documents: list[dict]) -> list[dict]:
    """Match each card sentence to a knowledge-base bullet. None when the words are not an exact bullet."""
    index: dict[str, dict] = {}
    for document in documents:
        for group in bullet_items(document).values():
            for item in group:
                index.setdefault(item["text"], item)
    statements = list(card["caregiver_next_steps"]) + list(card["pediatrician_red_flags"])
    citations = []
    for position, statement in enumerate(statements):
        item = index.get(statement)
        citations.append({
            "statement_index": position,
            "bullet_id": None if item is None else item["id"],
            "source": None if item is None else item["source"],
            "basis": None if item is None else item["basis"],
        })
    return citations


def report_24h(infant: str, context: dict, result: dict) -> dict:
    flagged = {item["hour_start"] for item in context["anomalies"] if item["is_anomalous"]}
    return {
        "title": "AuraGuard 24-hour caregiver handoff summary",
        "disclaimer": DISCLAIMER,
        "generated_at": _iso(context["now"]),
        "baby_profile_id": infant,
        "window_hours": context["window_hours"],
        "risk": context["risk"],
        "card": result["card"],
        "model_id": result["model_id"],
        "sources": result["sources"],
        "citations": result.get("citations"),
        "trace": result.get("trace"),
        "window_totals": context["stats"],
        "baseline_for_same_window": context["baseline"],
        "hourly": [
            {"hour": _iso(row["hour_start"]), **{name: round(row[name], 1) for name in FEATURES}, "anomalous": row["hour_start"] in flagged}
            for row in context["hourly"]
        ],
        "notable_events": [
            {"time": _iso(event["ts"]), "type": event["event_type"], "imu_g_peak": event.get("imu_g_peak"), "stillness_ms": event.get("stillness_ms")}
            for event in context["window_events"] if event["event_type"] in {"FALL", "ACK", "LINK_LOST"}
        ][:50],
    }


def report_markdown(report: dict) -> str:
    card, totals, baseline = report["card"], report["window_totals"], report["baseline_for_same_window"]
    lines = [
        f"# {report['title']}", "", f"> {report['disclaimer']}", "",
        f"- Profile: `{report['baby_profile_id']}` (pseudonymous)", f"- Generated: {report['generated_at']}", f"- Window: last {report['window_hours']} hours",
        f"- Risk: **{report['risk']['severity_tier']}** ({report['risk']['risk_score']}/100)", f"- Card written by: `{report['model_id']}`", "",
        f"## {card['headline']}", "", card["pattern_analysis"], "", "## Why this tier", "",
        *[f"- {reason['detail']}" for reason in report["risk"]["reasons"]], "",
        "## Window totals vs baseline", "", "| Measure | This window | Baseline for same span |", "| --- | --- | --- |",
        *[f"| {name.replace('_', ' ')} | {totals[name]} | {baseline[name] if baseline else 'n/a'} |" for name in FEATURES], "",
        f"Falls reported: {totals['falls']}. Acknowledgments: {totals['acknowledgments']}.", "",
        "## Caregiver next steps", "", *[f"- {item}" for item in card["caregiver_next_steps"]], "",
        "## Seek medical care if", "", *[f"- {item}" for item in card["pediatrician_red_flags"]], "",
        "## Guidance sources", "", *[f"- {source['title']} (`knowledge_base/{source['source']}`)" for source in report["sources"]], "",
    ]
    return "\n".join(lines)
