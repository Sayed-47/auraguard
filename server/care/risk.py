"""Explainable multi-signal risk fusion: telemetry + anomaly results -> 0-100 score.

Deterministic rules decide the severity tier; no language model can change it.
Each triggered rule contributes a reason with its own score, the highest wins,
and additional reasons add a small bump inside the tier's band.

    CRITICAL 85-100   fall in the last hour, or sustained high-confidence crying
                      together with repeated agitation
    WARNING  50-84    hourly pattern anomaly, cry cluster, ten or more minutes of
                      crying in the last hour, link loss while armed, or a fall
                      earlier in the window
    ROUTINE   0-49    everything else

The supplied firmware reports falls and cry onsets only; it cannot label the
cause of a cry, so the acute rule uses duration, classifier confidence that
the sound is a cry, and movement, not a pain/hunger label.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Sequence

from .anomaly import AGITATION_HIGH_G, AGITATION_LOW_G

BANDS = {"ROUTINE": (0, 49), "WARNING": (50, 84), "CRITICAL": (85, 100)}
RECENT = timedelta(minutes=60)
ACK_WINDOW = timedelta(minutes=10)
SUSTAINED_CRY_SECONDS = 600
SUSTAINED_CRY_PROB = 0.75
SUSTAINED_AGITATION_SPIKES = 3
CLUSTER_EPISODES = 3


def tier_for(score: int) -> str:
    return "CRITICAL" if score >= 85 else "WARNING" if score >= 50 else "ROUTINE"


def assess(events: Sequence[dict], anomalies: Sequence[dict], now: datetime) -> dict:
    events = sorted(events, key=lambda event: event["ts"])
    recent = [event for event in events if now - event["ts"] <= RECENT]
    reasons: list[dict] = []

    for fall in (event for event in events if event["event_type"] == "FALL"):
        age = now - fall["ts"]
        acked = any(e["event_type"] == "ACK" and timedelta(0) <= e["ts"] - fall["ts"] <= ACK_WINDOW for e in events)
        peak = f" (peak {fall['imu_g_peak']:.1f} g)" if fall.get("imu_g_peak") is not None else ""
        when = fall["ts"].strftime("%H:%M UTC")
        if age <= RECENT and not acked:
            reasons.append({"code": "fall_unacknowledged", "score": 96, "detail": f"Fall reported at {when}{peak} and not yet acknowledged on the room unit."})
        elif age <= RECENT:
            reasons.append({"code": "fall_acknowledged", "score": 88, "detail": f"Fall reported at {when}{peak}; acknowledged on the room unit. Observation is still advised."})
        else:
            reasons.append({"code": "fall_earlier", "score": 70, "detail": f"Fall reported earlier in this window at {when}{peak}."})

    recent_cries = [event for event in recent if event["event_type"] == "CRY"]
    cry_seconds = sum(event.get("cry_duration_sec") or 0.0 for event in recent_cries)
    probs = [event["cry_prob"] for event in recent_cries if event.get("cry_prob") is not None]
    mean_prob = sum(probs) / len(probs) if probs else None
    spikes = sum(1 for event in recent if event.get("imu_g_peak") is not None and AGITATION_LOW_G <= event["imu_g_peak"] < AGITATION_HIGH_G)
    if cry_seconds >= SUSTAINED_CRY_SECONDS and mean_prob is not None and mean_prob >= SUSTAINED_CRY_PROB and spikes >= SUSTAINED_AGITATION_SPIKES:
        reasons.append({"code": "sustained_distress", "score": 88, "detail": f"{cry_seconds / 60:.0f} minutes of crying in the last hour (mean cry confidence {mean_prob:.2f}) with {spikes} agitation spikes."})
    elif cry_seconds >= SUSTAINED_CRY_SECONDS:
        confidence = f"mean cry confidence {mean_prob:.2f}" if mean_prob is not None else "classifier confidence unavailable"
        reasons.append({"code": "prolonged_crying", "score": 66, "detail": f"{cry_seconds / 60:.0f} minutes of crying in the last hour ({confidence})."})
    elif len(recent_cries) >= CLUSTER_EPISODES:
        reasons.append({"code": "cry_cluster", "score": 62 + min(12, 3 * (len(recent_cries) - CLUSTER_EPISODES)), "detail": f"{len(recent_cries)} cry episodes in the last hour ({cry_seconds / 60:.0f} minutes in total)."})

    flagged = [item for item in anomalies if item.get("is_anomalous")]
    recent_flagged = [item for item in flagged if now - item["hour_start"] <= timedelta(hours=4)]
    if recent_flagged:
        worst = max(recent_flagged, key=lambda item: item["score"])
        reasons.append({"code": "pattern_anomaly", "score": min(80, 60 + int(2 * max(0.0, worst["score"] - 2.5))), "detail": f"{len(recent_flagged)} of the last 4 hours deviate from this baby's baseline: {worst['summary']}."})
    elif flagged:
        worst = max(flagged, key=lambda item: item["score"])
        reasons.append({"code": "pattern_anomaly_earlier", "score": 52, "detail": f"{len(flagged)} hour(s) earlier in this window deviated from baseline: {worst['summary']}."})

    last = events[-1] if events else None
    if last is not None and last["event_type"] == "LINK_LOST" and last.get("system_armed") is not False:
        reasons.append({"code": "link_lost", "score": 56, "detail": f"The wearable link has been lost since {last['ts'].strftime('%H:%M UTC')} while the room unit is armed."})

    if reasons:
        reasons.sort(key=lambda reason: reason["score"], reverse=True)
        tier = tier_for(reasons[0]["score"])
        score = min(BANDS[tier][1], reasons[0]["score"] + min(8, 3 * (len(reasons) - 1)))
    else:
        score = min(40, 10 + 6 * len(recent_cries))
        tier = "ROUTINE"
        reasons.append({"code": "routine", "score": score, "detail": "No fall, link loss, cry cluster, or baseline deviation in this window." if events else "No telemetry was received in this window."})

    return {
        "risk_score": score,
        "severity_tier": tier,
        "reasons": reasons,
        "recent": {"cry_episodes": len(recent_cries), "cry_minutes": round(cry_seconds / 60, 1), "mean_cry_prob": round(mean_prob, 3) if mean_prob is not None else None, "agitation_spikes": spikes},
    }
