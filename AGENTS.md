# AuraGuard: notes for coding agents

## Verify

```bash
python -m unittest discover -s server -p "test_*.py"   # run from the repo root; about 30 s
node server/test_receiver_ui.cjs                        # dashboard contract tests
python -m evals.run_eval --quick --no-write             # fast eval smoke run (about 1 min)
python -m evals.run_eval                                # regenerate the committed report (about 2 min)
```

## Rules of this repository

- Do not state that something is built, measured or hardware-verified unless it is. Planned work is labelled as planned (`docs/CHRONICCARE.md`, "What is not built").
- Never hand-edit `evals/latest_eval_report.*`; regenerate them. `server/test_care.py` checks that runtime defaults (`care/kb.py`, `care/anomaly.py`) match the report, so after changing either, rerun the eval and commit the new report.
- No API keys in the repository. Model endpoints are configured through `AURAGUARD_LLM_*` environment variables only.
- `server/` modules are imported both as `server.x` and with `server/` on `sys.path`; keep the `try: from .x ... except ImportError: from x ...` pattern, and relative imports inside `server/care/`.
- New files that the project zip must contain go into `PROJECT_FILES` in `server/app.py`.
- The v2.0 sketches in `firmware/esp32_*_v2/` are copies of section 7 of `docs/specs/MASTER_SPEC_V2.md`; change both together.

## Future work

`docs/ROADMAP.md` lists what is implemented and has one self-contained task card per improvement (AI, RAG, orchestration). Do one card per branch and follow its "done when".

## Simulation mode

`python server/app.py --simulate` (or `AURAGUARD_SIMULATE=1`) replays `data/recordings/imu_bench_50hz.csv` through `server/ai/replay.py` and `server/sim.py`. It must stay visibly labelled: the `simulation` object in snapshots, the dashboard bar, and the marker on event details. Never make a simulated fall scripted; falls come from the replayed fall logic.

## Deploy

Heroku app `auraguard-bd` (git remote `heroku`), `Procfile` runs `uvicorn server.app:app`. The hosted filesystem is ephemeral. The `Procfile` enables simulation mode. Model access on Heroku needs config vars `AURAGUARD_LLM_API_KEY` and `AURAGUARD_LLM_MODELS`; the Heroku CLI is at `C:\Program Files\heroku\bin`.
