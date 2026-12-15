# AIBC portal answers

Paste these in place of the current draft. They match the repository as of the docs update that corrected the stale counts. The Congress form itself is not in this repository, so this file does not submit anything.

Do not paste [`docs/specs/ENTERPRISE_AI_PLAN.md`](../specs/ENTERPRISE_AI_PLAN.md) into the portal. That file is a plan. Its vector-database section is not what the server runs.

## Delete these claims

Remove every mention of `sqlite-vec`, `sentence-transformers`, `all-MiniLM-L6-v2`, `FAISS`, `SQLite FTS5`, and `Ollama` / `llama3.2`. None of those are in the server or the evaluation runner.

Retrieval at runtime is lexical BM25 in `server/care/kb.py`: variable-size chunks, contextual headers, and a section graph. The committed report ([`evals/latest_eval_report.md`](../../evals/latest_eval_report.md), commit `45f04f6`) selects `graph` (hit@1 1.00, hit@3 1.00, MRR 1.00, 32 chunks, 207.6 mean tokens on 25 questions). That same report measured `dense:text-embedding-3-small` at hit@1 0.92 and did not select it. The running server does not call an embeddings API unless `AURAGUARD_EMBED_MODEL` is set for an eval.

## Two AI paths

Edge alarms do not call a hosted model. The AI baby sketch (`firmware/esp32_baby_unit_ai`) ships softmax weights (58 motion values, 38 cry values) and can veto a fall candidate; it still targets the older receiver path. The v2.0 sketches that are flashed (`firmware/esp32_baby_unit_v2`, `firmware/esp32_room_unit_v2`) use the threshold rules (2.6 g impact, mic peak-to-peak) and the messages `OK`, `FALL`, and `CRY`. Those two sketches are not one firmware image.

ChronicCare (`server/care/`) is separate. It keeps a baseline, scores anomaly with the selected z-score 3.5 configuration, fuses an explainable tier, retrieves guidelines, and writes an action card. The tier and the disclaimer are fixed by code. The default card is `deterministic-template-v1`. A hosted model is used only when `AURAGUARD_LLM_API_KEY` and `AURAGUARD_LLM_MODELS` are set. The Heroku app has neither, so the live demo does not call a model. The committed report compared `gpt-5.4-mini` (composite 0.9916), `gpt-5.4-nano`, and `gpt-4o-mini` against the deterministic card and left the deterministic card as the selected default.

## Numbers to use

Quote the committed report, not a later quick run. From that report:

- Risk fusion: tier accuracy 97.3% over 37 cases, critical recall 100%, 0 false criticals.
- Token stage `optimized`: estimated prompt tokens 791.2, 95.8% below the 18,978 baseline, served-bullet retention 100%. Provider-reported prompt tokens for `gpt-5.4-mini` were 17,500.8 at baseline and 695.8 on the optimized prompt.
- Resilience table: 15 checks, all pass.

Tests in the tree now: 210 Python tests (`python -m unittest discover -s server -p "test_*.py"`, 2 skipped without a serial port) and 15 Node contract tests (`node server/test_receiver_ui.cjs`). The Node file uses `python3` when `python` is missing. A separate C++ file checks detector timing. Do not add that C++ file on top of 210 + 15 and present the sum as the unit-test count.

MCP server: 12 tools in `server/mcp_server.py`. Eleven are read-only (`get_baby_status`, `list_events`, `get_history`, `export_events_csv`, `get_ai_insights`, `search_auraguard_docs`, `ask_auraguard`, `get_risk_summary`, `get_action_card`, `get_24h_report`, `get_eval_summary`). `acknowledge_alerts` stays off unless `AURAGUARD_MCP_PERMISSIONS=full`.

Live pages: [demo](https://auraguard-bd-7339a372adc4.herokuapp.com/) and [docs](https://auraguard-bd-7339a372adc4.herokuapp.com/docs). The demo is labelled simulation. Motion is the bench recording. Sound is synthetic. Signal strength is scripted.

## Blank form fields

- IDE: Cursor.
- Prompt library: one entry, title `Caregiver action card`, body from `server/care/prompts/card_v1.txt`. It requires JSON, forbids a diagnosis, a medicine, and a dose, and requires `severity_tier` to equal the engine tier. Delete every `Untitled Prompt` row. There is no second prompt named "Multi-Modal Distress Event Deduplication" in the repo.
- MCP servers used during the build: remove the blank Heroku MCP row. This project does not call a Heroku MCP server. Deployment is `git push heroku main` to the `auraguard-bd` app.

## Say these limits in the form

- Cry-versus-noise is trained on the simulator. There is no cry-cause model.
- Planned next milestone (Roadmap A6): not trained and not running. The selected public audio is Donate a Cry (`donateacry_corpus`, Kaggle `warcoder/infant-cry-audio-corpus`, upstream `gveres/donateacry-corpus`, ODbL 1.0 / DbCL 1.0). The publisher lists 457 clips in 5 classes: hungry 382, discomfort 27, tired 24, belly_pain 16, burping 8. Filenames encode `<app_instance_uuid>-<timestamp>-<version>-<gender>-<age>-<reason>`. The planned split is `StratifiedGroupKFold` on that app-instance UUID so one install is not in two folds. The UUID is an install id, not a verified infant id, and the splitter is not built. The feature table `bhoomikavalani/donateacrycorpusfeaturesdataset` is only an optional tabular check. Raw audio stays the training set. Baselines to implement next, with none of their scores used as ours: Ozcan and Gungor (2025) MFCC plus ANN; a Log-Mel 2D-CNN from the public Kaggle notebook; Hammoud et al. (2024) 20 MFCCs, ZCR, RMS, and Random Forest ([PMC10882089](https://pmc.ncbi.nlm.nih.gov/articles/PMC10882089/)).
- Planned Stage 1 noise set (Roadmap A3): ESC-50 domestic non-cry clips (CC BY-NC 3.0), later paired with downsampled Donate a Cry cries. Not downloaded and not trained. ESC-50's crying-baby class stays out of the negative set. The shipped cry model remains the simulator-trained one.
- Sirithepmontree, Katchamat, and Nuampa (2026), *Science Progress* 109(1) ([PMC12804663](https://pmc.ncbi.nlm.nih.gov/articles/PMC12804663/)), state the graded cry hypothesis. That is why a future cause label would be non-diagnostic caregiver support. The review asks later work to combine cry audio with physiological signals. AuraGuard's existing alarm already combines the binary cry flag with IMU motion and BLE proximity. That alarm path is not a cry-cause model, and the review did not evaluate it.
- The bench file has 10 short recordings and no labelled fall times, so hardware fall recall is not a number in the report.
- The knowledge base has not had a clinical review.
- `language: bn` keeps the card in English and says the Bangla text is not in the verified corpus. Dashboard chrome in `dist/i18n.js` is translated. Clinical Bangla is not.
- Notices do not go to push, SMS, or WhatsApp. They stay off unless `NOTIFICATIONS_ENABLED` is true, and they POST somewhere only when `NOTIFICATIONS_WEBHOOK_URL` is set.
- SQLite on Heroku resets when the dyno restarts.
- Grounding is lexical overlap plus a negation check, not a neural entailment model.
- Model calls that do run still happen inside the HTTP request.
