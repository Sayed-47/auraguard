"""Grounded question answering over AuraGuard's docs and live event history.

The retrieval side is the project's own BM25 index (variable-size Markdown
chunks). On top of that, :class:`GroundedAssistant` answers natural-language
questions two ways:

- With the care layer's model router when one is passed in and configured
  (``AURAGUARD_LLM_API_KEY`` and ``AURAGUARD_LLM_MODELS``). The call is the
  same ``ModelRouter.chat_json`` the action cards use, so it shares that
  router's budget and call log. The model must answer as JSON
  ``{"answer": "..."}`` from the retrieved context only.
- With a separate generate endpoint only when no router is available:
  ``AURAGUARD_ASK_LLM_URL`` + ``AURAGUARD_ASK_MODEL`` (Ollama's
  ``/api/generate``).
- Without either (default): an honest extractive composition — the answer
  names its sources and quotes them. A model failure, or an answer that names
  a medicine or a diagnosis, uses this same quote.

Every answer carries citations (source + heading + snippet) so judges and
users can verify it. Recent receiver events are indexed as documents on each
query, so questions like "did the baby cry?" answer from live history too.
"""

from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any

try:
    from .docs_retrieval import Bm25Index, chunk_markdown, load_corpus
except ImportError:  # direct run with server/ on sys.path
    from ai.docs_retrieval import Bm25Index, chunk_markdown, load_corpus

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MAX_EVENT_DOCS = 200
MAX_LLM_CONTEXT_CHARS = 6000


def _care_guardrails():
    try:
        from server.care.guardrails import output_violations, screen_note
    except ImportError:
        from care.guardrails import output_violations, screen_note
    return screen_note, output_violations


def _event_to_doc(event: dict[str, Any]) -> str:
    ack = " acknowledged" if event.get("acknowledged") else ""
    return f"{event.get('timestamp', '')} [{event.get('severity', '')}] {event.get('title', '')} — {event.get('detail', '')}{ack}"


class GroundedAssistant:
    def __init__(self, docs_root: Path | None = None, llm_url: str | None = None, llm_model: str | None = None, router: Any | None = None):
        self._docs_root = docs_root or PROJECT_ROOT
        self._index: Bm25Index | None = None
        self.llm_url = llm_url if llm_url is not None else os.getenv("AURAGUARD_ASK_LLM_URL", "")
        self.llm_model = llm_model if llm_model is not None else os.getenv("AURAGUARD_ASK_MODEL", "")
        self.router = router  # care.router.ModelRouter when the gateway has one; shares its call log

    def _docs_index(self) -> Bm25Index:
        if self._index is None:
            self._index = Bm25Index(load_corpus(self._docs_root))
        return self._index

    def retrieve(self, question: str, limit: int = 6, events: list[dict] | None = None) -> list[dict]:
        """Merged BM25 retrieval: docs chunks and recent events are scored in
        separate indexes, score-normalized against each list's top hit, then
        interleaved — a matching event can always surface next to doc chunks."""
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string")
        question = question.strip()

        def normalized(results: list[dict]) -> list[dict]:
            if not results:
                return []
            top = results[0]["score"] or 1.0
            return [{**r, "score": r["score"] / top} for r in results]

        merged: list[dict] = normalized(self._docs_index().search(question, limit))
        if events:
            event_chunks = [
                {
                    "source": "events",
                    "heading": f"{event.get('type', 'event')} · {event.get('severity', '')}",
                    "text": _event_to_doc(event),
                }
                for event in events[:MAX_EVENT_DOCS]
            ]
            merged += normalized(Bm25Index(event_chunks).search(question, limit))

        merged.sort(key=lambda c: c["score"], reverse=True)
        return merged[: max(1, limit)]

    def _llm_available(self) -> bool:
        return bool(self.llm_url and self.llm_model)

    def _context_block(self, contexts: list[dict]) -> str:
        return "\n\n".join(
            f"[{i + 1}] {c['source']} — {c['heading']}\n{c['snippet']}" for i, c in enumerate(contexts)
        )[:MAX_LLM_CONTEXT_CHARS]

    def _accept(self, text: str, model: str, contexts: list[dict]) -> dict[str, Any] | None:
        _, output_violations = _care_guardrails()
        if text and not output_violations({"headline": "", "pattern_analysis": text, "caregiver_next_steps": [], "pediatrician_red_flags": []}):
            return {"answer": text, "citations": contexts, "model": model}
        return None

    def _from_router(self, question: str, contexts: list[dict]) -> dict[str, Any] | None:
        router = self.router
        if router is None or not getattr(router, "available", False):
            return None
        system = (
            "You are the AuraGuard assistant. Answer ONLY from the numbered context. "
            "If the context does not cover the question, say so plainly. Cite sources as [n]. "
            "Never give medical advice, a diagnosis, a medicine, or a dose. "
            'Respond with JSON {"answer":"..."}.'
        )
        user = f"Context:\n{self._context_block(contexts)}\n\nQuestion: {question.strip()}"
        try:
            result = router.chat_json(system, user, role="fast", max_tokens=500, timeout=8)
            payload = json.loads(result["text"])
            text = payload.get("answer") if isinstance(payload, dict) else None
            if not isinstance(text, str) or not text.strip():
                return None
            return self._accept(text.strip(), str(result.get("model") or "model"), contexts)
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
            return None
        except Exception:
            # RouterError and transport failures stay on the extractive answer.
            return None

    def _call_llm(self, prompt: str, timeout: float = 30.0) -> str:
        payload = json.dumps({"model": self.llm_model, "prompt": prompt, "stream": False}).encode()
        request = urllib.request.Request(self.llm_url, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode())
        if isinstance(body, dict) and isinstance(body.get("response"), str):
            return body["response"].strip()
        raise ValueError("unexpected LLM response shape")

    def answer(self, question: str, events: list[dict] | None = None, limit: int = 6) -> dict[str, Any]:
        screen_note, _output_violations = _care_guardrails()
        screened = screen_note(question)
        if screened["dropped"]:
            return {
                "answer": "That question was not answered. It asked the assistant to ignore its instructions.",
                "citations": [],
                "model": "guardrail",
            }
        question = screened["note"] or question.strip()
        contexts = self.retrieve(question, limit, events)
        if not contexts:
            return {
                "answer": "I could not find anything about that in the AuraGuard docs or recent events.",
                "citations": [],
                "model": "none",
            }

        routed = self._from_router(question, contexts)
        if routed is not None:
            return routed
        router_tried = self.router is not None and getattr(self.router, "available", False)
        if self._llm_available() and not router_tried:
            prompt = (
                "You are the AuraGuard assistant. Answer ONLY from the numbered context below; "
                "if the context does not cover the question, say so plainly. Cite sources as [n]. "
                "Never give medical advice.\n\n"
                f"Context:\n{self._context_block(contexts)}\n\nQuestion: {question.strip()}\nAnswer:"
            )
            try:
                text = self._call_llm(prompt)
            except Exception:
                text = ""
            accepted = self._accept(text, self.llm_model, contexts)
            if accepted is not None:
                return accepted
            # A model error, or an answer that names a medicine or a diagnosis, uses the extractive fallback.

        top = contexts[0]
        others = ", ".join(f"{c['source']} ({c['heading']})" for c in contexts[1:3])
        answer = (
            f"Based on {top['source']} — {top['heading']}: {top['snippet']}"
            + (f"\n\nAlso relevant: {others}." if others else "")
            + "\n\nThis answer is composed from cited project documents and event records; no generative model was used."
        )
        return {"answer": answer, "citations": contexts, "model": "extractive"}
