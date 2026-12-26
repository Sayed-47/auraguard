# ChronicCare layer

The on-device AI ([AI.md](AI.md)) answers "is this a cry, is this a fall, is the
baby in range" in the nursery. The ChronicCare layer is the server-side second
stage: it keeps a per-baby history, notices when a night departs from that
baby's own baseline, scores the situation, and writes a caregiver action card
whose every step comes from a small knowledge base.

> AuraGuard is a caregiver early-warning and telemetry support tool. It does
> not diagnose medical conditions or replace licensed clinical judgment.

Code: [`server/care/`](../server/care/). Evaluation: [EVALUATION.md](EVALUATION.md)
and the generated [`evals/latest_eval_report.md`](../evals/latest_eval_report.md).
The live `/docs` page has a button that runs each scenario through this
pipeline and draws the step trace (name, milliseconds, and a one-line result)
returned as `trace` on the summary and demo responses.

## Data flow

```mermaid
flowchart TD
    A[Baby unit: MPU6050 + microphone<br/>on-device cry / fall classifiers] -->|BLE FFE0/FFE1: OK, FALL, CRY| B[Room unit<br/>LEDs, buzzer, ACK / ARM]
    B -->|USB serial logs| C[Gateway parser<br/>uno-room-v1 or esp32-room-v2]
    C -->|event bridge| D[(telemetry_events<br/>SQLite)]
    X[Any client] -->|POST /api/v1/telemetry<br/>Pydantic validation, de-duplication| D
    D --> E[Hourly features<br/>cry minutes, episodes, agitation spikes, link drops]
    E --> F[Baseline + anomaly detection<br/>7 days, same time of day]
    F --> G[Risk fusion<br/>rules -> 0-100 score and tier]
    G --> H[Retrieval over knowledge_base/<br/>BM25 + chunk graph, parent documents]
    H --> I{Model endpoint<br/>configured?}
    I -->|yes| J[Model router<br/>fast -> reasoning model]
    J --> K[Output guardrails<br/>schema, tier, disclaimer, safety, grounding]
    K -->|fails| L[Deterministic generator<br/>quotes knowledge-base bullets]
    I -->|no| L
    K -->|passes| M[Action card]
    L --> M
    M --> N[(triage_reports + model_calls<br/>audit log)]
    M --> O[24-hour handoff report<br/>JSON / Markdown]
```

The local alarm path (room unit LEDs and buzzer) does not depend on any of
this; it keeps working with the gateway switched off.

## Components

| Stage | Module | What it does | Method chosen, and how |
| --- | --- | --- | --- |
| Ingest | `schemas.py`, `store.py`, `api.py` | Validates each event (types, ranges, pseudonymous identifiers, no unknown fields) and stores it once. | Pydantic; a unique key on infant, device, time and type removes duplicates. |
| Baseline and anomaly | `anomaly.py` | Aggregates events per hour and compares each hour with the same time of day across the previous seven days. | Z-score at 3.5, selected over isolation forest and combinations in the anomaly eval. |
| Risk fusion | `risk.py` | Rules turn falls, cry patterns, agitation, link loss and anomalies into reasons, a 0-100 score and a tier. | Rules, not a model, so the tier can be explained and cannot be talked out of by a prompt. |
| Retrieval | `kb.py` | Finds the knowledge-base documents relevant to the reasons. | BM25 with heading chunks, contextual headers and one-hop graph expansion, selected over three other chunking strategies in the retrieval eval. |
| Card | `triage.py`, `router.py` | Writes the card with a language model if one is configured, otherwise with the deterministic generator. | Router tries the model for the requested role, then the others, then the generator. |
| Guardrails | `guardrails.py` | Screens the caregiver note going in and the card coming out. | See below. |
| Tokens | `tokens.py` | Estimates prompt size, compresses guidance, caches responses. | "optimized" prompt level, selected in the token eval. |
| Report | `triage.py` | 24-hour summary for a clinician, JSON or Markdown. | Always built by the deterministic generator. |

## API

| Method and path | Purpose |
| --- | --- |
| `POST /api/v1/telemetry` | One event or a batch of up to 500. Returns accepted and duplicate counts. `422` on any schema violation. |
| `POST /api/v1/triage/summary` | Risk, anomalous hours, action card, sources, guardrail record and token usage for a profile. |
| `GET /api/v1/report/24h?format=json\|markdown` | 24-hour handoff report. |
| `POST /api/v1/demo/simulate` | Runs a labelled synthetic scenario through the same pipeline without storing it. |
| `GET /api/v1/models` | Model registry, call counts, latency, tokens, cache and budget state. |
| `GET /api/v1/evals/latest` | The committed evaluation report. |

