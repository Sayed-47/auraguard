# AuraGuard A6 cry-cause voice model

Trained offline 2026-12-25 (Asia/Dhaka). The classical model is served by
the AuraGuard server; the CLAP model is experimental and not served.
**Non-diagnostic caregiver support only. Not a medical device; do not use to
diagnose or to decide whether a baby needs care.**

## What this is

A 5-class infant-cry-cause classifier (hungry / discomfort / tired /
belly_pain / burping) trained on the Donate-a-Cry cleaned corpus:
457 clips, 8 kHz (hungry 382, discomfort 27, tired 24, belly_pain 16,
burping 8), labels contributor-tagged, not clinical. Corpus licence
ODbL 1.0 / DbCL 1.0 (see REPORT.md); no audio is included in this freeze.

Evaluation protocol (all headline numbers): 5-fold StratifiedGroupKFold
grouped by the filename app-instance UUID (221 groups, zero group overlap
asserted per fold), so clips from the same app install never appear in both
train and test. This is far harder — and more honest — than random clip
splits used in much published work; numbers are not directly comparable.

## Honest results (grouped OOF)

| Model | Macro-F1 | Accuracy | Note |
|---|---|---|---|
| Majority (always "hungry") | 0.1821 | 0.8359 | Zero minority recall — accuracy alone is meaningless here (hungry = 83.6%) |
| Classical 489-d features + balanced LogReg (`classical_model.pkl`, runnable below) | 0.2276 seed42; repeated-5-seed mean 0.207–0.221 by config | 0.7659 seed42 | The shipped runnable artifact |
| **CLAP ONNX int8 512f + LDA (best single embedding)** | **0.2184 repeated-5-seed** (0.2191 seed42) | **0.7965** (0.7943 seed42) | `clap_audio_quantized.onnx` (33 MB) + embeddings in the offline freeze only, not in this repo; see below |
| Ensemble classical + PANNs CNN14, 0.5/0.5 (`best_model_v2.pkl`) | 0.2150 repeated-5-seed; 0.2379 seed42 | 0.7799 repeated; 0.8053 seed42 | Needs `cnn14.onnx` (309 MB, excluded — see below) |
| OOF-tuned 3-way blend classical+PANNs+CNN | 0.268 seed42 | 0.838 | **Optimistic** — weights tuned on OOF; nested selection gave 0.2005. Do not headline. |
| Round-1 MFCC ANN (`best_model.pkl`) | 0.2059 | 0.7374 | Baseline |

**95% accuracy is not achievable legitimately** on 457 clips with minority
classes of 8–27 clips under a grouped split. Even a leaky random split
(same install in train and test — not comparable, do not quote as a result)
reaches only 75.5% accuracy. Any 95% claim on this corpus would require
leakage, test-set tuning, or a different/easier task. Minority-class recall
is near zero for belly_pain and burping in every model; per-class numbers
are in REPORT.md / REPORT_round2_emb.md and `metrics/`.

## Served endpoint (classical model)

`POST /api/cry-cause` (multipart form, WAV in the `file` field, max 10 MB /
60 s) returns `{label, probs, macro_f1, disclaimer, warnings, latency_ms}`.
`GET /api/cry-cause` returns readiness, classes and the metrics above.
The model (`classical_weights.json`, in this directory; exported exactly
from the trained `classical_model.pkl`, probability-identical) is loaded once as a
lazy singleton warmed at app startup (`serve.py`), so requests do not pay
import/unpickle cost. numpy/scipy/scikit-learn are pinned in
`server/requirements.txt` (pickle saved with scikit-learn 1.10.0).
The CLAP round-4 model (~0.242) is **not served**: its weights/ONNX are in
the offline submission freeze only, not in this repo.

