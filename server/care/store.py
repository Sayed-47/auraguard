"""SQLite persistence for telemetry, triage reports, and the model-call audit log."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any
from uuid import uuid4

MAX_TELEMETRY_ROWS = 200_000
MAX_REPORT_ROWS = 2_000
MAX_CALL_ROWS = 5_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS telemetry_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    infant TEXT NOT NULL,
    device TEXT NOT NULL,
    ts TEXT NOT NULL,
    event_type TEXT NOT NULL,
    imu_g_peak REAL,
    stillness_ms INTEGER,
    audio_p2p_adc INTEGER,
    ble_link_alive INTEGER,
    system_armed INTEGER,
    cry_prob REAL,
    cry_duration_sec REAL,
    received_at TEXT NOT NULL,
    UNIQUE (infant, device, ts, event_type)
);
CREATE INDEX IF NOT EXISTS telemetry_infant_ts ON telemetry_events (infant, ts);
CREATE TABLE IF NOT EXISTS triage_reports (
    id TEXT PRIMARY KEY,
    infant TEXT NOT NULL,
    created_at TEXT NOT NULL,
    window_hours INTEGER NOT NULL,
    model_id TEXT NOT NULL,
    severity_tier TEXT NOT NULL,
    risk_score INTEGER NOT NULL,
    card TEXT NOT NULL,
    sources TEXT NOT NULL,
    guardrails TEXT NOT NULL,
    usage TEXT NOT NULL,
    trace TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS model_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    model TEXT NOT NULL,
    ok INTEGER NOT NULL,
    latency_ms REAL,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    error TEXT,
    cost_usd REAL
);
"""


