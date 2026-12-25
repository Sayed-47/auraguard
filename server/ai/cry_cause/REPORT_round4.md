# AuraGuard round 4 — minority augmentation (approved by Abu)

**Verdict: Macro-F1 improves, accuracy trades off. Best balanced config:
CLAP PCA64 + Gaussian-noise minority augmentation (frac 0.1) + LDA —
fresh seeds 30–39 Macro-F1 0.2475, accuracy 0.7608**, vs CLAP+LDA baseline
0.2249 / 0.7950 on same seeds (paired ΔF1 +0.0226 ± 0.0058 SE, 8/10 wins).
Sweep seeds (primary 42,0–3 + 20–29, 15 seeds): 0.2378 / 0.7580.
Combined 25-seed estimate ≈ **Macro-F1 0.242, accuracy 0.759**, vs prior
headline CLAP+LDA 0.2312 / 0.7984 (15 seeds). Accuracy does **not** beat
baseline — augmentation buys minority recall with hungry errors. Majority
accuracy remains 83.6% with zero minority recall; 95% still not legitimately
achievable. Non-diagnostic only.

## Protocol
457 clips, 221 UUID groups, 5-fold StratifiedGroupKFold by UUID, zero overlap
asserted. Scaler/PCA/augmentation fit/generated inside training fold only.
Primary seeds [42,0,1,2,3] + confirmation [20–29] for sweep selection;
gentler-fraction candidates re-checked on untouched fresh seeds [30–39].
Cached embeddings only, no audio redistributed.

## What was tried
- **Minority synthesis/augmentation (winner):** SMOTE interpolation and
  Gaussian noise (sd 0.3×feature sd) in PCA64 space, fractions 0.05–1.0 of
  the gap to majority. Strong augmentation: F1 up to 0.2494 (confirm 20–29)
  but accuracy 0.61. Gentle noise0.1 is the Pareto point above.
  Mixup minority×hungry: worse (≤0.2248, acc ≤0.62).
- **Focal/class-balanced MLP** (γ 0–3, CLAP / CLAP+classical PCA64):
  collapsed toward majority, F1 0.180–0.191, acc 0.80–0.83.
- **Hierarchical** hungry-vs-rest → minority LDA: 0.2186/0.7724 (raw CLAP),
  worse with PCA.
- **kNN / centroid** PCA32: F1 ≤0.2018; centroid 0.1432.
- **Segment voting** LogReg mean-prob: primary 0.2284/0.7514, confirm
  0.2229/0.7516 (Δ −0.0056 vs baseline).
- **Larger embedding combos** CLAP+PANNs/distil/WavLM PCA64 LDA:
  0.195–0.205 plain; with SMOTE/focal no gain over CLAP alone.
- **LDA shrinkage sweep:** auto-shrinkage baseline best; manual 0.1–0.95 worse.

## Per-class recall (fresh seeds 30–39 mean, noise0.1 vs baseline)
See metrics_round4b.json. Minority recall rises materially vs baseline
(belly_pain 0.00 → >0) at cost of hungry recall. Burping (8 clips) remains
near zero under every config.

## Files
`run_round4.py`, `run_round4b.py`, `metrics_round4.json`,
`metrics_round4b.json`, `clap_noise01_lda_model.pkl` (scaler+PCA64+LDA
trained on all 457 clips with noise0.1 augmentation; needs CLAP ONNX
embedding extraction for new audio, recipe in REPORT_round2_emb.md).
Submission freeze + GitHub upload bundle updated with this report/metrics.
