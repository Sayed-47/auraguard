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
| Ingest | `schemas.py`, `store.py`, `api.py`, `access.py` | Validates and de-duplicates telemetry into SQLite. When `AURAGUARD_API_TOKEN` or `AURAGUARD_DEVICE_TOKEN` is set, a post needs one of those bearer tokens. `POST /api/control` accepts only the API token. Telemetry is limited to 30 requests a minute per address, and triage, demo, and `/api/ask` to 10. With no token set, ingest and control stay open. |
| Baseline and anomaly | `anomaly.py` | Hourly features; time-of-day z-score at 3.5 (isolation forest implemented, not used). |
| Risk fusion | `risk.py` | Rules produce reasons, a 0-100 score and a tier. |
| Retrieval (RAG) | `kb.py` | BM25 over heading chunks with contextual headers and one-hop graph expansion; returns parent documents. Corpus: 8 files in `knowledge_base/`. Each quoted bullet has a stable id (`SS-01` and the same pattern). |
| Card writing | `triage.py`, `prompts/card_v1.txt` | Deterministic generator quotes knowledge-base bullets and cites their ids. In auto mode, CRITICAL and ROUTINE skip the model. WARNING may call a model with a 4 second timeout, then one repair, then the deterministic card. Each card records `prompt_version` and `prompt_hash`. |
| Guardrails | `guardrails.py` | Input: personal-data redaction, injection detection. Output: schema, fixed tier and disclaimer, no diagnosis/medicine/false reassurance, lexical grounding check. |
| Tokens | `tokens.py` | Estimator, guidance compression, response cache. |
| Report | `triage.py` | 24-hour handoff report, JSON and Markdown. |

### Orchestration

