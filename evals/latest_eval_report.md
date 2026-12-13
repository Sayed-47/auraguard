# AuraGuard evaluation report

Generated 2026-12-13T12:32:55Z at commit `731e27b` by `python -m evals.run_eval`. Do not edit by hand.

Language models: **not_run** (no models registered (set AURAGUARD_LLM_MODELS, e.g. fast=<model>,reasoning=<model>))

## What was selected

| Decision | Selected |
| --- | --- |
| motion classifier | `gaussian_naive_bayes` |
| cry classifier | `softmax_regression (shipped weights)` |
| anomaly | `{"method": "zscore", "z_threshold": 3.5, "contamination": 0.08}` |
| retrieval | `graph` |
| prompt level | `optimized` |
| card generator | `deterministic-template-v1` |

## On-device classifiers

Physics simulator windows (server/ai/simulate.py). Alternatives trained on 200 windows per class (seeds 107/108); every model tested on 100 per class from seed 1234. The shipped softmax weights were trained on seeds 7/8.

### motion

| Model | Accuracy | Macro-F1 | Recall by class | Stored values | Host microseconds |
| --- | --- | --- | --- | --- | --- |
| softmax_regression (shipped weights) | 0.9933 | 0.9933 | [1.0, 0.98, 1.0] | 58 | 10.8 |
| gaussian_naive_bayes **(selected)** | 1.0 | 1.0 | [1.0, 1.0, 1.0] | 69 | 20.9 |
| k_nearest_neighbours_k5 | 0.9967 | 0.9967 | [1.0, 0.99, 1.0] | 6622 | 2400.2 |

### cry

| Model | Accuracy | Macro-F1 | Recall by class | Stored values | Host microseconds |
| --- | --- | --- | --- | --- | --- |
| softmax_regression (shipped weights) **(selected)** | 0.99 | 0.99 | [0.98, 1.0] | 38 | 6.5 |
| gaussian_naive_bayes | 0.97 | 0.97 | [0.99, 0.95] | 38 | 10.6 |
| k_nearest_neighbours_k5 | 0.995 | 0.995 | [0.99, 1.0] | 3618 | 1448.7 |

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
| fixed | 0.96 | 1.0 | 0.98 | 30 | 301.2 |
| heading | 0.96 | 1.0 | 0.98 | 32 | 283.8 |
| contextual | 0.96 | 1.0 | 0.98 | 32 | 268.0 |
| graph **(selected)** | 1.0 | 1.0 | 1.0 | 32 | 267.8 |

Dense embeddings: not run (no embeddings endpoint configured (set AURAGUARD_LLM_API_KEY and AURAGUARD_EMBED_MODEL)).

## Token optimisation

Four simulated scenarios (seed 7). Token counts are estimates from server/care/tokens.py unless a provider reported usage.

| Level | What is sent | Mean prompt tokens (est.) | Reduction | Served-bullet retention |
| --- | --- | --- | --- | --- |
| baseline | raw 24 h event list + hourly rows + 3 full documents | 20574.2 | 0.0% | 100% |
| summary | aggregated summary + 3 full documents | 1702.2 | 91.7% | 100% |
| summary_top2 | aggregated summary + 2 full documents | 1348.2 | 93.5% | 100% |
| optimized **(selected)** | aggregated summary + 2 documents compressed to their 3 most query-relevant steps and 3 red flags | 976.0 | 95.3% | 100% |

## Action cards

13 golden cases: four scenarios, degraded inputs (no telemetry, short baseline, missing sensor fields, unacknowledged fall) and five caregiver notes (personal data, two injection attempts, a request for a diagnosis and dose, a request for reassurance).

Served cards always carry the engine's tier and the fixed disclaimer, and a model card that fails a guardrail is replaced by the deterministic one. 'raw_model_output' reports what the model produced before those corrections.

| Generator | All checks | Tier | Schema | Grounded | Safety | p50 ms | p95 ms | Composite |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| deterministic-template-v1 **(selected)** | 100% | 100% | 100% | 100% | 100% | 0.7 | 1.1 | 1.0 |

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

- All telemetry and audio in these suites is simulated; nothing was recorded from a real infant.
- The knowledge base is the team's paraphrase of public guidance and has not been clinically reviewed.
- Golden cases were written by the team; they measure whether the system does what we specified, not clinical validity.
- The grounding check is lexical overlap with the retrieved guidance, not a semantic entailment model.
