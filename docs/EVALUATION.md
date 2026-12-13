# AuraGuard evaluation

How the classifiers and pipeline are measured, and how to reproduce every number.

## Classifier metrics (held-out simulator seeds)

Training and evaluation use disjoint seeds of the physics simulator
(`server/ai/simulate.py`). The shipped weights (`server/ai/weights/`) score:

| Model | Task | Held-out accuracy | Safety metric |
| --- | --- | --- | --- |
| Motion (3-class softmax, 11 features) | normal / play-running / fall | **100%** (train `seed=7`, eval `seed=1234` in tests) | running misread as fall ≤ 2%; fall recall ≥ 95% |
| Cry (binary softmax, 9 features) | baby cry vs hiss/knock/tone/fan | **99%** (same protocol) | cry recall ≥ 85% |

Thresholds are enforced as test assertions in `server/test_ai.py`
(`test_accuracy_on_fresh_seed`, `test_running_is_not_reported_as_fall`,
`test_falls_are_not_missed`, `test_cry_recall_on_fresh_seed`), not eyeballed
once — every future retrain must beat the same floors to pass CI.

## Firmware parity

`firmware/tests/host_ai/` compiles the real ESP32 sketch with g++ (Arduino/BLE
stubs) and feeds shared vectors through the C inference port:

- motion: 12/12 vectors match Python probabilities within **1e-3**
- cry: 12/12 within **2e-3**
- fall gate behavior: all 4 fall windows send `FALL`; all 4 play/running
  windows are vetoed by the AI

## Suite totals and how to rerun

```bash
python -m unittest discover -s server -p "test_*.py"   # parser, AI, MCP, wander tests
node server/test_receiver_ui.cjs                        # dashboard contract (12 tests)
python -m server.ai.train --n 500 --seed 7              # retrain + regenerate ai_weights.h
python firmware/tests/host_ai/gen_vectors.py            # rebuild parity vectors
```

Current totals: **165 Python tests** (gateway, both room-unit parsers, AI
classifiers, wander, MCP tools, vision pipeline, grounded assistant, ChronicCare
layer and eval-report consistency) and **12 Node contract tests**,
all passing. The vision pipeline additionally has deterministic
synthetic-scene coverage (still/calm/active/high, no-motion timer, feed loss)
and the assistant has retrieval-relevance and answer-grounding coverage;
camera thresholds were calibrated against measured synthetic energies.

## Known limits (honest evaluation)

- Training data is simulator-generated physics, not real nursery captures;
  `docs/AI.md` documents the retrain path. Accuracy on real infants is
  unmeasured — the safety-first fusion exists precisely for this gap.
- Range zones are RSSI heuristics tuned for one module/room; they need
  on-site tuning (`RSSI_NEAR`/`RSSI_FAR`).
- The AI sketch has been host-compiled and cross-validated, but not yet
  flashed to hardware in this environment.

## ChronicCare evaluation harness

`python -m evals.run_eval` runs seven suites and writes
[`evals/latest_eval_report.json`](../evals/latest_eval_report.json) and a
readable [`evals/latest_eval_report.md`](../evals/latest_eval_report.md). The
running server exposes the same report at `/api/v1/evals/latest` and renders
it on `/docs#evals`. Golden cases are in
[`evals/golden_cases.json`](../evals/golden_cases.json).

Each suite compares alternatives on identical data, records a selection rule,
and the selection is what the server uses. `server/test_care.py` fails if a
runtime default drifts from the committed report.

| Suite | Alternatives compared | Metric | Selected |
| --- | --- | --- | --- |
| On-device classifiers | Shipped softmax, Gaussian naive Bayes, k-nearest neighbours | Accuracy, macro-F1, per-class recall, stored values, inference time | See below |
| Anomaly detection | Z-score at four thresholds, isolation forest at two contamination rates, either/both combinations | Precision, recall, F1, false-alarm hours per normal day; chosen on dev seeds, reported on held-out seeds | Z-score at 3.5 |
| Risk fusion | Rules vs 17 hand-labelled cases and 20 simulated nights | Tier accuracy, critical recall, false criticals | n/a |
| Retrieval | Fixed chunks, heading chunks, contextual headers, graph expansion (and embeddings when an endpoint exists) | hit@1, hit@3, MRR, context tokens | Graph expansion |
| Token optimisation | Four prompt levels | Estimated prompt tokens, retention of the bullets the served card quotes | `optimized` |
| Action cards | Deterministic generator and every configured model, on 13 golden cases | Tier, schema, grounding, safety, latency; the model's raw output before guardrails | Highest composite |
| Resilience | 15 failure scenarios with simulated endpoints and the real API | Pass or fail | n/a |

### What the evaluation changed

- **Anomaly threshold.** The plan specified z > 2.5 and an isolation forest
  with contamination 0.08. On held-out seeds z = 2.5 raised about 0.9 false-alarm
  hours per normal day and the isolation forest about 2.0. Z-score at 3.5 keeps
  recall near 0.88 with about 0.08. The default was changed to 3.5, and the
  isolation forest is implemented but not used.
- **Retrieval.** Graph expansion answered all 25 golden questions at rank 1;
  the other three missed one. With 25 questions that is a one-question
  difference, so the result is "no worse and slightly cheaper in tokens", not
  proof that graph retrieval is better in general.
- **Prompt size.** Sending an aggregated summary instead of raw events removes
  about 91% of the estimated prompt tokens; compressing guidance takes it to
  about 95% while keeping every bullet the served card quotes.
- **Motion classifier.** Gaussian naive Bayes scored 300/300 on the held-out
  simulator windows against 298/300 for the shipped softmax. The firmware still
  ships the softmax model: it is the one cross-checked against the C port, and
  a two-window difference on simulated data does not justify a re-port. The
  report records "selected" and "shipped" separately so this is visible.
- **One known failure.** One simulated normal night (seed 9) contains a single
  hour that crosses the anomaly threshold and is reported as WARNING. It is
  left failing in the report instead of tuning the threshold to hide it.

### Language-model rows

Model rows appear only when an endpoint is configured and answers a probe
call. Otherwise the report says `not_run` with the reason, the action-card
suite lists only the deterministic generator, and a test enforces that no
model score is present. To add them:

```bash
export AURAGUARD_LLM_API_KEY=...
export AURAGUARD_LLM_MODELS="fast=<model>,reasoning=<model>"
export AURAGUARD_EMBED_MODEL=<embedding model>   # optional
python -m evals.run_eval
```

### Limits of the ChronicCare evaluation

- Every event and audio window is simulated. No number here is a clinical
  performance claim.
- The knowledge base is the team's paraphrase of public guidance and has not
  been reviewed by a clinician.
- Golden cases and expected tiers were written by the team.
- Grounding is a lexical-overlap check, not semantic entailment.
- Token counts are estimates until a provider reports usage.
