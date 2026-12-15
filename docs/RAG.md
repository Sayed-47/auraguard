# AuraGuard grounded assistant (RAG)

The assistant answers natural-language questions from **two grounded corpora**:

1. The project documentation (LAB_SETUP, PROTOCOL, AI, VISION, EVALUATION,
   README) — split with the variable-size section chunker and ranked with the
   project's BM25 implementation (`server/ai/docs_retrieval.py`).
2. The **live receiver event history** — falls, cry alerts, wander warnings,
   connections — indexed as documents on every query, so questions like "did
   the baby cry?" or "when was the last fall?" answer from real events.

Docs and events are scored in separate BM25 indexes, normalized per list, and
interleaved so a matching event always competes fairly with long doc chunks.

## Two answer modes

- **Extractive (default, zero dependencies):** the answer names its sources
  and quotes them. No generative model, no hallucination surface, no network
  calls — everything stays on the machine.
- **LLM-grounded (optional):** the gateway passes the care `ModelRouter`, so
  `AURAGUARD_LLM_API_KEY` and `AURAGUARD_LLM_MODELS` cover questions and
  action cards, including the hourly and daily budgets and the `model_calls`
  log. The model must return JSON `{"answer": "..."}` from the retrieved
  context, citing as [n], with no medical advice. A failure, or an answer
  that names a medicine or a diagnosis, falls back to the extractive answer.
  `AURAGUARD_ASK_LLM_URL` and `AURAGUARD_ASK_MODEL` (Ollama `/api/generate`)
  are used only when that router is not configured.

Every response includes `citations` (source, heading, snippet, score) so the
answer is verifiable — judges and parents alike.

## Access points

| Surface | How |
| --- | --- |
| REST | `POST /api/ask` with `{"question": "...", "limit": 6}` |
| MCP | `ask_auraguard` tool on the AuraGuard MCP server (read-only tier) |

Examples:

```bash
curl -X POST http://127.0.0.1:8000/api/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "how does the cry classifier reject fan noise?"}'
curl -X POST http://127.0.0.1:8000/api/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "was there a fall alert today?"}'
```

## Tests

`python -m unittest server.test_rag` — retrieval relevance for doc and event
questions, extractive answer structure and citations, LLM-failure fallback,
gibberish rejection.
