# AuraGuard roadmap: what exists and what to build next

This file is written so that any engineer or coding model can pick one task
and finish it without knowing the rest of the project. Part 1 says what is
implemented and where. Part 2 is the rules for doing any task. Part 3 is the
task list for AI, RAG and orchestration, in the order worth doing.

Keep it current: when a task is finished, move it to Part 1 and delete its
card.

---

## Part 1. What is implemented today

### On-device AI (runs on the ESP32)

| Thing | Where | State |
| --- | --- | --- |
| Cry-vs-noise classifier, 9 audio features, softmax | `server/ai/features.py`, `server/ai/models.py`, weights in `server/ai/weights/cry.json` | Trained on simulator data. 99.0% on held-out simulator windows. |
| Fall-vs-play classifier, 11 motion features, softmax | same files, `weights/motion.json` | Trained on simulator data. Zero false falls on 82 s of real everyday recordings. |
| Safety gate: impact, then stillness, then classifier | `firmware/esp32_baby_unit_ai/`, Python port in `server/ai/replay.py` | A model misfire cannot silence the stillness gate. |
| Simulator that makes training data | `server/ai/simulate.py` | Physics-based, not real infants. |
| Trainer and firmware weight export | `server/ai/train.py` writes `firmware/esp32_baby_unit_ai/ai_weights.h` | Works. |
| Bluetooth range warning (WANDER) | `server/ai/proximity.py` | Heuristic on signal strength. |
| Real recordings | `data/recordings/imu_bench_50hz.csv` | Ten activities, about two minutes. Used for testing only. |

Not done: the classifiers are **not** in the v2.0 sketches (`firmware/esp32_*_v2/` use threshold rules). No model is trained on real data. The fall recording is not annotated, so fall recall is unknown.

### Server AI (the ChronicCare layer, `server/care/`)

| Step | File | What it does today |
| --- | --- | --- |
| Ingest | `schemas.py`, `store.py`, `api.py` | Validates and de-duplicates telemetry into SQLite. |
| Baseline and anomaly | `anomaly.py` | Hourly features; time-of-day z-score at 3.5 (isolation forest implemented, not used). |
| Risk fusion | `risk.py` | Rules produce reasons, a 0-100 score and a tier. |
| Retrieval (RAG) | `kb.py` | BM25 over heading chunks with contextual headers and one-hop graph expansion; returns parent documents. Corpus: 8 files in `knowledge_base/`. |
| Card writing | `triage.py` | Deterministic generator quotes knowledge-base bullets; or a model writes the card from a compact prompt. |
| Guardrails | `guardrails.py` | Input: personal-data redaction, injection detection. Output: schema, fixed tier and disclaimer, no diagnosis/medicine/false reassurance, lexical grounding check. |
| Tokens | `tokens.py` | Estimator, guidance compression, response cache. |
| Report | `triage.py` | 24-hour handoff report, JSON and Markdown. |

### Orchestration

| Thing | Where | State |
| --- | --- | --- |
| Model router | `server/care/router.py` | OpenAI-compatible; tries the `fast` role, then every other model; hourly call budget; logs latency and tokens per call. |
| Fallback chain | `TriageService.generate` in `triage.py` | model 1, then model 2, then deterministic card. One attempt per model, no repair prompt. |
| Pipeline | `build_context` then `generate` in `triage.py` | A fixed sequence of function calls, run synchronously inside the HTTP request. No step trace, no queue. |
| Live event bridge | `CareService.bridge_event` in `api.py` | Receiver events become telemetry rows. |
| Simulation mode | `server/sim.py` | Replays the recordings through the fall logic. |
| Second assistant | `server/ai/rag.py` (`/api/ask`) | Separate question-answering path over docs and events; does **not** use the router or the guardrails above. |
| Agent access | `server/mcp_server.py`, `server/mcp_tools.py` | Exposes receiver status, events and docs search. Does not expose the ChronicCare layer. |

### Evaluation (`evals/run_eval.py`)

