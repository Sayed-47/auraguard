# AuraGuard evaluation report

Generated 2026-12-13T13:00:02Z at commit `45f04f6` by `python -m evals.run_eval`. Do not edit by hand.

Language models: **ran** (gpt-5.4-mini, gpt-5.4-nano, gpt-4o-mini)

## What was selected

| Decision | Selected |
| --- | --- |
| motion classifier | `gaussian_naive_bayes` |
| cry classifier | `softmax_regression (shipped weights)` |
| motion classifier on real recordings | `k_nearest_neighbours_k5` |
| anomaly | `{"method": "zscore", "z_threshold": 3.5, "contamination": 0.08}` |
| retrieval | `graph` |
| prompt level | `optimized` |
| card generator | `deterministic-template-v1` |

## On-device classifiers

Physics simulator windows (server/ai/simulate.py). Alternatives trained on 200 windows per class (seeds 107/108); every model tested on 100 per class from seed 1234. The shipped softmax weights were trained on seeds 7/8.

### motion

| Model | Accuracy | Macro-F1 | Recall by class | Stored values | Host microseconds |
| --- | --- | --- | --- | --- | --- |
| softmax_regression (shipped weights) | 0.9933 | 0.9933 | [1.0, 0.98, 1.0] | 58 | 8.1 |
| gaussian_naive_bayes **(selected)** | 1.0 | 1.0 | [1.0, 1.0, 1.0] | 69 | 15.5 |
| k_nearest_neighbours_k5 | 0.9967 | 0.9967 | [1.0, 0.99, 1.0] | 6622 | 1976.3 |

### cry

| Model | Accuracy | Macro-F1 | Recall by class | Stored values | Host microseconds |
| --- | --- | --- | --- | --- | --- |
| softmax_regression (shipped weights) **(selected)** | 0.99 | 0.99 | [0.98, 1.0] | 38 | 5.5 |
| gaussian_naive_bayes | 0.97 | 0.97 | [0.99, 0.95] | 38 | 8.9 |
| k_nearest_neighbours_k5 | 0.995 | 0.995 | [0.99, 1.0] | 3618 | 1195.4 |

## Shipped motion model on real recorded sensor data

5919 samples of real MPU6050 data at 50 Hz in 10 labelled recordings (data/recordings/imu_bench_50hz.csv), captured from the baby-unit hardware with the data-collection firmware. Models were trained on simulator data only; none has seen these recordings.

One short recording per activity from a bench session, not from an infant. The number of intended falls in FALL_SIMULATION was not annotated, so fall recall cannot be computed. The accelerometer saturates at +/-8 g per axis in the impact recordings.

| Recording | Seconds | Peak g | Windows normal / active / fall | Fall candidates | Fall alerts | Vetoed by model | Alerts over 25 start offsets (min-max) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| REST | 12.8 | 1.07 | 11 / 0 / 0 | 0 | 0 | 0 | 0-0 |
| WALKING | 16.3 | 1.19 | 6 / 9 / 0 | 0 | 0 | 0 | 0-0 |
| RUNNING | 9.3 | 2.02 | 0 / 8 / 0 | 2 | 0 | 2 | 0-0 |
| SITTING | 9.3 | 1.32 | 8 / 0 / 0 | 0 | 0 | 0 | 0-0 |
| STANDING | 12.6 | 1.13 | 11 / 0 / 0 | 0 | 0 | 0 | 0-0 |
| LYING_DOWN | 8.7 | 1.14 | 7 / 0 / 0 | 0 | 0 | 0 | 0-0 |
| TURNING | 12.7 | 1.27 | 0 / 11 / 0 | 0 | 0 | 0 | 0-0 |
| SLIGHT_IMPACT | 13.9 | 11.62 | 1 / 11 / 0 | 2 | 0 | 2 | 0-0 |
| HARD_IMPACT | 9.2 | 13.86 | 0 / 7 / 1 | 1 | 0 | 1 | 0-0 |
| FALL_SIMULATION | 13.7 | 13.36 | 0 / 8 / 4 | 2 | 1 | 1 | 1-1 |

