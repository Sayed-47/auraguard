"""Token accounting and prompt-size optimisation for the ChronicCare LLM path.

No tokenizer dependency ships with the gateway, so prompt sizes are *estimated*
with a word-piece heuristic. Whenever a real provider answers, its reported
``usage`` replaces the estimate, and ``evals/run_eval.py`` reports how far the
estimate was from the provider's count.

Optimisations implemented here and compared in the eval report:

- aggregate telemetry into a compact summary instead of sending raw events;
- send fewer retrieved chunks (top-k);
- query-focused extractive compression of each chunk (keep the sentences and
  bullets that share terms with the query);
- a response cache keyed by the normalised request, so a repeated summary
  costs zero tokens.
"""

from __future__ import annotations

from collections import OrderedDict
import hashlib
import json
import math
import re
import time
from typing import Any

_PIECE = re.compile(r"[A-Za-z]+|\d+|[^\sA-Za-z\d]")
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
_WORD = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset(
    "a an and are as at be been but by can do does for from had has have if in into is it its of on or so "
    "such than that the their them then there these they this to was were will with without not no nor "
    "you your we our he she his her i me my who whom which what when where why how all any each more most "
    "other some own same too very just also over under after before during up down out off about against "
    "between through again further once here both few only should now may might must would could".split()
)


def estimate_tokens(text: str) -> int:
    """Heuristic token estimate: one token per short word, long words in ~5-character pieces."""
    total = 0
    for piece in _PIECE.findall(text):
        if piece[0].isalpha():
            total += 1 if len(piece) <= 8 else math.ceil(len(piece) / 5)
        else:
            total += max(1, math.ceil(len(piece) / 3))
    return total


def stem(word: str) -> str:
    for suffix in ("ing", "ies", "ed", "es", "s"):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            return word[: -len(suffix)] + ("y" if suffix == "ies" else "")
    return word


def content_terms(text: str) -> list[str]:
    return [stem(word) for word in _WORD.findall(text.lower()) if word not in STOPWORDS and len(word) > 1]


def compress_text(text: str, query: str, max_units: int = 5) -> str:
    """Keep the sentences/bullets most related to the query, in original order."""
    units = [unit.strip() for unit in _SENTENCE.split(text) if unit.strip() and not unit.lstrip().startswith("#")]
    if len(units) <= max_units:
        return "\n".join(units)
    wanted = set(content_terms(query))
    scored = []
    for position, unit in enumerate(units):
        terms = set(content_terms(unit))
        overlap = len(terms & wanted)
        # bullets are the actionable content of the knowledge base: prefer them on ties
        scored.append((overlap, 1 if unit.startswith("- ") else 0, -position, position))
    keep = sorted(index for *_, index in sorted(scored, reverse=True)[:max_units])
    return "\n".join(units[index] for index in keep)


def compact_json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, sort_keys=True)


class ResponseCache:
    """Small TTL + LRU cache; a hit means no model call and no tokens."""

    def __init__(self, max_entries: int = 256, ttl_seconds: float = 900.0):
        self.max_entries = max_entries
        self.ttl_seconds = ttl_seconds
        self._items: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key(*parts: Any) -> str:
        return hashlib.sha256(compact_json(parts).encode("utf-8")).hexdigest()

    def get(self, key: str) -> Any | None:
        item = self._items.get(key)
        if item is None or time.monotonic() - item[0] > self.ttl_seconds:
            self._items.pop(key, None)
            self.misses += 1
            return None
        self._items.move_to_end(key)
        self.hits += 1
        return item[1]

    def put(self, key: str, value: Any) -> None:
        self._items[key] = (time.monotonic(), value)
        self._items.move_to_end(key)
        while len(self._items) > self.max_entries:
            self._items.popitem(last=False)

    def stats(self) -> dict[str, int]:
        return {"entries": len(self._items), "hits": self.hits, "misses": self.misses}