def to_text(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def from_text(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _flag(value: Any) -> bool | None:
    return None if value is None else bool(value)


class CareStore:
    def __init__(self, path: str | Path = ":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)
            columns = {row[1] for row in self._db.execute("PRAGMA table_info(triage_reports)")}
            if "trace" not in columns:
                self._db.execute("ALTER TABLE triage_reports ADD COLUMN trace TEXT NOT NULL DEFAULT '{}'")
            call_columns = {row[1] for row in self._db.execute("PRAGMA table_info(model_calls)")}
            if "cost_usd" not in call_columns:
                self._db.execute("ALTER TABLE model_calls ADD COLUMN cost_usd REAL")
            self._db.commit()

    def add_event(self, row: dict) -> bool:
        """Insert one validated event; a duplicate (same infant/device/time/type) is ignored."""
        with self._lock:
            cursor = self._db.execute(
                "INSERT OR IGNORE INTO telemetry_events (infant, device, ts, event_type, imu_g_peak, stillness_ms, audio_p2p_adc, ble_link_alive, system_armed, cry_prob, cry_duration_sec, received_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (row["infant"], row["device"], to_text(row["ts"]), row["event_type"], row.get("imu_g_peak"), row.get("stillness_ms"), row.get("audio_p2p_adc"),
                 row.get("ble_link_alive"), row.get("system_armed"), row.get("cry_prob"), row.get("cry_duration_sec"), to_text(datetime.now(timezone.utc))),
            )
            inserted = cursor.rowcount == 1
            if inserted and cursor.lastrowid % 1000 == 0:
                self._db.execute("DELETE FROM telemetry_events WHERE id <= ?", (cursor.lastrowid - MAX_TELEMETRY_ROWS,))
            self._db.commit()
        return inserted

    def set_latest_cry_duration(self, infant: str, seconds: float) -> None:
        """Fill in how long the newest cry lasted once the room unit clears it."""
        with self._lock:
            row = self._db.execute(
                "SELECT id FROM telemetry_events WHERE infant = ? AND event_type = 'CRY' ORDER BY ts DESC LIMIT 1",
                (infant,),
            ).fetchone()
            if row is None:
                return
            self._db.execute("UPDATE telemetry_events SET cry_duration_sec = ? WHERE id = ?", (round(float(seconds), 1), row["id"]))
            self._db.commit()

    def events(self, infant: str, start: datetime, end: datetime) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM telemetry_events WHERE infant = ? AND ts >= ? AND ts < ? ORDER BY ts",
                (infant, to_text(start), to_text(end)),
            ).fetchall()
        return [
            {**dict(row), "ts": from_text(row["ts"]), "ble_link_alive": _flag(row["ble_link_alive"]), "system_armed": _flag(row["system_armed"])}
            for row in rows
        ]

    def latest_time(self, infant: str) -> datetime | None:
        with self._lock:
            row = self._db.execute("SELECT MAX(ts) AS ts FROM telemetry_events WHERE infant = ?", (infant,)).fetchone()
        return from_text(row["ts"]) if row and row["ts"] else None

    def count(self, infant: str | None = None) -> int:
        with self._lock:
            if infant:
                return self._db.execute("SELECT COUNT(*) FROM telemetry_events WHERE infant = ?", (infant,)).fetchone()[0]
            return self._db.execute("SELECT COUNT(*) FROM telemetry_events").fetchone()[0]

    def add_report(self, infant: str, window_hours: int, result: dict) -> str:
        report_id = "rep-" + uuid4().hex[:16]
        with self._lock:
            self._db.execute(
                "INSERT INTO triage_reports (id, infant, created_at, window_hours, model_id, severity_tier, risk_score, card, sources, guardrails, usage, trace) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (report_id, infant, to_text(datetime.now(timezone.utc)), window_hours, result["model_id"], result["card"]["severity_tier"], result["risk"]["risk_score"],
                 json.dumps(result["card"]), json.dumps(result["sources"]), json.dumps(result["guardrails"]), json.dumps(result["usage"]), json.dumps(result.get("trace") or {})),
            )
            self._db.execute("DELETE FROM triage_reports WHERE id NOT IN (SELECT id FROM triage_reports ORDER BY created_at DESC LIMIT ?)", (MAX_REPORT_ROWS,))
            self._db.commit()
        return report_id

    def reports(self, infant: str, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM triage_reports WHERE infant = ? ORDER BY created_at DESC LIMIT ?", (infant, limit)).fetchall()
        return [{**dict(row), **{key: json.loads(row[key]) for key in ("card", "sources", "guardrails", "usage", "trace")}} for row in rows]

    def latest_report(self) -> dict | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM triage_reports ORDER BY created_at DESC LIMIT 1").fetchone()
        if row is None:
            return None
        return {**dict(row), **{key: json.loads(row[key]) for key in ("card", "sources", "guardrails", "usage", "trace")}}

    def log_call(self, call: dict) -> None:
        with self._lock:
            cursor = self._db.execute(
                "INSERT INTO model_calls (ts, model, ok, latency_ms, prompt_tokens, completion_tokens, error, cost_usd) VALUES (?,?,?,?,?,?,?,?)",
                (to_text(datetime.now(timezone.utc)), call["model"], int(call["ok"]), call.get("latency_ms"), call.get("prompt_tokens"), call.get("completion_tokens"), (call.get("error") or "")[:240] or None, call.get("cost_usd")),
            )
            if cursor.lastrowid % 500 == 0:
                self._db.execute("DELETE FROM model_calls WHERE id <= ?", (cursor.lastrowid - MAX_CALL_ROWS,))
            self._db.commit()

    def spend_usd(self, hours: float = 24) -> float:
        """Sum of recorded model cost over the last ``hours`` hours. Unknown prices stay out of the sum."""
        cutoff = to_text(datetime.now(timezone.utc) - timedelta(hours=hours))
        with self._lock:
            row = self._db.execute("SELECT COALESCE(SUM(cost_usd), 0) FROM model_calls WHERE ts >= ? AND ok = 1", (cutoff,)).fetchone()
        return float(row[0] or 0)

    def close(self) -> None:
        with self._lock:
            self._db.close()
