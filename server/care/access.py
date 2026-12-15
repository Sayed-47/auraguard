"""Request limits for the public gateway.

Telemetry writes require ``AURAGUARD_API_TOKEN`` only when that variable is
set, so a local lab with no token still records. Model modes (``auto`` and
``llm``) never run on an unauthenticated request: the caller is given the
deterministic card instead. A missing or wrong token cannot spend a model
budget.

Rate limiting is a per-address sliding window. It does not depend on an
extra package.
"""

from __future__ import annotations

import hmac
import os
import time
from collections import defaultdict

from fastapi import HTTPException, Request


MAX_RATE_KEYS = 4096


class SlidingWindow:
    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = defaultdict(list)

    def reset(self) -> None:
        self._hits.clear()

    def allow(self, key: str, limit: int, window_seconds: float) -> bool:
        now = time.monotonic()
        recent = [stamp for stamp in self._hits[key] if now - stamp < window_seconds]
        if len(recent) >= limit:
            self._hits[key] = recent
            return False
        recent.append(now)
        self._hits[key] = recent
        if len(self._hits) > MAX_RATE_KEYS:
            oldest = min(self._hits, key=lambda name: self._hits[name][-1] if self._hits[name] else 0.0)
            if oldest != key:
                self._hits.pop(oldest, None)
        return True


limiter = SlidingWindow()


# Defaults. AURAGUARD_RATE_PER_MINUTE overrides every route, which is what the tests use.
ROUTE_LIMITS = {"telemetry": 30, "control": 30, "triage": 10, "demo": 10, "ask": 10, "report": 10}


def configured_token() -> str:
    return os.getenv("AURAGUARD_API_TOKEN", "").strip()


def device_token() -> str:
    return os.getenv("AURAGUARD_DEVICE_TOKEN", "").strip()


def presented_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.headers.get("x-api-token", "").strip()


def token_matches(request: Request, secrets: list[str] | None = None) -> bool:
    expected = [item for item in (secrets if secrets is not None else [configured_token(), device_token()]) if item]
    presented = presented_token(request)
    if not presented or not expected:
        return False
    return any(hmac.compare_digest(presented, secret) for secret in expected)


def client_key(request: Request) -> str:
    """Address the limit applies to.

    Heroku appends the connecting client as the last ``X-Forwarded-For`` hop.
    The key does not include the bearer token: rotating ``Authorization``
    values must not open a new bucket or grow the window table.
    """
    forwarded = request.headers.get("x-forwarded-for", "")
    parts = [part.strip() for part in forwarded.split(",") if part.strip()]
    if parts:
        return parts[-1][:64]
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(request: Request, route: str = "telemetry") -> None:
    override = os.getenv("AURAGUARD_RATE_PER_MINUTE", "").strip()
    if override:
        limit = int(override)
    else:
        specific = os.getenv(f"AURAGUARD_RATE_{route.upper()}_PER_MINUTE", "").strip()
        limit = int(specific) if specific else ROUTE_LIMITS.get(route, 30)
    if limit < 1:
        limit = 1
    if not limiter.allow(f"{route}:{client_key(request)}", limit, 60.0):
        raise HTTPException(status_code=429, detail="Too many requests. Try again in a minute.", headers={"Retry-After": "60"})


def require_ingest(request: Request) -> None:
    """401 when an API token or a device token is configured and the request has neither."""
    enforce_rate_limit(request, "telemetry")
    secrets = [item for item in (configured_token(), device_token()) if item]
    if secrets and not token_matches(request, secrets):
        raise HTTPException(status_code=401, detail="A bearer token is required to post telemetry.")


def require_report(request: Request) -> None:
    """401 when an API token is configured. A device token cannot read a care report."""
    enforce_rate_limit(request, "report")
    api = configured_token()
    if api and not token_matches(request, [api]):
        raise HTTPException(status_code=401, detail="A bearer token is required to read a care report.")


def require_control(request: Request) -> None:
    """401 when AURAGUARD_API_TOKEN is set. A device token cannot run hardware commands."""
    enforce_rate_limit(request, "control")
    api = configured_token()
    if api and not token_matches(request, [api]):
        raise HTTPException(status_code=401, detail="A bearer token is required to control the base station.")


def gate_mode(request: Request, mode: str, route: str = "triage") -> tuple[str, str | None]:
    """Return the mode that may run, and a note when a model call was refused.

    Deterministic mode is always allowed. ``auto`` and ``llm`` run only for a
    request that presents ``AURAGUARD_API_TOKEN``. With no API token configured,
    or with a wrong token, the deterministic card is served instead of an error.
    """
    enforce_rate_limit(request, route)
    if mode == "deterministic":
        return mode, None
    api = configured_token()
    if api and token_matches(request, [api]):
        return mode, None
    if api:
        return "deterministic", "model mode requires a bearer token; the deterministic card was served"
    return "deterministic", "no API token is configured, so the public route serves the deterministic card"