Eight suites: `edge_models`, `real_imu`, `anomaly`, `risk_fusion`, `retrieval`, `token_optimization`, `action_cards`, `resilience`. Golden cases in `evals/golden_cases.json`. The report is `evals/latest_eval_report.md`. Known weak spots: 25 retrieval questions, 13 card cases, a lexical grounding check, and no judgement of how good a model's wording is.

---

## Part 2. Rules for doing any task here

Follow these every time. They are what keeps the project honest and working.

1. **Read first.** Open `AGENTS.md` and the files named in the task before changing anything.
2. **One task per branch and per pull request.** Do not mix tasks.
3. **Write the failing test first**, then the code, then make it pass. Tests live in `server/test_*.py`.
4. **Add the alternative to the eval before making it the default.** A new method goes into `evals/run_eval.py` as one more candidate. It becomes the default only if the eval selects it. Then rerun `python -m evals.run_eval` and commit the new report. `server/test_care.py` fails if defaults and report disagree.
5. **Never edit `evals/latest_eval_report.*` by hand.** Never invent a number.
6. **Say what is not done.** If something is planned, simulated, or unverified, write that in the doc you touch. Update the "built vs not built" tables in `README.md` and `docs/CHRONICCARE.md`.
7. **No keys in the repository.** Models are configured only through `AURAGUARD_LLM_*` environment variables.
8. **The tier and the disclaimer are never decided by a model.** Do not weaken a guardrail to make a test pass.
9. **Simulation must stay labelled**, and simulated falls must come from the replayed fall logic, never a script.
10. **Keep the core dependency-free.** `server/requirements.txt` is what the hosted site installs. Anything heavier goes in an optional requirements file and must be imported lazily. Before deploying, start the app in a clean virtual environment that has only `requirements.txt`.
11. **Finish with the checks:**

```bash
python -m unittest discover -s server -p "test_*.py"
node server/test_receiver_ui.cjs
python -m evals.run_eval --quick --no-write
```

### Prompt to give a model for one task

Copy this, replace the two placeholders, and paste it with the task card:

```text
You are working in the AuraGuard repository. Read AGENTS.md and docs/ROADMAP.md Part 2 first and follow every rule.
Do exactly one task: <TASK ID AND TITLE>.
Task card:
<PASTE THE CARD>
Work in this order: read the listed files, write a failing test, implement, run the three check commands,
update the docs the card names, then show me the diff and the test output.
Do not change anything outside the files the card lists unless a test requires it, and say so if you do.
If a step in the card is impossible or unclear, stop and ask instead of guessing.
```

---

## Part 3. Task cards

Each card has: why, files, steps, and "done when". Sizes: S is under a day, M is a few days, L is a week or more. Do them roughly top to bottom inside each section.

### A. AI models

#### A1. Annotate the fall recording and measure recall (S)

- **Why:** fall recall is the most important number the project does not have.
- **Files:** `data/recordings/`, `data/recordings/README.md`, `evals/run_eval.py` (`suite_real_imu`), `server/test_sim.py`.
- **Steps:**
  1. Record again with the data-collection firmware, or annotate the existing recording: for each intended fall or impact write its start time in milliseconds.
  2. Save as `data/recordings/imu_bench_events.csv` with columns `activity,t_ms,kind` where `kind` is `fall` or `impact`.
  3. In `suite_real_imu`, match each annotated fall to a replay decision within 3 seconds after it. Report `falls_annotated`, `falls_alerted`, `recall`.
  4. Record at least 20 falls and 20 non-fall impacts if you can; say how many in the README.
- **Done when:** the report shows a recall figure with its count, and the "recall is unknown" sentences in `README.md`, `docs/EVALUATION.md` and `data/recordings/README.md` are replaced by the measured figure.

#### A2. Make the fall decision stable around an impact (M)