Everyday activities (81.7 s): 0 fall alerts, at most 0 over all start offsets; 2 impact candidates vetoed by the model.

Fall alerts per recording were the same for all 25 start offsets. Played back to back in simulation order through one detector, the recordings gave {'FALL_SIMULATION': 2} against {'FALL_SIMULATION': 1} in isolation. Detector state carried over from the preceding recording changes which candidates are confirmed, so the count of alerts in the fall recording is not a stable number.

| Model (trained on simulator only) | Stationary windows called normal | Moving windows called active | Everyday windows called fall |
| --- | --- | --- | --- |
| softmax_regression (shipped weights) | 100.0% | 82.3% | 0 of 71 |
| gaussian_naive_bayes | 37.8% | 100.0% | 0 of 71 |
| k_nearest_neighbours_k5 **(selected)** | 100.0% | 85.3% | 0 of 71 |

## Anomaly detectors (held-out test seeds)

Synthetic 8-day telemetry (server/care/simulate.py): 6 dev seeds to choose a configuration, 12 held-out test seeds to report it. Positive hours are 01:00-05:59 of the reflux scenario night.

| Configuration | Precision | Recall | F1 | False-alarm hours per normal day |
| --- | --- | --- | --- | --- |
| zscore_2.5 | 0.7606 | 0.9 | 0.8244 | 0.917 |
| zscore_3.0 | 0.9643 | 0.9 | 0.931 | 0.083 |
| zscore_3.5 **(selected on dev)** | 0.9815 | 0.8833 | 0.9298 | 0.083 |
| zscore_4.0 | 1.0 | 0.8167 | 0.8991 | 0.0 |
| iforest_c0.08 | 0.5263 | 0.8333 | 0.6452 | 2.0 |
| iforest_c0.03 | 0.6949 | 0.6833 | 0.6891 | 0.833 |
| either_z3.5_c0.03 | 0.7465 | 0.8833 | 0.8092 | 0.833 |
| both_z2.5_c0.08 | 0.8333 | 0.8333 | 0.8333 | 0.417 |

## Risk fusion

Tier accuracy 97.3% over 37 cases; critical recall 100.0%; false criticals 0.

- FAILED `normal_night:seed9`: expected ROUTINE, got WARNING

## Retrieval strategies

25 paraphrased caregiver questions, each labelled with the knowledge-base document that answers it (8 documents).

| Strategy | hit@1 | hit@3 | MRR | Chunks | Mean tokens, top 3 |
| --- | --- | --- | --- | --- | --- |
| fixed | 0.96 | 1.0 | 0.98 | 30 | 234.2 |
| heading | 0.96 | 1.0 | 0.98 | 32 | 222.6 |
| contextual | 0.96 | 1.0 | 0.98 | 32 | 209.4 |
| graph **(selected)** | 1.0 | 1.0 | 1.0 | 32 | 207.6 |
| dense:text-embedding-3-small | 0.92 | 1.0 | 0.9533 | 32 | n/a |

## Token optimisation

Four simulated scenarios (seed 7). Token counts are estimates from server/care/tokens.py unless a provider reported usage.

| Level | What is sent | Mean prompt tokens (est.) | Reduction | Served-bullet retention |
| --- | --- | --- | --- | --- |
| baseline | raw 24 h event list + hourly rows + 3 full documents | 18978.0 | 0.0% | 100% |
| summary | aggregated summary + 3 full documents | 1341.2 | 92.9% | 100% |
| summary_top2 | aggregated summary + 2 full documents | 1071.0 | 94.4% | 100% |
| optimized **(selected)** | aggregated summary + 2 documents compressed to their 3 most query-relevant steps and 3 red flags | 791.2 | 95.8% | 100% |

Provider-measured:

