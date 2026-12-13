"""Grounded question answering over AuraGuard's docs and live event history.

The retrieval side is the project's own BM25 index (variable-size Markdown
chunks). On top of that, :class:`GroundedAssistant` answers natural-language
questions two ways:

- With an LLM when one is configured (``AURAGUARD_ASK_LLM_URL`` +
  ``AURAGUARD_ASK_MODEL``, OpenAI/Ollama-compatible ``/api/generate``) — the
  retrieved context is injected into a strict grounded prompt.
- Without one (default): an honest extractive composition — the answer names
  its sources and quotes them instead of inventing prose. No hallucination
  surface, no external calls, baby data never leaves the machine.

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
    def __init__(self, docs_root: Path | None = None, llm_url: str | None = None, llm_model: str | None = None):
        self._docs_root = docs_root or PROJECT_ROOT
        self._index: Bm25Index | None = None
        self.llm_url = llm_url if llm_url is not None else os.getenv("AURAGUARD_ASK_LLM_URL", "")
        self.llm_model = llm_model if llm_model is not None else os.getenv("AURAGUARD_ASK_MODEL", "")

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

    def _call_llm(self, prompt: str, timeout: float = 30.0) -> str:
        payload = json.dumps({"model": self.llm_model, "prompt": prompt, "stream": False}).encode()
        request = urllib.request.Request(self.llm_url, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode())
        if isinstance(body, dict) and isinstance(body.get("response"), str):
            return body["response"].strip()
        raise ValueError("unexpected LLM response shape")

    def answer(self, question: str, events: list[dict] | None = None, limit: int = 6) -> dict[str, Any]:
        screen_note, output_violations = _care_guardrails()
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

        if self._llm_available():
            context_text = "\n\n".join(
                f"[{i + 1}] {c['source']} — {c['heading']}\n{c['snippet']}" for i, c in enumerate(contexts)
            )[:MAX_LLM_CONTEXT_CHARS]
            prompt = (
                "You are the AuraGuard assistant. Answer ONLY from the numbered context below; "
                "if the context does not cover the question, say so plainly. Cite sources as [n]. "
                "Never give medical advice.\n\n"
                f"Context:\n{context_text}\n\nQuestion: {question.strip()}\nAnswer:"
            )
            try:
                text = self._call_llm(prompt)
            except Exception:
                text = ""
            if text and not output_violations({"headline": "", "pattern_analysis": text, "caregiver_next_steps": [], "pediatrician_red_flags": []}):
                return {"answer": text, "citations": contexts, "model": self.llm_model}
            # A model error, or an answer that names a medicine or a diagnosis, uses the extractive fallback.

        top = contexts[0]
        others = ", ".join(f"{c['source']} ({c['heading']})" for c in contexts[1:3])
        answer = (
            f"Based on {top['source']} — {top['heading']}: {top['snippet']}"
            + (f"\n\nAlso relevant: {others}." if others else "")
            + "\n\nThis answer is composed from cited project documents and event records; no generative model was used."
        )
        return {"answer": answer, "citations": contexts, "model": "extractive"}