- **Why:** the same fall recording gives one alert in isolation and two when played after another recording. One candidate in it is vetoed and may be a missed fall.
- **Files:** `server/ai/replay.py` (`FallReplay._evaluate`), `firmware/esp32_baby_unit_ai/esp32_baby_unit_ai.ino` (`evaluateCandidate`), `firmware/tests/host_ai/`, `evals/run_eval.py`.
- **Steps:**
  1. In `FallReplay`, classify three windows (ending at the stillness check, 0.3 s earlier and 0.3 s later) and use the highest fall probability and the lowest active probability for the decision.
  2. Add this as a second candidate in `suite_real_imu` ("single window" vs "three windows") and report alerts in isolation and in continuous playback for both.
  3. Only if everyday false alerts stay at zero and the two alert counts agree, port the same change to the sketch and extend the host parity test.
- **Done when:** the report shows both variants, everyday alerts are still 0, and the `finding` text no longer says the count is unstable. Needs A1 to judge recall.

#### A3. Train on real recordings (M)

- **Why:** every model is trained on simulator data only.
- **Files:** `server/ai/train.py`, `server/ai/replay.py` (`load_recordings`, `window_predictions`), `evals/run_eval.py`.
- **Steps:**
  1. Collect more recordings first: at least three sessions per activity on different days. Keep one whole session out as the test set. Never test on windows from a session used for training.
  2. Add `--real data/recordings/...` to `train.py` to mix real windows into the training set.
  3. Add candidates to the eval: simulator only, real only, mixed. Test all on the held-out real session and on simulator seed 1234.
  4. Ship new weights only if the mixed model is no worse on both.
- **Done when:** the report compares the three training sets on a held-out real session, and `weights/motion.json` matches the selected one.

#### A4. Put the classifiers into the v2.0 baby sketch (M)

- **Why:** the v2.0 hardware currently has no on-device AI.
- **Files:** `firmware/esp32_baby_unit_v2/`, `firmware/esp32_baby_unit_ai/` (source of the inference code), `docs/specs/MASTER_SPEC_V2.md` section 7, `firmware/tests/host_ai/`.
- **Steps:** copy feature extraction and inference from the AI sketch into the v2.0 sketch, keep the v2.0 BLE code unchanged, keep the stillness gate as the fallback, update the copy inside the master specification, and build the host parity test against the new sketch.
- **Done when:** the host test passes for the v2.0 sketch, the spec and the `.ino` are identical, and the docs still say "not bench-tested" until someone flashes it.

#### A5. Better baseline for the anomaly detector (S)

- **Why:** mean and standard deviation are thrown off by one bad night in the baseline.
- **Files:** `server/care/anomaly.py`, `evals/run_eval.py` (`ANOMALY_CANDIDATES`, `suite_anomaly`), `server/test_care.py`.
- **Steps:** add a detector that uses median and median absolute deviation, and one that weights recent days more. Add both to `ANOMALY_CANDIDATES`. Add a dev/test scenario where one baseline night is itself abnormal.
- **Done when:** the report lists the new candidates and the default equals the selected one.

#### A6. Cry-cause classifier (L, needs a dataset)

- **Why:** the plan's "Model A". Today the model only answers "is this a cry".
- **Files:** new `server/ai/cry_cause/` (optional dependencies in a new `server/requirements-audio.txt`), `evals/run_eval.py`.
- **Steps:** download a labelled public cry corpus and record its licence; extract features; compare at least two models with a speaker-independent split; report macro-F1 per class; keep it out of the risk rules until a clinician agrees how a "pain" label may be used.
- **Done when:** an eval suite reports held-out results with the dataset named. Do not claim clinical accuracy.

### R. Retrieval and grounding (RAG)

#### R1. Grow and review the knowledge base (M, needs a clinician)

- **Why:** 8 short files, paraphrased by the team, unreviewed.
- **Files:** `knowledge_base/*.md`, `knowledge_base/README.md`, `server/care/kb.py` (`bullets`).
- **Steps:**
  1. Keep the format: `## Caregiver steps` and `## Seek medical care if`, one idea per bullet.
  2. Give every bullet an id and a source, for example `- [SS-03] Place the baby on their back for every sleep. (AAP 2022)`. Update `bullets()` to return the id and strip it from the text.
  3. Have a paediatric professional review each file; record name, role and date in `knowledge_base/README.md`.
- **Done when:** every bullet has an id and a source, tests pass, and the README states honestly whether review happened.