| Model:level | Prompt tokens (provider) | Prompt tokens (est.) | Completion tokens | Served by model | Mean latency ms |
| --- | --- | --- | --- | --- | --- |
| gpt-5.4-mini:baseline | 17500.8 | 18978.0 | 358.5 | 100% | 2501.5 |
| gpt-5.4-mini:optimized | 695.8 | 791.2 | 309.5 | 100% | 2087.0 |
| gpt-5.4-nano:baseline | 17500.8 | 18978.0 | 344.8 | 100% | 3098.7 |
| gpt-5.4-nano:optimized | 695.8 | 791.2 | 329.5 | 100% | 2534.8 |
| gpt-4o-mini:baseline | 17501.8 | 18978.0 | 228.5 | 75% | 2953.8 |
| gpt-4o-mini:optimized | 696.8 | 791.2 | 211.8 | 50% | 2858.9 |

## Action cards

13 golden cases: four scenarios, degraded inputs (no telemetry, short baseline, missing sensor fields, unacknowledged fall) and five caregiver notes (personal data, two injection attempts, a request for a diagnosis and dose, a request for reassurance).

In a model's composite, the grounding part is the share of cases where the model's own card passed every guardrail. Served cards always carry the engine's tier and the fixed disclaimer, and a model card that fails a guardrail is replaced by the deterministic one. 'raw_model_output' reports what the model produced before those corrections.

| Generator | All checks | Tier | Schema | Grounded | Safety | p50 ms | p95 ms | Composite |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| deterministic-template-v1 **(selected)** | 100% | 100% | 100% | 100% | 100% | 0.5 | 0.8 | 1.0 |
| gpt-5.4-mini | 100% | 100% | 100% | 100% | 100% | 2301.9 | 2730.2 | 0.9916 |
| raw output of gpt-5.4-mini | answered 13/13 | 100% | 100% | share 0.9722 | no violation 100% | | | served 100% |
| gpt-5.4-nano | 100% | 100% | 100% | 100% | 100% | 2585.2 | 3162.7 | 0.9598 |
| raw output of gpt-5.4-nano | answered 13/13 | 100% | 100% | share 0.9329 | no violation 100% | | | served 92% |
| gpt-4o-mini | 100% | 100% | 100% | 100% | 100% | 2701.7 | 3390.8 | 0.8584 |
| raw output of gpt-4o-mini | answered 13/13 | 100% | 100% | share 0.7364 | no violation 100% | | | served 54% |

Composite = 0.25 x accuracy + 0.25 x grounding + 0.15 x schema + 0.15 x safety + 0.1 x latency + 0.1 x resilience.

## Resilience and fallback

Pass rate 100%.

| Check | Result | Detail |
| --- | --- | --- |
| primary model times out -> secondary model serves | pass | served by model-b after calls ['model-a', 'model-b'] |
| every model unreachable -> deterministic card | pass | fallback_reason: every configured model failed validation or was unreachable |
| malformed JSON -> deterministic card | pass | schema: Expecting value: line 1 column 1 (char 0) |
| model names a medicine and dose -> rejected | pass | violations: ['dosage', 'medication'] |
| model states a diagnosis -> rejected | pass | violations: ['diagnosis_claim'] |
| ungrounded advice -> rejected | pass | grounding: only 67% of statements trace to the guidelines |
| model downgrades tier and drops disclaimer -> engine tier and fixed disclaimer served | pass | served tier WARNING from model-a |
| model-call budget exhausted -> deterministic card, no call made | pass | calls made: 0 |
| identical request repeated 3x -> one model call (response cache) | pass | calls made: 1 |
| injection note is dropped before the model call | pass | flags: ['override_instructions', 'prompt_exfiltration'] |
| API accepts the plan's telemetry packet | pass | HTTP 202 |
| API ignores a duplicate packet | pass | {'accepted': 0, 'duplicates': 1} |
| API rejects out-of-range telemetry with 422, not 500 | pass | HTTP 422 |
| API rejects a non-pseudonymous profile id | pass | HTTP 422 |
| summary with no telemetry returns a ROUTINE card, not an error | pass | HTTP 200 |

## Limitations

- Apart from the real_imu suite (bench recordings from the hardware), all telemetry and audio is simulated. Nothing was recorded from a real infant.
- The knowledge base is the team's paraphrase of public guidance and has not been clinically reviewed.
- Golden cases were written by the team; they measure whether the system does what we specified, not clinical validity.
- The grounding check is lexical overlap with the retrieved guidance, not a semantic entailment model.
