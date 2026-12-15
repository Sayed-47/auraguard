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
node server/test_receiver_ui.cjs                        # dashboard contract (14 tests)
python -m server.ai.train --n 500 --seed 7              # retrain + regenerate ai_weights.h
python firmware/tests/host_ai/gen_vectors.py            # rebuild parity vectors
```

Current totals: **210 Python tests** (gateway, both room-unit parsers, AI
classifiers, wander, MCP tools, vision pipeline, grounded assistant, ChronicCare
layer and eval-report consistency) and **15 Node contract tests**,
all passing. On Linux the Node suite finds `python3` when `python` is absent
(`PYTHON` overrides that). The vision pipeline additionally has deterministic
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

`python -m evals.run_eval` runs eight suites and writes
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
| Motion model on real recordings | Shipped softmax, Gaussian naive Bayes, k-nearest neighbours, all trained on simulator data only | Fall alerts on everyday activities, window agreement, behaviour on impact and fall recordings | See below |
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

### Real recorded sensor data

`data/recordings/imu_bench_50hz.csv` is the first real-sensor data in the
project: ten labelled recordings from the baby unit's MPU6050 (about two
minutes in total). The suite replays each one through a Python port of the
firmware's fall logic with the shipped classifier, which was trained on
simulator data and had never seen them.

- **No false alarm on everyday movement.** Rest, sitting, standing, lying
  down, walking, turning and running (82 seconds) raised no fall alert, at any
  of 25 start offsets. Running crossed the impact trigger twice and the model
  vetoed both.
- **The fall recording raised an alert, but recall is unknown.** One candidate
  was confirmed and one was vetoed as "active". The recording is not annotated
  with how many falls it contains, so this is not a recall figure, and the
  vetoed candidate may be a missed fall.
- **The alert count is not stable.** Played back to back, as simulation mode
  does, the same fall recording gives two alerts instead of one, because
  detector state carries over from the preceding recording.
- **Simulator accuracy did not predict real-data behaviour.** Gaussian naive
  Bayes was the best model on simulator windows, but on the real recordings it
  called only about 38% of stationary windows "normal". The shipped softmax
  and k-nearest neighbours called all of them normal. This is the evidence for
  keeping the softmax model; k-nearest neighbours agreed on one more moving
  window but needs thousands of stored values on the ESP32.

These are bench recordings, one short take per activity. They are not data
from an infant and they do not validate the fall detector.

### Language-model rows

The committed report was generated with an OpenAI endpoint and three models.
What it shows:

- `gpt-5.4-mini`: all 13 golden cases produced valid JSON, matched the
  engine's tier, kept the disclaimer, triggered no safety rule, and passed the
  grounding check, including the notes asking for a diagnosis, a dose, and
  reassurance. It was also the fastest of the three.
- `gpt-5.4-nano`: 12 of 13 in the committed run (13 of 13 in an earlier one);
  the remaining card failed the grounding check and was replaced.
- `gpt-4o-mini`: valid and safe, but its steps drifted from the guidance; in
  about half the cases the grounding check rejected its card and the
  deterministic card was served. The guardrail did its job.
- The deterministic generator passes the same checks in about a millisecond,
  against two to four seconds for a model, so the selection rule keeps it as
  the default. What a model adds is a more specific, readable pattern summary;
  the harness does not score that.
- Provider-reported prompt tokens fell from about 17,500 (raw events) to about
  700 (optimized). The gateway's own estimate was about 14% above the
  provider's count.
- Embedding retrieval (`text-embedding-3-small`) scored below the lexical
  graph strategy on this small corpus (23 of 25 at rank 1 against 25 of 25).

Exact figures are in the generated report; model latency and wording vary
between runs. Model rows appear only when an endpoint is configured and
answers a probe call. Otherwise the report says `not_run` with the reason and
a test enforces that no model score is present. To regenerate:

```bash
export AURAGUARD_LLM_API_KEY=...
export AURAGUARD_LLM_MODELS="fast=gpt-5.4-mini,backup=gpt-5.4-nano,legacy=gpt-4o-mini"
export AURAGUARD_EMBED_MODEL=text-embedding-3-small
python -m evals.run_eval
```

### Limits of the ChronicCare evaluation

- Apart from the ten bench recordings of the motion sensor, every event and
  audio window is simulated. No number here is a clinical performance claim.
- The knowledge base is the team's paraphrase of public guidance and has not
  been reviewed by a clinician.
- Golden cases and expected tiers were written by the team.
- Grounding is a lexical-overlap check, not semantic entailment.
- Token counts are estimates until a provider reports usage.