#### R2. Bigger and harder golden set (S)

- **Why:** 25 questions cannot separate retrieval methods.
- **Files:** `evals/golden_cases.json` (`retrieval`), `evals/run_eval.py` (`suite_retrieval`).
- **Steps:** reach 100 questions. Include paraphrases with no shared words, Bangla and mixed Bangla-English questions, questions needing two documents (`"expect": ["a.md", "b.md"]`), and 15 questions the corpus cannot answer (`"expect": null`). Report "no-answer" precision: for unanswerable questions the top score should fall below a threshold.
- **Done when:** the suite handles list and null expectations and reports a no-answer metric.

#### R3. Hybrid retrieval at runtime (M)

- **Why:** lexical search fails when the caregiver's words differ from the guidance. Embeddings alone scored lower on this corpus, so combine them.
- **Files:** `server/care/kb.py` (`Retriever`, `STRATEGIES`), `server/care/router.py` (`embed`), `evals/run_eval.py`.
- **Steps:**
  1. Add strategy `hybrid`: rank with BM25 and with embeddings, merge with reciprocal rank fusion (`score = sum of 1 / (60 + rank)`).
  2. Embed the corpus once and cache it in `server/data/kb_embeddings.json`, keyed by a hash of the chunk text and the model name. Embed only the query at request time.
  3. If no embeddings endpoint is configured, `hybrid` must fall back to `graph` and say so in `/api/v1/models`.
  4. Add `hybrid` to the retrieval suite. Do R2 first, or the result will not mean anything.
- **Done when:** the report includes `hybrid`, and the default changes only if the eval selects it.

#### R4. Model-written context for each chunk (S)

- **Why:** "contextual retrieval" as usually described has a model write one sentence situating each chunk. Today the header is just title plus heading.
- **Files:** `server/care/kb.py` (`chunk_heading`), a new script `evals/build_chunk_context.py`.
- **Steps:** the script asks a model for one sentence per chunk and saves `knowledge_base/.context.json` (commit it, so runtime needs no model). Add strategy `contextual_llm` that prefixes that sentence. Add it to the eval.
- **Done when:** the report compares `contextual` and `contextual_llm`.

#### R5. A grounding check that understands meaning (M)

- **Why:** the current check counts shared words. It can reject a correct paraphrase (this is why `gpt-4o-mini` fell back half the time) and could accept a wrong sentence that reuses the right words.
- **Files:** `server/care/guardrails.py` (`grounding`), `server/care/triage.py` (`check_model_card`), `evals/golden_cases.json`, `evals/run_eval.py`.
- **Steps:**
  1. Build a labelled set first: 60 pairs of (statement, guideline text, supported yes/no), including correct paraphrases and "same words, opposite meaning" traps such as "place the baby on their front for every sleep".
  2. Add a second checker: a model judges each statement against the guidelines and returns JSON `{"supported": true/false, "bullet_id": "..."}`.
  3. Evaluate lexical vs model judge vs "lexical, then judge only for borderline scores" on the labelled set: precision, recall, extra tokens, extra latency.
  4. If no model is configured, keep the lexical check.
- **Done when:** the report has a grounding-checker suite and the selected checker is the one in use.

#### R6. Show the source of every sentence (S, after R1)

- **Why:** an auditor should be able to click from a card step to the guidance it came from.
- **Files:** `server/care/triage.py`, `server/care/schemas.py`, `server/docs_static/care.js`.
- **Steps:** return `citations: [{"statement_index": 0, "bullet_id": "SS-03", "source": "safe_sleep.md"}]` beside the card (do not change the `ActionCard` schema). Fill it exactly for the deterministic card and by best match for model cards. Show the ids on the `/docs` demo.
- **Done when:** every statement in every golden case has a citation or an explicit "none".

#### R7. One assistant, not two (M)