| Thing | Where | State |
| --- | --- | --- |
| Model router | `server/care/router.py` | OpenAI-compatible; tries the `fast` role, then every other model; hourly and daily call budgets (`AURAGUARD_LLM_BUDGET_PER_HOUR`, `DAILY_LLM_CALL_LIMIT` or `AURAGUARD_LLM_BUDGET_PER_DAY`); a daily dollar cap (`AURAGUARD_LLM_DAILY_USD_BUDGET`) summed from `model_calls` over 24 hours when prices are configured. A spent budget raises before any HTTP call. |
| Fallback chain | `TriageService.generate` in `triage.py` | Auto mode: CRITICAL and ROUTINE go straight to the deterministic card. WARNING, and an explicit `llm` mode: one model, one repair, then the next model, then the deterministic card. HTTP `auto` and `llm` are forced to the deterministic card unless the bearer token matches. |
| Pipeline | `build_context` then `generate` in `triage.py` | A fixed sequence of function calls, run synchronously inside the HTTP request. Each response carries a `trace` (`context`, `anomaly`, `risk`, `screen_note`, `retrieve`, then `model_call` / `validate` or `fallback`) and the demo page draws it. No queue. |
| Live event bridge | `CareService.bridge_event` in `api.py` | Receiver events become telemetry rows. |
| Simulation mode | `server/sim.py` | Replays the recordings through the fall logic. |
| Grounded assistant | `server/ai/rag.py` (`/api/ask`) | Uses the care `ModelRouter` and its call log when a model is configured. Otherwise it quotes the retrieved text. A question that tries to override the instructions is dropped. A model answer that names a medicine or a diagnosis falls back to the quote. `AURAGUARD_ASK_LLM_URL` remains only for a generate-style endpoint when the router is not configured. Covered by unit tests, not by a new eval suite. |
| Agent access | `server/mcp_server.py`, `server/mcp_tools.py` | Receiver status, events, and docs search, plus `get_risk_summary`, `get_action_card`, `get_24h_report`, and `get_eval_summary`. The care tools run the deterministic card on a labelled synthetic scenario. |
| Notifier | `server/care/notify.py` | Off unless `NOTIFICATIONS_ENABLED` is true. The message is the tier, headline, first step, and disclaimer. The same tier and headline are not repeated for 15 minutes. With `NOTIFICATIONS_WEBHOOK_URL` set, that JSON is POSTed. Push, SMS, and WhatsApp are not connected. |
| Continuous integration | `.github/workflows/ci.yml` | Green on branch `fail-safe-cards`, run 49134944215: Python tests, Node tests, the eval smoke run, and a boot check of `/healthz`. `main` picks this up when the branch is merged. |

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
- **Selected Stage 1 noise set (not downloaded, not trained):** [ESC-50](https://github.com/karolpiczak/ESC-50) (Karol J. Piczak, "ESC: Dataset for Environmental Sound Classification", ACM Multimedia 2015, [doi:10.1145/2733373.2806390](https://doi.org/10.1145/2733373.2806390)). The publisher describes 2,000 clips of 5 seconds at 44.1 kHz in 50 classes. The full set is CC BY-NC 3.0. A later cry-versus-noise retrain would pair household non-cry classes (door knock, vacuum cleaner, washing machine, and similar domestic sounds) with downsampled Donate a Cry clips. ESC-50 has no dedicated speech class and no household-fan class. Its crying-baby class must stay out of the negative set. This does not replace the motion steps above, and the shipped cry model stays the simulator-trained one until an eval selects a replacement. Do not commit the audio (`data/esc50/` is git-ignored).
- **Done when:** the report compares the three training sets on a held-out real session, and `weights/motion.json` matches the selected one. The ESC-50 retrain is not part of that done-when.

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

#### A6. Cry-cause classifier (L, classical model trained and served; CLAP experimental)

- **Status:** Classical model trained and served. `server/ai/cry_cause/classical_weights.json` (489-d features + balanced LogisticRegression, exported exactly from the trained pickle) is served at `POST /api/cry-cause` (lazy singleton, warmed at startup); grouped StratifiedGroupKFold OOF seed 42 Macro-F1 0.2276, accuracy 0.7659, majority baseline Macro-F1 0.1821 / accuracy 0.8359 — never quote accuracy without Macro-F1. Non-diagnostic; there is still no cry-cause input to `server/care/` and no cry-cause number in `evals/`. The CLAP round-4 model (Macro-F1 ~0.242) is experimental and not served. Scores from the papers below are not AuraGuard results.
- **Why:** the plan's "Model A". Today the model only answers "is this a cry".
- **Selected dataset:** Donate a Cry (`donateacry_corpus`). Download page: [Infant cry audio corpus](https://www.kaggle.com/datasets/warcoder/infant-cry-audio-corpus/data). Upstream: [gveres/donateacry-corpus](https://github.com/gveres/donateacry-corpus), cleaned folder `donateacry_corpus_cleaned_and_updated_data`. The publisher lists 457 `.wav` files: hungry 382, discomfort 27, tired 24, belly_pain 16, burping 8. Hungry is 382/457 of the clips (83.7% to one decimal place). Licence: [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1.0/) for the database and [DbCL 1.0](https://opendatacommons.org/licenses/dbcl/1.0/) for the contents. Contributors tagged the clips in the app; that is not a clinical review. The cleaned-folder note says the files are 8 kHz WAV. The corpus was downloaded for offline training and recounted (457 clips). Do not commit the audio. `data/donateacry_corpus/` is git-ignored. Download steps are in `server/ai/cry_cause/README.md`.
- **Filename groups:** each name encodes `<app_instance_uuid>-<timestamp>-<version>-<gender>-<age>-<reason>`. The upstream note says the UUID is an app install, not a verified infant id. The planned split is `StratifiedGroupKFold` grouped by that UUID, so clips from one install stay in one fold. That grouped splitter is what the reported OOF numbers use (221 groups, zero overlap asserted per fold).
- **Optional tabular cross-check:** [donateacrycorpusfeaturesdataset](https://www.kaggle.com/datasets/bhoomikavalani/donateacrycorpusfeaturesdataset). Use it only for a quick table-feature check. Raw audio stays the training set, so augmentation can stay inside the training fold and the features can match a later 16 kHz room-mic path. The table is not downloaded.
- **Baselines to implement later (their numbers stay theirs):**
  1. Tayyip Ozcan and Hafize Gungor (2025), "Baby Cry Classification Using Structure-Tuned Artificial Neural Networks with Data Augmentation and MFCC Features", *Applied Sciences* 15(5), 2648 ([doi:10.3390/app15052648](https://doi.org/10.3390/app15052648), [ResearchGate](https://www.researchgate.net/publication/389525116_Baby_Cry_Classification_Using_Structure-Tuned_Artificial_Neural_Networks_with_Data_Augmentation_and_MFCC_Features)). Their feature step uses 13 MFCCs at a 16 kHz sample rate. The network they describe starts with five hidden layers, grid-searches the architecture, and uses a LogSoftmax output.
  2. Kaggle notebook [classifying-infant-cry-type](https://www.kaggle.com/code/warcoder/classifying-infant-cry-type/notebook): a Log-Mel spectrogram and a 2D-CNN. Before that notebook can be our baseline, our own code still has to remove the lossy PNG round-trip, replace the RandomFourierFeatures output mismatch with Softmax, use grouped stratified splits, augment inside the training fold only, and report Macro-F1. None of those fixes exist here. Spectrograms are to be stored as raw float32, not images.
  3. Mohammed Hammoud, Melaku N. Getahun, Anna Baldycheva, and Andrey Somov (2024), "Machine learning-based infant crying interpretation", *Frontiers in Artificial Intelligence* 7:1337356 ([PMC10882089](https://pmc.ncbi.nlm.nih.gov/articles/PMC10882089/)). They extract 20 MFCCs, zero-crossing rate, and RMS on Donate a Cry and compare classical classifiers, including Random Forest. The lightweight baseline to implement is Random Forest on 20 MFCCs plus ZCR and RMS. Their paper resampled clips to 22050 Hz. Matching that setup is not done.
- **Evaluation (run):** `StratifiedGroupKFold` on the app-instance UUID; scaling/feature selection inside training folds only; class-balanced loss; Macro-F1 and per-class recall in `server/ai/cry_cause/REPORT.md` and `metrics/`. A cry-cause label must not set the risk tier or the disclaimer, and it stays out of the risk rules until a clinician agrees how a pain label may be used. Sirithepmontree, Katchamat, and Nuampa (2026), *Science Progress* 109(1) ([PMC12804663](https://pmc.ncbi.nlm.nih.gov/articles/PMC12804663/)), state the graded cry hypothesis: a cry may lie on a continuum of distress rather than a discrete cause. That is why the label would be non-diagnostic caregiver support. The review asks later work to combine cry audio with physiological signals. It does not evaluate IMU or BLE. AuraGuard's alarm already combines the binary cry flag with IMU motion and BLE proximity. That alarm path is not a cry-cause model.
- **Hardware boundary:** Stage 1 stays the on-device cry-versus-noise check. The AI sketch does that at 2 kHz. The flashed v2 baby sketch still uses its microphone threshold, not a cause classifier. Stage 2 runs in `server/ai/cry_cause/` on uploaded WAV audio (resampled to the 8 kHz training rate) and returns a non-diagnostic label/probabilities only; it does not offer a note to `server/care/` yet. A room-microphone / I2S path is future work.
- **Files:** `server/ai/cry_cause/` (serve.py, improve_classical.py, classical_weights.json, reports, metrics); numpy/scipy/scikit-learn pinned in `server/requirements.txt`. No candidate in `evals/run_eval.py` yet.
- **Steps done:** corpus downloaded into the git-ignored directory, counts checked, features extracted, classical/CLAP/ensemble compared under the protocol above. **Next:** only consider a care-layer note after clinician agreement on how a pain label may be used.
- **Done when:** held-out grouped results are reported with the dataset named (done for the classical model; see `server/ai/cry_cause/README.md`). Do not claim clinical accuracy. Remaining: eval-suite integration and any care-layer use.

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

- **Why:** the card already returns `citations` with `statement_index`, `bullet_id`, `source`, and `basis`. An exact bullet match fills the id. A paraphrase gets `bullet_id: null` and is not served: the deterministic card is used instead. The prompt tells the model to copy the bullet. The `ActionCard` schema is unchanged.
- **Files:** `evals/golden_cases.json`, `evals/run_eval.py`.
- **Steps:** assert every statement in every golden card case has a citation or an explicit none.
- **Done when:** the eval report shows that check. Unit tests already require a bullet id on every sentence of the deterministic fall card, and `SS-01` on the first safe-sleep step.

#### R8. Bangla cards (M)

- **Why:** the dashboard is bilingual; the cards are English only. `language: bn` is accepted and the response says the translation is not in the corpus. The served sentences and the disclaimer stay English. Do not add unreviewed Bangla clinical steps.
- **Files:** `knowledge_base/` (add `bn/` translations with the same bullet ids), `server/care/triage.py`.
- **Steps:** translated bullets for the deterministic path, written by a fluent reviewer; keep the disclaimer fixed; run grounding against the same-language guidance; add Bangla golden cases.
- **Done when:** the card suite reports English and Bangla separately.

### O. Orchestration

#### O2. Report latency by tier (S)

- **Why:** the policy is already on. `AURAGUARD_CARD_POLICY=severity` (the default) serves CRITICAL and ROUTINE from the deterministic card and gives WARNING a 4 second model timeout. Set the variable to `always` to call a model for every auto card.
- **Files:** `evals/run_eval.py` (`suite_cards`).
- **Steps:** report latency and tokens per tier. Do not change the policy until that column exists.
- **Done when:** the eval shows p95 latency for CRITICAL equal to the deterministic path. Unit tests already assert that a CRITICAL auto card makes zero model calls.

#### O3. Measure whether the repair is worth its tokens (S)

- **Why:** a failed card now gets one follow-up that includes `YOUR_PREVIOUS_JSON` and the validator error. The second answer uses the same guardrails. Tokens from both calls are counted. This is on by default.
- **Files:** `evals/run_eval.py`.
- **Steps:** add served-by-model rate and tokens with and without the repair, per model. Turn the repair off by default if the extra tokens do not help.
- **Done when:** the report shows that comparison. Unit tests already cover a repair that fixes a medicine sentence, and a second failure that falls back.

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

#### O6. Compare two prompt versions in the eval (S)

- **Why:** the card prompt now lives in `server/care/prompts/card_v1.txt`. Every card stores `prompt_version` (`card-v1`) and a short hash of the text, including the fixed disclaimer line.
- **Files:** `evals/run_eval.py`.
- **Steps:** let the eval run two prompt files and write a row for each.
- **Done when:** adding `card_v2.txt` and running the eval shows v1 and v2 rows.

#### O7. Set the hosted token (S)

- **Why:** the checks exist. `POST /api/v1/telemetry` returns 401 when `AURAGUARD_API_TOKEN` is set and the bearer is missing or wrong. A burst returns 429 with `Retry-After`. A daily budget of 0 still returns a full deterministic card. `/api/ask` uses the same per-address limit. The public demo does not send a token, so it cannot call a model.
- **Files:** the Heroku config, not the repository. Do not commit a token.
- **Steps:** set `AURAGUARD_API_TOKEN` on the hosted app. Until that variable is set, telemetry ingest on the hosted app stays open. Prices are still optional via `AURAGUARD_LLM_PRICES`.
- **Done when:** the hosted app rejects a telemetry post that has no bearer token.

#### O9. Connect one real notification channel (M)

- **Why:** the dry-run notifier is tested: off by default, 15-minute dedup, and the message has no profile id. Nothing is delivered to a person who is not looking at the page.
- **Files:** `server/care/notify.py`.
- **Steps:** add one channel the owner has approved. Keep `NOTIFICATIONS_ENABLED` false until that channel is verified.
- **Done when:** a real message has been received once, on purpose, and the owner has said to leave the flag on.

#### O10. Merge the green CI branch (S)

- **Why:** run [49134944215](https://github.com/Sayed-47/auraguard/actions/runs/49134944215) on `fail-safe-cards` passed both jobs. The test job installs numpy with `server/requirements-test.txt`, so the vision tests run. The boot job still installs only `server/requirements.txt`. The earlier failure on `main` (run 49129742087) was the missing numpy import.
- **Files:** merge `fail-safe-cards` into `main`.
- **Done when:** the same two jobs are green on `main`.

#### O11. Move storage to PostgreSQL (L)

- **Why:** SQLite on the hosted dyno is wiped on every restart.
- **Files:** `server/care/store.py`, `docs/CHRONICCARE.md`, the schema in `docs/specs/ENTERPRISE_AI_PLAN.md` section 5.
- **Steps:** keep `CareStore`'s methods; add a PostgreSQL implementation chosen by `DATABASE_URL`; keep SQLite for local runs and tests; write the schema as migration files; only then consider a vector column for R3.
- **Done when:** the same tests pass against both stores.

---

## Suggested order

1. O10 (merge the green branch), O7 (set the hosted token), A1 (fall recall). The token check and the severity policy are already in the code.
2. O2 (latency by tier in the eval), O3 (whether the repair is worth its tokens). The policy and the one repair are already on. The pipeline trace is in Part 1.
3. R2 (golden set), then R3 (hybrid) and R5 (semantic grounding). The golden set must come first.
4. A2, A3, A4. Model work that needs more recordings.
5. R1, R6, R8, O5. Quality and audit work that needs people (clinician, translator, human raters).
6. O4, O9, O11, A6. Larger builds.
