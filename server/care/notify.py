"""Tier-change notices. Off unless NOTIFICATIONS_ENABLED is true.

The message is the headline, the first caregiver step, and the fixed
disclaimer. It must not contain a name, a device id, or a profile id.
The same tier and headline are not sent again within 15 minutes.
"""

from __future__ import annotations

import os
import time
from typing import Any


class Notifier:
    def __init__(self, enabled: bool | None = None, cooldown_seconds: float = 15 * 60):
        if enabled is None:
            enabled = os.getenv("NOTIFICATIONS_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
        self.enabled = enabled
        self.cooldown_seconds = cooldown_seconds
        self.sent: list[dict[str, Any]] = []
        self._last: dict[tuple[str, str], float] = {}

    def maybe_send(self, card: dict, now: float | None = None) -> dict[str, Any]:
        now = time.monotonic() if now is None else now
        if not self.enabled:
            return {"sent": False, "reason": "disabled"}
        tier = str(card.get("severity_tier", ""))
        headline = str(card.get("headline", ""))[:120]
        steps = card.get("caregiver_next_steps") or []
        first = str(steps[0])[:280] if steps else ""
        disclaimer = str(card.get("disclaimer", ""))[:300]
        key = (tier, headline)
        previous = self._last.get(key)
        if previous is not None and now - previous < self.cooldown_seconds:
            return {"sent": False, "reason": "cooldown"}
        message = {"severity_tier": tier, "headline": headline, "first_step": first, "disclaimer": disclaimer}
        self._last[key] = now
        self.sent.append(message)
        return {"sent": True, "reason": "console", "message": message}