- **Why:** `/api/ask` (`server/ai/rag.py`) has its own retrieval, its own model call and no guardrails.
- **Files:** `server/ai/rag.py`, `server/care/router.py`, `server/care/guardrails.py`, `server/test_rag.py`.
- **Steps:** make `GroundedAssistant` call `ModelRouter.chat_json` instead of its own HTTP code; screen the question with `screen_note`; apply `output_violations` to the answer; keep the extractive answer as the fallback; keep the response shape so existing tests pass; add golden questions for it.
- **Done when:** one router, one set of guardrails, one call log for both features.

#### R8. Bangla cards (M)

- **Why:** the dashboard is bilingual; the cards are English only.
- **Files:** `knowledge_base/` (add `bn/` translations with the same bullet ids), `server/care/triage.py`, `server/care/schemas.py` (`TriageRequest.language`).
- **Steps:** translated bullets for the deterministic path; a `language` field in the prompt for the model path; the disclaimer translated and fixed; the grounding check run against the same-language guidance; golden cases in Bangla.
- **Done when:** the card suite reports English and Bangla separately. Translations need a fluent reviewer.

### O. Orchestration

#### O1. A visible pipeline with a trace (S)

- **Why:** the pipeline is a hidden sequence of calls. Judges and debuggers want to see each step, its time and its result.
- **Files:** `server/care/triage.py`, `server/care/api.py`, `server/care/store.py`, `server/docs_static/care.js`.
- **Steps:**
  1. Create a small `Trace` helper: `with trace.step("retrieve"): ...` records name, milliseconds, and a short result summary.
  2. Wrap the steps: `context`, `anomaly`, `risk`, `screen_note`, `retrieve`, each `model_call`, `validate`, `fallback`.
  3. Return `trace: {"id": "...", "steps": [...]}` in the summary and demo responses, and store it with the report.
  4. Draw the steps on the `/docs` demo.
- **Done when:** every response carries a trace, and a test checks the step names and order for the deterministic and the model path.

#### O2. Route by severity (S)

- **Why:** a CRITICAL card should never wait three seconds for a model, and a ROUTINE night does not need one.
- **Files:** `server/care/triage.py` (`generate`), `evals/run_eval.py` (`suite_cards`).
- **Steps:** add a policy table: CRITICAL returns the deterministic card at once (optionally a model rewrite later, see O4); WARNING uses the model with a 4-second deadline; ROUTINE uses the deterministic card. Make the policy a setting (`AURAGUARD_CARD_POLICY`). Report latency and tokens per tier in the eval.
- **Done when:** the eval shows p95 latency for CRITICAL equal to the deterministic path.

#### O3. One repair attempt before falling back (S)

- **Why:** today a model gets one try. Telling it exactly what failed often fixes it, which would rescue cheaper models.
- **Files:** `server/care/triage.py` (`generate`, `check_model_card`).
- **Steps:** when a card fails, send one follow-up: the model's own JSON plus the error from `check_model_card` (for example "statement 3 is not supported by GUIDELINES; remove or restate it"). Check the second answer with the same guardrails. Count tokens for both calls. Add to the eval: served-by-model rate and tokens with and without repair, per model.
- **Done when:** the report shows whether repair is worth its tokens, and it is on by default only if it is.

#### O4. Background jobs for model work (M)

- **Why:** model calls run inside the HTTP request and block it.
- **Files:** `server/care/api.py`, `server/care/store.py`, `server/app.py` (lifespan tasks).
- **Steps:** `POST /api/v1/triage/summary` returns the deterministic card immediately with `enrichment: "pending"`; an asyncio worker runs the model path and stores the result; `GET /api/v1/triage/{report_id}` returns the enriched card when ready. Keep a synchronous mode for the eval.
- **Done when:** the endpoint answers in milliseconds with a model configured, and a test covers pending, done and failed.

#### O5. Judge the wording, not only the rules (M)

- **Why:** the eval cannot tell a clear card from a confusing one, so the deterministic generator always ties with the best model.
- **Files:** `evals/run_eval.py` (new `suite_card_quality`), `evals/golden_cases.json`.
- **Steps:** a judge model scores each card from 1 to 5 on clarity for a tired parent, specificity to the numbers in the context, and absence of alarmism, with a fixed rubric in the prompt. Use a different model as judge than the one being judged. Have a human score 20 cards and report agreement with the judge. Report the judge score separately; do not hide it inside the composite.
- **Done when:** the report has a quality column and states the judge-human agreement.

