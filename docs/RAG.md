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
- **LLM-grounded (optional):** set `AURAGUARD_ASK_LLM_URL` (e.g.
  `http://localhost:11434/api/generate` for Ollama) and `AURAGUARD_ASK_MODEL`.
  The retrieved context is injected into a strict prompt (answer only from
  the context, cite as [n], never give medical advice). Any LLM failure falls
  back to the extractive answer.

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
