"""Model registry and router for OpenAI-compatible chat endpoints.

Configuration is environment-only; no key is ever stored in the repository:

    AURAGUARD_LLM_API_KEY   (falls back to OPENAI_API_KEY)
    AURAGUARD_LLM_BASE_URL  default https://api.openai.com/v1 (Groq, OpenRouter,
                            Ollama's /v1 and similar endpoints also work)
    AURAGUARD_LLM_MODELS    e.g. "fast=gpt-4o-mini,reasoning=gpt-4.1"
    AURAGUARD_LLM_PRICES    optional "model=in_usd_per_1M/out_usd_per_1M,..."
    AURAGUARD_LLM_BUDGET_PER_HOUR  max model calls per hour (default 60)
    AURAGUARD_LLM_BUDGET_PER_DAY   max model calls per UTC day (default 200).
                                   DAILY_LLM_CALL_LIMIT is an alias; 0 disables
                                   model calls and the caller serves the
                                   deterministic card.

``chat_json`` tries the model registered for the requested role, then every
other registered model. If all fail it raises :class:`RouterError` and the
caller falls back to the deterministic generator. Every attempt is recorded
with latency and token usage so the eval harness and ``/api/v1/models`` can
report per-model reliability and cost.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
import threading
import time
from typing import Any, Callable
import urllib.error
import urllib.request

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DETERMINISTIC_MODEL = "deterministic-template-v1"


class RouterError(RuntimeError):
    pass


@dataclass
class ModelStats:
    calls: int = 0
    failures: int = 0
    latency_ms: list[float] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    last_error: str | None = None

    def summary(self) -> dict[str, Any]:
        ordered = sorted(self.latency_ms)
        return {
            "calls": self.calls, "failures": self.failures,
            "latency_ms_p50": round(ordered[len(ordered) // 2], 1) if ordered else None,
            "latency_ms_p95": round(ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))], 1) if ordered else None,
            "prompt_tokens": self.prompt_tokens, "completion_tokens": self.completion_tokens,
            "last_error": self.last_error,
        }


def http_transport(url: str, headers: dict[str, str], payload: dict, timeout: float) -> dict:
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RouterError(f"HTTP {exc.code}: {detail}") from exc


def parse_models(text: str) -> dict[str, str]:
    models: dict[str, str] = {}
    for index, part in enumerate(item.strip() for item in text.split(",") if item.strip()):
        role, _, name = part.partition("=")
        if not name:
            role, name = ("fast" if index == 0 else f"model{index + 1}"), role
        models[role.strip()] = name.strip()
    return models


def parse_prices(text: str) -> dict[str, tuple[float, float]]:
    prices = {}
    for part in (item.strip() for item in text.split(",") if item.strip()):
        name, _, pair = part.partition("=")
        try:
            cost_in, cost_out = (float(value) for value in pair.split("/"))
        except ValueError:
            continue
        prices[name.strip()] = (cost_in, cost_out)
    return prices


class ModelRouter:
    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        models: dict[str, str] | None = None,
        prices: dict[str, tuple[float, float]] | None = None,
        timeout: float = 30.0,
        budget_per_hour: int | None = None,
        budget_per_day: int | None = None,
        daily_usd_budget: float | None = None,
        transport: Callable[[str, dict, dict, float], dict] = http_transport,
        on_call: Callable[[dict], None] | None = None,
        spend_usd: Callable[[], float] | None = None,
    ):
        self.api_key = api_key if api_key is not None else os.getenv("AURAGUARD_LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
        self.base_url = (base_url or os.getenv("AURAGUARD_LLM_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.models = models if models is not None else parse_models(os.getenv("AURAGUARD_LLM_MODELS", ""))
        self.prices = prices if prices is not None else parse_prices(os.getenv("AURAGUARD_LLM_PRICES", ""))
        self.timeout = timeout
        self.budget_per_hour = budget_per_hour if budget_per_hour is not None else int(os.getenv("AURAGUARD_LLM_BUDGET_PER_HOUR", "60"))
        if budget_per_day is None:
            raw = os.getenv("DAILY_LLM_CALL_LIMIT")
            if raw is None or not raw.strip():
                raw = os.getenv("AURAGUARD_LLM_BUDGET_PER_DAY", "200")
            budget_per_day = int(raw)
        self.budget_per_day = budget_per_day
        if daily_usd_budget is None:
            raw_usd = os.getenv("AURAGUARD_LLM_DAILY_USD_BUDGET", "").strip()
            daily_usd_budget = float(raw_usd) if raw_usd else None
        self.daily_usd_budget = daily_usd_budget
        self.transport = transport
        self.on_call = on_call
        self.spend_usd = spend_usd
        self.stats: dict[str, ModelStats] = {name: ModelStats() for name in self.models.values()}
        self._recent: deque[float] = deque()
        self._calls_today = 0
        self._budget_day = datetime.now(timezone.utc).date()
        self._token_param = "max_completion_tokens"
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return bool(self.api_key and self.models)

    def order(self, role: str) -> list[str]:
        preferred = self.models.get(role)
        names = list(dict.fromkeys(self.models.values()))
        return ([preferred] + [name for name in names if name != preferred]) if preferred else names

    def _within_budget(self) -> bool:
        now = time.monotonic()
        while self._recent and now - self._recent[0] > 3600:
            self._recent.popleft()
        return len(self._recent) < self.budget_per_hour

    def _within_day(self) -> bool:
        today = datetime.now(timezone.utc).date()
        if today != self._budget_day:
            self._budget_day = today
            self._calls_today = 0
        return self._calls_today < self.budget_per_day

    def _usd_exhausted(self) -> bool:
        if self.daily_usd_budget is None:
            return False
        spent = self.spend_usd() if self.spend_usd is not None else 0.0
        return spent >= self.daily_usd_budget

    def cost_usd(self, model: str, prompt_tokens: int, completion_tokens: int) -> float | None:
        price = self.prices.get(model)
        return None if price is None else round((prompt_tokens * price[0] + completion_tokens * price[1]) / 1_000_000, 6)

    def _call(self, model: str, system: str, user: str, max_tokens: int, timeout: float | None = None) -> dict:
        timeout = self.timeout if timeout is None else timeout
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
            self._token_param: max_tokens,
        }
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"}
        try:
            return self.transport(f"{self.base_url}/chat/completions", headers, payload, timeout)
        except RouterError as exc:
            # Older OpenAI-compatible servers only know max_tokens (and vice versa).
            if self._token_param in str(exc):
                self._token_param = "max_tokens" if self._token_param == "max_completion_tokens" else "max_completion_tokens"
                payload = {key: value for key, value in payload.items() if key not in {"max_tokens", "max_completion_tokens"}} | {self._token_param: max_tokens}
                return self.transport(f"{self.base_url}/chat/completions", headers, payload, timeout)
            raise

    def chat_json(self, system: str, user: str, role: str = "fast", max_tokens: int = 1200, only: str | None = None, timeout: float | None = None) -> dict:
        """Return {'text', 'model', 'latency_ms', 'prompt_tokens', 'completion_tokens', 'attempts'}."""
        if not self.available:
            raise RouterError("no model endpoint is configured")
        with self._lock:
            return self._chat_json_locked(system, user, role, max_tokens, only, timeout)

    def _chat_json_locked(self, system: str, user: str, role: str, max_tokens: int, only: str | None, timeout: float | None) -> dict:
        if self._usd_exhausted():
            raise RouterError("daily model-call budget exhausted")
        attempts = []
        for model in ([only] if only else self.order(role)):
            if not self._within_budget():
                raise RouterError("hourly model-call budget exhausted")
            if not self._within_day():
                raise RouterError("daily model-call budget exhausted")
            self._recent.append(time.monotonic())
            self._calls_today += 1
            stats = self.stats.setdefault(model, ModelStats())
            stats.calls += 1
            started = time.perf_counter()
            try:
                body = self._call(model, system, user, max_tokens, timeout)
                text = body["choices"][0]["message"]["content"]
                if not isinstance(text, str) or not text.strip():
                    raise RouterError("empty completion")
                usage = body.get("usage") or {}
                latency = (time.perf_counter() - started) * 1000
                prompt_tokens, completion_tokens = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
                stats.latency_ms.append(latency)
                stats.prompt_tokens += prompt_tokens
                stats.completion_tokens += completion_tokens
                cost = self.cost_usd(model, prompt_tokens, completion_tokens)
                record = {"model": model, "ok": True, "latency_ms": round(latency, 1), "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens, "cost_usd": cost}
                attempts.append(record)
                if self.on_call:
                    self.on_call(record)
                return {**record, "text": text, "attempts": attempts, "cost_usd": cost}
            except (RouterError, OSError, ValueError, KeyError, IndexError, TypeError) as exc:
                stats.failures += 1
                stats.last_error = f"{type(exc).__name__}: {exc}"[:240]
                record = {"model": model, "ok": False, "latency_ms": round((time.perf_counter() - started) * 1000, 1), "error": stats.last_error}
                attempts.append(record)
                if self.on_call:
                    self.on_call(record)
        raise RouterError("all models failed: " + "; ".join(f"{a['model']}: {a.get('error')}" for a in attempts))

    def embed(self, texts: list[str], model: str) -> list[list[float]]:
        if not self.api_key:
            raise RouterError("no model endpoint is configured")
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"}
        body = self.transport(f"{self.base_url}/embeddings", headers, {"model": model, "input": texts}, self.timeout)
        return [item["embedding"] for item in sorted(body["data"], key=lambda item: item["index"])]

    def describe(self) -> dict[str, Any]:
        return {
            "configured": self.available,
            "base_url": self.base_url if self.available else None,
            "models": [{"role": role, "id": name, "priced": name in self.prices, **self.stats.setdefault(name, ModelStats()).summary()} for role, name in self.models.items()],
            "fallback": DETERMINISTIC_MODEL,
            "budget_per_hour": self.budget_per_hour,
            "calls_last_hour": len(self._recent),
            "budget_per_day": self.budget_per_day,
            "calls_today": self._calls_today,
            "daily_usd_budget": self.daily_usd_budget,
        }