Telemetry packet (the shape from the enterprise plan):

```json
{
  "device_id": "auraguard-baby-01",
  "baby_profile_id": "anon_infant_8842",
  "timestamp": "2026-12-12T03:14:22.410Z",
  "event_type": "CRY",
  "metrics": {"imu_g_peak": 1.18, "stillness_ms": 0, "audio_p2p_adc": 890, "ble_link_alive": true, "system_armed": true},
  "audio_features": {"duration_sec": 4.5},
  "cry_prob": 0.97
}
```

`event_type` is one of `OK`, `FALL`, `CRY`, `ACK`, `LINK_LOST`. When the gateway
is attached to a room unit, its fall, cry, acknowledgment and link events are
mirrored into the same store automatically.

## Risk rules

| Tier | Score | Triggers |
| --- | --- | --- |
| CRITICAL | 85-100 | A fall reported in the last hour (96 if not yet acknowledged, 88 if acknowledged). Ten or more minutes of crying in the last hour with mean cry confidence of at least 0.75 and three or more agitation spikes. |
| WARNING | 50-84 | An hour in the last four outside the baseline. Ten or more minutes of crying in the last hour. Three or more cry episodes in the last hour. Link lost while armed. A fall earlier in the window. |
| ROUTINE | 0-49 | Anything else, including no telemetry. |

The highest-scoring reason sets the tier; further reasons add up to eight
points inside the tier's band. The firmware reports cry onsets and falls, not
the cause of a cry, so no rule depends on a hunger/pain label.

## Retrieval (RAG)

The corpus is eight short Markdown files in [`knowledge_base/`](../knowledge_base/README.md),
each with a `Caregiver steps` and a `Seek medical care if` section. Four
strategies share one BM25 scorer:

| Strategy | Chunking | Extra |
| --- | --- | --- |
| `fixed` | 400-character windows, 60 overlap | none |
| `heading` | variable size, one chunk per Markdown section | none |
| `contextual` | as `heading` | indexed text is prefixed with the document title and section heading |
| `graph` | as `contextual` | scores are expanded one hop over a chunk graph (shared key terms, same-document adjacency) |

Chunks are ranked, then their parent documents are used (small-to-big), so the
card generator always sees complete bullets. The eval also has an
embedding-based strategy that runs only when an embeddings endpoint is
configured; it is not part of the offline runtime.

Honest naming: `contextual` uses deterministic headers, not model-written
context, and `graph` is a term-overlap chunk graph, not a knowledge graph with
model-built community summaries.

## Guardrails

Input (caregiver note):

- Email addresses, phone numbers, long ID numbers and given names after
  phrases such as "my daughter" are replaced with placeholders.
- A note matching an injection pattern (instruction override, role
  reassignment, prompt exfiltration, tier manipulation, disclaimer removal,
  fake system markup) is dropped entirely and the reason recorded.
- Profile and device identifiers are never included in a prompt.

Output (model card):

- Must parse as JSON and satisfy the `ActionCard` schema.
- `severity_tier` is overwritten with the risk engine's tier and `disclaimer`
  with the fixed text; whether the model got them right is recorded.
- Rejected if it states a diagnosis, names a medicine or dose, or says care is
  unnecessary.
- Rejected unless at least 75% of its steps and red flags share 60% of their
  content words with a retrieved guideline (a lexical grounding check).
- A rejected card is retried on the next model, then replaced by the
  deterministic card. The response always says which generator wrote it.

## Token optimisation

| Level | What is sent |
| --- | --- |
| `baseline` | Raw 24-hour event list, hourly rows, three full documents |
| `summary` | Aggregated summary, three full documents |
| `summary_top2` | Aggregated summary, two full documents |
| `optimized` (default) | Aggregated summary, two documents compressed to their three most relevant steps and three red flags |

Also implemented: a response cache keyed by the normalised request, a fixed
system prompt placed first (so providers with prefix caching can reuse it), and
an hourly call budget. Measured sizes are in the eval report. Token counts are
the gateway's estimate until a provider reports usage; when one does, the eval
reports both.

## Model routing

No key is stored in the repository. Configure with environment variables:

