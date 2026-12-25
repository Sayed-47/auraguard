# AuraGuard A6 cry-cause voice model — results

Dataset: Donate a Cry cleaned corpus (457 wav, 8kHz), ODbL 1.0 / DbCL 1.0. Labels contributor-tagged, not clinical. Non-diagnostic caregiver support only.

Counts: {'hungry': 382, 'discomfort': 27, 'tired': 24, 'belly_pain': 16, 'burping': 8}; app-instance groups: 221.

Protocol: 5-fold StratifiedGroupKFold grouped by filename app-instance UUID (zero group overlap asserted per fold), augmentation (gain/shift/noise) inside training fold only, class-weighted, Macro-F1 + per-class recall. CPU-trained on VM; no Vultr GPU needed (tiny dataset, thesis boxes busy, 3rd box fee-limit blocked).

| Model | Macro-F1 (OOF) | Accuracy |
|---|---|---|
| rf | 0.1821 | 0.8359 |
| ann | 0.2059 | 0.7374 |
| cnn | 0.1649 | 0.5952 |

Majority-class (always hungry) Macro-F1: 0.1821. Accuracy is misleading: hungry is 83.6%.

## Best: ann (Macro-F1 0.2059)

Per-class recall: {"hungry": 0.872, "discomfort": 0.074, "tired": 0.083, "belly_pain": 0.0, "burping": 0.0}

Confusion matrix (rows=true ['hungry', 'discomfort', 'tired', 'belly_pain', 'burping']):
```
[[333  18  14   8   9]
 [ 24   2   0   1   0]
 [ 18   3   2   1   0]
 [ 11   2   2   0   1]
 [  7   0   1   0   0]]
```

## Split proof
```
[
 {
  "fold": 0,
  "train": 366,
  "test": 91,
  "group_overlap": 0,
  "test_counts": {
   "hungry": 77,
   "discomfort": 6,
   "tired": 5,
   "belly_pain": 2,
   "burping": 1
  }
 },
 {
  "fold": 1,
  "train": 366,
  "test": 91,
  "group_overlap": 0,
  "test_counts": {
   "hungry": 76,
   "discomfort": 5,
   "tired": 5,
   "belly_pain": 3,
   "burping": 2
  }
 },
 {
  "fold": 2,
  "train": 366,
  "test": 91,
  "group_overlap": 0,
  "test_counts": {
   "hungry": 77,
   "discomfort": 6,
   "tired": 5,
   "belly_pain": 1,
   "burping": 2
  }
 },
 {
  "fold": 3,
  "train": 363,
  "test": 94,
  "group_overlap": 0,
  "test_counts": {
   "hungry": 76,
   "discomfort": 5,
   "tired": 4,
   "belly_pain": 8,
   "burping": 1
  }
 },
 {
  "fold": 4,
  "train": 367,
  "test": 90,
  "group_overlap": 0,
  "test_counts": {
   "hungry": 76,
   "discomfort": 5,
   "tired": 5,
   "belly_pain": 2,
   "burping": 2
  }
 }
]
```

Baselines: RF = 20 MFCC mean/std + ZCR + RMS (Hammoud et al. style); ANN = MFCC MLP 128-64 (Ozcan & Gungor style, 8kHz native not 16kHz); CNN = log-Mel 40x64 raw float32 2D CNN (no PNG).
Limits: 8 burping / 16 belly_pain clips; UUID is app install not verified infant; contributor labels; single corpus, no real-room validation. Do not claim clinical accuracy.
Extra checks (same grouped folds): rich-feature RF/ExtraTrees and SVC collapsed to majority (Macro-F1 0.1821); logistic 0.1587; 5-seed ANN ensemble 0.1935. Single ANN remains best. Grouped-by-install split is far harder than random clip splits in much published work — do not compare directly.

## Improvement round (2026-12-25, grouped protocol unchanged)
- Classical rich features (489-d MFCC/log-mel/spectral) + balanced LogReg: seed42 Macro-F1 0.2276, nested selection 0.2277, repeated-5-seed mean 0.207-0.221 depending config.
- Frozen PANNs CNN14 embeddings + PCA128 + LogReg: Macro-F1 0.2035. WavLM frozen: 0.185. AST attempted, too slow on VM CPU, abandoned.
- **Ensemble classical + PANNs (0.5/0.5): seed42 Macro-F1 0.2379, accuracy 0.8053; repeated 5 seeds Macro-F1 mean 0.2150, accuracy mean 0.7799.** Saved as best_model_v2.pkl.
- Merged classes (grouped): binary hungry-vs-rest Macro-F1 0.547 acc 0.722; 3-class Macro-F1 0.346 acc 0.737.
- Leaky random split (NOT comparable, same install in train+test): Macro-F1 0.288, accuracy 0.755.
- **95% accuracy verdict: not achievable legitimately** on 457 clips with minority classes of 8-27 under grouped split; even the leaky split reaches only 75.5% accuracy. Majority-class accuracy is 83.6% with zero minority recall.

## Round 2 (2026-12-25)
- CLAP ONNX int8 512f + LDA: seed42 Macro-F1 0.2191 acc 0.7943, repeated5 0.2184/0.7965 — beats PANNs (0.2035), best single embedding, ~0.4s/clip. distil-AST 0.1995. AST base/BEATs too slow/no small model, abandoned documented.
- Augmented segment CNN (mixup/SpecAugment/TTA): Macro-F1 0.1806 acc 0.8228, hungry-only (minority recall 0).
- Stacking all OOF: OOF-tuned blend classical0.30+panns0.25+cnn0.45 Macro-F1 0.268 acc 0.838 (OPTIMISTIC, weights tuned on OOF); nested blend selection 0.2005 acc 0.797 — weight tuning does not generalize. Headline remains ensemble repeated-seed Macro-F1 0.215 acc 0.780; CLAP repeated 0.218/0.797 is comparable single model.
- Runnable artifact: round2_artifact/predict_classical.py tested; predict_ensemble.py documented with classical fallback.
- 95% still not legitimately achievable.

## Round 3 (2026-12-25)
- 143 fixed configs (concat embeddings PCA/raw, fixed-weight blends, segment-level/TTA, class-prior/sqrt-prior, inner-CV prior-α/per-class/stacking/calibration), grouped protocol unchanged, primary seeds [42,0,1,2,3] + fresh confirmation seeds [10..19] for top-8 + prior headlines. Details: `round3/REPORT_round3.md`, `round3/metrics_round3.json`.
- Primary-seed apparent winners (segment LogReg 0.2322, CLAP+inner prior-α 0.2300, CLAP LDA sqrt-prior 0.2252 vs CLAP LDA 0.2184) **did not confirm**: on fresh seeds CLAP LDA scored 0.2375±0.0229/acc 0.7993, above every challenger (best 0.2338). Gains were seed noise/winner's curse.
- Headline unchanged: CLAP ONNX int8 512f + LDA; 15-seed estimate Macro-F1 0.2312, accuracy 0.7984. No new best-model pkl (nothing improved). Minority recall still near zero (belly_pain 0.0). 95% still not legitimately achievable.

## Round 4 (2026-12-25)
Minority augmentation wins Macro-F1: CLAP PCA64 + noise0.1 + LDA fresh
seeds30-39 0.2475/0.7608 vs baseline 0.2249/0.7950. See round4/REPORT_round4.md.