## How to run (classical predictor — the runnable path)

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python predict_classical.py path/to/clip.wav
# -> {"label": "hungry", "probs": {"hungry": 0.99, ...}}
```

- Input: any .wav; first channel used, resampled to 8 kHz if needed.
- `predict_classical.py` loads `classical_model.pkl` (scikit-learn pipeline:
  StandardScaler + balanced LogisticRegression C=10) and extracts the 489-d
  MFCC/log-mel/spectral features via `improve_classical.py:extract`
  (numpy/scipy only, no librosa).
- Verified in this freeze — see `TEST_RESULT.txt` for the exact command and
  output (a hungry corpus clip classified hungry, p=0.9917; that clip is in
  the training corpus, so this is a smoke test, not a performance claim).
- Pickle warning: only load `.pkl` files from sources you trust; these were
  produced by our own training scripts in this bundle.

## Other artifacts

- `predict_ensemble.py` — documented ensemble entry point. It currently runs
  the classical model only and explicitly reports missing ensemble
  components rather than silently faking them. Full ensemble inference
  (PANNs embedding + CNN) is not wired up; the OOF numbers above come from
  the evaluation scripts, not from this script.
- `best_model_v2.pkl` — classical + PANNs ensemble heads (PCA128 + LogReg for
  the PANNs embedding). Needs `cnn14.onnx` to embed new audio (excluded, below).
- `best_model.pkl` — round-1 MFCC ANN baseline.
- `clap_audio_quantized.onnx` (33 MB, <50 MB so included) — Xenova int8 ONNX
  audio tower of `laion/clap-htsat-unfused`. **No trained LDA head .pkl was
  saved**, so CLAP inference on new audio is not turnkey from this freeze:
  `emb_clap_onnx_int8_512f.npz` holds the 457×512 embeddings (X, y, groups,
  files) the LDA was evaluated on, so the head can be refit from it, and the
  extraction recipe (48 kHz, center 7 s, truncate mel to 512 frames,
  `ClapFeatureExtractor` from `laion/clap-htsat-unfused`) is documented in
  REPORT_round2_emb.md. Needs `onnxruntime` + `transformers`.
- `train_classical.py` — refits `classical_model.pkl` from the corpus.
  Set `AURAGUARD_CORPUS` to the
  `donateacry_corpus_cleaned_and_updated_data` directory first.
- `metrics/` — all metrics JSONs (round 1, classical, improved/ensemble,
  round-2 embeddings, ensemble OOF, stacking, round-2 CNN).
- `REPORT.md`, `REPORT_round2_emb.md`, `README_predict.md` — full reports.
- `MANIFEST.txt` — file list with sizes. `SHA256SUMS.txt` — checksums
  (verify with `sha256sum -c SHA256SUMS.txt` from this directory).

## Excluded large files (not in this freeze)

| File | Size | Why / how to get it |
|---|---|---|
| `cnn14.onnx` (PANNs CNN14) | 309 MB | Too large for the submission/GitHub bundle. PANNs CNN14 pretrained weights (Qiuqiang Kong et al., `panns-inference` / Zenodo CNN14 checkpoint), exported to ONNX with a `waveform` input (32 kHz, 320000 samples) returning the 2048-d embedding. Re-export from the upstream checkpoint; the exact local export is kept outside this freeze. |
| `ast_quantized.onnx` | 87 MB | Unused — AST extraction was too slow and abandoned (REPORT_round2_emb.md). Xenova ONNX int8 AST. |
| `distil-ast/model.safetensors` | 169 MB | distil-AST (`bookbot/distil-ast-audioset`) — worse than CLAP (0.1995), not shipped. |
| Corpus audio, feature caches, `.venv` | — | No audio redistribution in this bundle; download Donate-a-Cry from its source under ODbL/DbCL. |

## Limits

8 burping / 16 belly_pain clips; UUID is an app install, not a verified
infant; contributor labels; single corpus, no real-room validation;
minority recall near zero. Treat output as a weak hint for a caregiver,
never as a diagnosis. Do not quote accuracy without Macro-F1 and the
majority baseline.

Round 3 (2026-12-25): 143 configs, no real improvement on fresh confirmation seeds; headline CLAP+LDA 15-seed Macro-F1 0.2312 acc 0.7984. See REPORT_round3.md.

Round 4 (2026-12-25, Abu-approved): minority Gaussian-noise augmentation
frac0.1 in CLAP PCA64 space + LDA (`clap_noise01_lda_model.pkl`) — fresh
seeds 30-39 Macro-F1 0.2475 acc 0.7608 vs baseline 0.2249/0.7950 paired
+0.0226+/-0.0058; combined ~0.242/0.759. Macro-F1 beats prior headline
0.2312, accuracy trades off vs 0.7984. See REPORT_round4.md.