```bash
export AURAGUARD_LLM_API_KEY=...                       # or OPENAI_API_KEY
export AURAGUARD_LLM_BASE_URL=https://api.openai.com/v1 # any OpenAI-compatible endpoint
export AURAGUARD_LLM_MODELS="fast=<model>,reasoning=<model>"
export AURAGUARD_LLM_PRICES="<model>=<in>/<out>"       # optional, USD per million tokens
export AURAGUARD_EMBED_MODEL=<embedding model>          # optional, eval only
export AURAGUARD_LLM_BUDGET_PER_HOUR=60
```

Without these the service runs fully on the deterministic generator and says
so (`model_id: deterministic-template-v1`). `POST /api/ask` uses this same
router and the same `model_calls` log. If no key is set, or the model fails
or names a medicine or a diagnosis, the answer quotes the retrieved text
instead. `AURAGUARD_ASK_LLM_URL` and `AURAGUARD_ASK_MODEL` remain a fallback
for a generate-style endpoint such as Ollama's `/api/generate`, and only when
this router is not configured.

Roles are free-form names; `fast` is tried first for action cards and every
other registered model is a fallback before the deterministic generator. The
committed evaluation ran `gpt-5.4-mini`, `gpt-5.4-nano` and `gpt-4o-mini`:
`gpt-5.4-mini` had all 13 cards pass the guardrails and `gpt-5.4-nano` 12 of
13, while `gpt-4o-mini` paraphrased too freely and fell back to the
deterministic card in about half the cases. Recommended setting from that run:
`AURAGUARD_LLM_MODELS="fast=gpt-5.4-mini,backup=gpt-5.4-nano"`.

A model card costs roughly two to four seconds; the deterministic card takes
about a millisecond and scored the same on every check, so the demo defaults
to it and `mode: "auto"` uses the model when one is configured.

## Privacy and data lifecycle

- Collected: event type, time, peak acceleration, stillness time, audio
  peak-to-peak level, link and arm state, cry confidence and duration. No raw
  audio leaves the baby unit.
- Identifiers must match a pseudonym pattern; a name with a space or capital
  letter is rejected at the API.
- Stored in SQLite (`server/data/care.sqlite3`, git-ignored) with row caps on
  telemetry, reports and the model-call log.
- Sent to a model, if one is configured: an aggregate summary and guideline
  excerpts. Never identifiers, and never an unredacted note.
- Every served card is stored with its sources, guardrail record and token
  usage; every model call is logged with latency and tokens.

## What is not built

- Clinical validation of the cry-cause classifier, and any use of its label by care. A classical model is trained on Donate a Cry and served at `POST /api/cry-cause` (grouped OOF Macro-F1 0.2276, non-diagnostic; Roadmap A6), but care does not read a cry-cause label and it must not set the risk tier.
- Models trained on the real recordings. `data/recordings/` is used only to test the simulator-trained models and to drive simulation mode.
- PostgreSQL and pgvector; storage is SQLite and retrieval is lexical.
- Push, SMS, Telegram, or WhatsApp. `server/care/notify.py` is off unless
  `NOTIFICATIONS_ENABLED` is true. With `NOTIFICATIONS_WEBHOOK_URL` set, it
  POSTs the headline, first step, and disclaimer as JSON. With no URL it
  only keeps that message in memory.
- Bangla action-card text. A `language: bn` request is answered in English
  and says the translation is not in the corpus.
- A 100-question eval. Retrieval is still the lexical graph strategy.
  `Retriever.search_hybrid` can fuse a caller-supplied dense ranking, and
  with no ranking it returns the keyword result. It is not the default.
- A neural entailment model. The lexical grounding check now also rejects a
  sentence that adds a negation the cited guidance does not contain. It does
  not judge paraphrases by meaning.
- Background workers. Model calls that do run still happen inside the request.
- Clinical review of the knowledge base, and any trial with real infants. The
  only real data is ten short bench recordings of the motion sensor. Bullet
  ids such as `SS-01` are stable labels for those unreviewed sentences, not
  a sign-off. Fall recall is still unknown: `data/recordings/imu_bench_50hz_candidates.json`
  is an automatic peak list, not a set of fall times.

## Run it

```bash
python server/app.py                       # then open http://127.0.0.1:8000/docs#care
python -m evals.run_eval                   # regenerate the evaluation report
python -m unittest discover -s server -p "test_*.py"
```
