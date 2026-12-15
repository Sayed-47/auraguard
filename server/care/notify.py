"""Tier-change notices. Off unless NOTIFICATIONS_ENABLED is true.

The message is the headline, the first caregiver step, and the fixed
disclaimer. It must not contain a name, a device id, or a profile id.
The same tier and headline are not sent again within 15 minutes.

Push, SMS, and WhatsApp are not connected. When NOTIFICATIONS_WEBHOOK_URL
is set, the same message is POSTed as JSON to that URL. Otherwise it is
only kept on this object.
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from typing import Any, Callable


def post_webhook(url: str, message: dict[str, Any]) -> None:
    request = urllib.request.Request(
        url,
        data=json.dumps(message).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        response.read()


class Notifier:
    def __init__(self, enabled: bool | None = None, cooldown_seconds: float = 15 * 60, webhook_url: str | None = None, transport: Callable[[str, dict], None] | None = None):
        if enabled is None:
            enabled = os.getenv("NOTIFICATIONS_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
        self.enabled = enabled
        self.cooldown_seconds = cooldown_seconds
        self.webhook_url = os.getenv("NOTIFICATIONS_WEBHOOK_URL", "").strip() if webhook_url is None else webhook_url.strip()
        self.transport = transport or post_webhook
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
        reason = "console"
        if self.webhook_url:
            try:
                self.transport(self.webhook_url, message)
            except Exception:
                return {"sent": False, "reason": "webhook_failed"}
            reason = "webhook"
        self._last[key] = now
        self.sent.append(message)
        return {"sent": True, "reason": reason, "message": message}