#### O6. Prompt registry (S)

- **Why:** the prompt is a constant in code. Changing it silently changes behaviour.
- **Files:** new `server/care/prompts/card_v1.txt`, `server/care/triage.py` (`SYSTEM_PROMPT`, `PROMPT_VERSION`), `evals/run_eval.py`.
- **Steps:** move prompts to files named by version; record the prompt version and a hash in every stored report and in the eval report; allow the eval to run two prompt versions side by side.
- **Done when:** adding `card_v2.txt` and running the eval shows v1 and v2 rows.

#### O7. Protect the hosted endpoints (S)

- **Why:** the hosted API is public. Anyone can post telemetry or trigger model calls.
- **Files:** `server/care/api.py`, `server/care/router.py`, `server/app.py`.
- **Steps:** require an API token (`AURAGUARD_API_TOKEN`) for `POST /api/v1/telemetry` and for `mode` other than `deterministic`; add a per-address rate limit; set `AURAGUARD_LLM_PRICES` and show cost per card and per day on `/api/v1/models`; add a daily budget beside the hourly one.
- **Done when:** tests cover unauthorised, rate-limited and over-budget requests, and the demo page still works without a token in deterministic mode.

#### O8. Give agents the ChronicCare tools (S)

- **Why:** the MCP server exposes the receiver but not the risk score or cards.
- **Files:** `server/mcp_tools.py` (`ToolBox`, `tool_manifest`), `server/mcp_server.py`, `server/test_mcp_server.py`.
- **Steps:** add read-only tools `get_risk_summary`, `get_action_card` (deterministic), `get_24h_report`, `get_eval_summary`. Keep anything that changes state behind the existing permission gate.
- **Done when:** the tools appear in the manifest and are tested.

#### O9. Notifications with a human in the loop (M)

- **Why:** a WARNING or CRITICAL card reaches nobody who is not looking at the page.
- **Files:** new `server/care/notify.py`, `server/care/api.py`.
- **Steps:** a notifier interface with a console implementation and one real channel; send on tier change only, never repeat within 15 minutes for the same reason; the message contains the headline, the first step and the disclaimer, no identifiers; every send is logged. Off by default.
- **Done when:** tests cover de-duplication and the content rules. Sending real messages needs explicit owner approval.

#### O10. Continuous integration (S)

- **Why:** nothing runs the tests automatically, which is how a broken deploy reached the hosted site once.
- **Files:** new `.github/workflows/ci.yml`.
- **Steps:** on every push: install `server/requirements-test.txt`, run the Python tests, the Node tests and `python -m evals.run_eval --quick --no-write`. Add a second job that installs **only** `requirements.txt`, starts `uvicorn server.app:app` with `AURAGUARD_SIMULATE=1`, and checks `/healthz`.
- **Done when:** both jobs are green on GitHub.

#### O11. Move storage to PostgreSQL (L)

- **Why:** SQLite on the hosted dyno is wiped on every restart.
- **Files:** `server/care/store.py`, `docs/CHRONICCARE.md`, the schema in `docs/specs/ENTERPRISE_AI_PLAN.md` section 5.
- **Steps:** keep `CareStore`'s methods; add a PostgreSQL implementation chosen by `DATABASE_URL`; keep SQLite for local runs and tests; write the schema as migration files; only then consider a vector column for R3.
- **Done when:** the same tests pass against both stores.

---

## Suggested order

1. O10 (CI), O7 (protect endpoints), A1 (fall recall). These remove the biggest risks.
2. O1 (trace), O2 (route by tier), O3 (repair). Cheap, visible orchestration gains.
3. R2 (golden set), then R3 (hybrid) and R5 (semantic grounding). The golden set must come first.
4. A2, A3, A4. Model work that needs more recordings.
5. R1, R6, R8, O5. Quality and audit work that needs people (clinician, translator, human raters).
6. O4, O9, O11, A6. Larger builds.
