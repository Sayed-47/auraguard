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

Current totals: **128 Python tests** (gateway, AI classifiers, wander, MCP
tools, vision pipeline, grounded assistant) and **12 Node contract tests**,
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
