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
        return True


limiter = SlidingWindow()


def configured_token() -> str:
    return os.getenv("AURAGUARD_API_TOKEN", "").strip()


def presented_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.headers.get("x-api-token", "").strip()


def token_matches(request: Request) -> bool:
    expected = configured_token()
    presented = presented_token(request)
    if not expected or not presented:
        return False
    return hmac.compare_digest(presented, expected)


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(request: Request) -> None:
    limit = int(os.getenv("AURAGUARD_RATE_PER_MINUTE", "120"))
    if limit < 1:
        limit = 1
    if not limiter.allow(client_key(request), limit, 60.0):
        raise HTTPException(status_code=429, detail="Too many requests. Try again in a minute.", headers={"Retry-After": "60"})


def require_ingest(request: Request) -> None:
    """401 only when a token is configured and the request does not carry it."""
    enforce_rate_limit(request)
    if configured_token() and not token_matches(request):
        raise HTTPException(status_code=401, detail="A bearer token is required to post telemetry.")


def gate_mode(request: Request, mode: str) -> tuple[str, str | None]:
    """Return the mode that may run, and a note when a model call was refused.

    Deterministic mode is always allowed. ``auto`` and ``llm`` run only for a
    request that presents the configured token. With no token configured, or
    with a wrong token, the deterministic card is served instead of an error,
    so the public demo cannot call a model.
    """
    enforce_rate_limit(request)
    if mode == "deterministic":
        return mode, None
    if token_matches(request):
        return mode, None
    if configured_token():
        return "deterministic", "model mode requires a bearer token; the deterministic card was served"
    return "deterministic", "no API token is configured, so the public route serves the deterministic card"
