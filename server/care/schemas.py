"""Validated contracts for telemetry ingestion and caregiver action cards."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

EventType = Literal["OK", "FALL", "CRY", "ACK", "LINK_LOST"]
Tier = Literal["ROUTINE", "WARNING", "CRITICAL"]
PSEUDONYM = r"^[a-z0-9][a-z0-9_-]{2,39}$"


class Metrics(BaseModel):
    model_config = ConfigDict(extra="forbid")
    imu_g_peak: float | None = Field(default=None, ge=0, le=16)
    stillness_ms: int | None = Field(default=None, ge=0, le=600_000)
    audio_p2p_adc: int | None = Field(default=None, ge=0, le=4095)
    ble_link_alive: bool | None = None
    system_armed: bool | None = None


class AudioFeatures(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mfcc_mean: list[float] | None = Field(default=None, max_length=40)
    spectral_centroid_hz: float | None = Field(default=None, ge=0, le=24_000)
    zero_crossing_rate: float | None = Field(default=None, ge=0, le=1)
    duration_sec: float | None = Field(default=None, ge=0, le=3600)


class TelemetryEvent(BaseModel):
    """One edge event. Identifiers must be pseudonymous: no names or contact data."""

    model_config = ConfigDict(extra="forbid")
    device_id: str = Field(pattern=PSEUDONYM)
    baby_profile_id: str = Field(pattern=PSEUDONYM)
    timestamp: datetime
    event_type: EventType
    metrics: Metrics = Field(default_factory=Metrics)
    audio_features: AudioFeatures | None = None
    cry_prob: float | None = Field(default=None, ge=0, le=1)
    cry_duration_sec: float | None = Field(default=None, ge=0, le=3600)

    @field_validator("timestamp")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

    def row(self) -> dict:
        duration = self.cry_duration_sec
        if duration is None and self.audio_features is not None:
            duration = self.audio_features.duration_sec
        return {
            "infant": self.baby_profile_id,
            "device": self.device_id,
            "ts": self.timestamp,
            "event_type": self.event_type,
            "imu_g_peak": self.metrics.imu_g_peak,
            "stillness_ms": self.metrics.stillness_ms,
            "audio_p2p_adc": self.metrics.audio_p2p_adc,
            "ble_link_alive": self.metrics.ble_link_alive,
            "system_armed": self.metrics.system_armed,
            "cry_prob": self.cry_prob,
            "cry_duration_sec": duration,
        }


class ActionCard(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    severity_tier: Tier
    headline: str = Field(min_length=3, max_length=140)
    pattern_analysis: str = Field(min_length=3, max_length=700)
    caregiver_next_steps: list[str] = Field(min_length=1, max_length=6)
    pediatrician_red_flags: list[str] = Field(min_length=1, max_length=6)
    disclaimer: str = Field(min_length=10, max_length=300)

    @field_validator("caregiver_next_steps", "pediatrician_red_flags")
    @classmethod
    def _items(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value]
        if any(not 3 <= len(item) <= 280 for item in cleaned):
            raise ValueError("each list item must be 3 to 280 characters")
        return cleaned


class TriageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    baby_profile_id: str = Field(default="anon_infant_demo", pattern=PSEUDONYM)
    window_hours: int = Field(default=24, ge=1, le=72)
    caregiver_note: str | None = Field(default=None, max_length=2000)
    mode: Literal["auto", "deterministic", "llm"] = "auto"
    language: Literal["en", "bn"] = "en"


class SimulateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: Literal["normal_night", "reflux_escalation", "fall_emergency", "link_loss"] = "reflux_escalation"
    seed: int = Field(default=7, ge=0, le=10_000)
    mode: Literal["auto", "deterministic", "llm"] = "deterministic"
    caregiver_note: str | None = Field(default=None, max_length=2000)
    language: Literal["en", "bn"] = "en"
