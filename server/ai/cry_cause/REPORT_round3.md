# AuraGuard round 3 — honest grouped improvement attempts

**Verdict: no real improvement. The apparent primary-seed gains were seed
noise / winner's curse.** Every top config from the primary seeds scored
*below* the unchanged CLAP LDA baseline on fresh confirmation seeds.
Headline config stays CLAP ONNX int8 512f + LDA shrinkage; with 15 seeds
now evaluated its best estimate is **Macro-F1 0.2312, accuracy 0.7984**
(primary 5 seeds 0.2184/0.7965, fresh 10 seeds 0.2375/0.7993 — the
primary seed set was simply unlucky for the baseline).

## Protocol (leakage-free)
- 457 clips (hungry 382, discomfort 27, tired 24, belly_pain 16, burping 8),
  221 app-instance UUID groups. 5-fold StratifiedGroupKFold by UUID, zero
  group overlap asserted every fold (outer and inner).
- 143 fixed/predeclared configs in `run_round3.py`; no weights tuned on
  outer OOF. Scaler/PCA fit inside training fold only. Prior/threshold/
  meta-learner/calibration tuning used inner grouped 5-fold CV inside the
  outer training fold only.
- Primary seeds [42,0,1,2,3] (same as rounds 1–2). Because best-of-143 on
  those seeds is selection-biased, top-8 + both prior headlines were
  re-evaluated on **fresh confirmation seeds [10..19]**, never used for
  selection. Verdict rests on confirmation + paired per-seed diffs.
- Cached embeddings only (`allow_pickle=False`): CLAP 512f/full, distil-AST
  pool, PANNs, WavLM, classical 489 + segment features. No audio read or
  redistributed; `~/workspace/auraguard` clone untouched; no GitHub push.
- Baseline replication exact: CLAP LDA primary 0.2184/0.7965, seed42
  0.2191/0.7943. Prior ensemble seed42 replicated 0.2379/0.8053; its
  primary rep5 here is 0.2117/0.7777 (vs 0.2150/0.7799 reported round 1 —
  presumably a different repeated-seed set).

## Confirmation results (fresh seeds 10–19, paired vs CLAP LDA)
| Config | Primary rep5 F1/acc | Confirm F1±sd/acc | Combined 15-seed F1/acc | Paired ΔF1 vs CLAP (mean±SE, W-L) |
|---|---|---|---|---|
| **CLAP LDA [prior best]** | 0.2184/0.7965 | **0.2375±0.0229/0.7993** | **0.2312/0.7984** | — |
| blend[clap+classical]+prior-α (inner) | 0.2200/0.7103 | 0.2338±0.0177/0.7228 | 0.2292/0.7186 | −0.0037±0.0079, 6-4 |
| concat[clap+classical] PCA64 LDA sqrt-prior | 0.2211/0.7510 | 0.2332±0.0201/0.7624 | 0.2292/0.7586 | −0.0043±0.0057, 4-6 |
| concat[clap+classical] PCA64-whiten LogReg bal C1 | 0.2234/0.7252 | 0.2313±0.0198/0.7234 | 0.2287/0.7240 | −0.0062±0.0084, 5-5 |
| CLAP LDA sqrt-prior | 0.2252/0.7449 | 0.2308±0.0183/0.7499 | 0.2289/0.7482 | −0.0068±0.0044, 1-9 |
| CLAP + prior-α (inner-tuned) | 0.2300/0.7729 | 0.2298±0.0220/0.7700 | 0.2299/0.7710 | −0.0077±0.0065, 3-7 |
| classical+PANNs equal blend [prior ens] | 0.2117/0.7777 | 0.2232±0.0127/0.7807 | 0.2194/0.7797 | −0.0143±0.0084, 3-7 |
| segment LogReg bal C1, mean-prob | 0.2322/0.7786 | 0.2194±0.0194/0.7803 | 0.2236/0.7797 | −0.0182±0.0081, 2-8 |
| segment LogReg bal C10, mean-prob | 0.2213/0.7825 | 0.2175±0.0137/0.7864 | 0.2188/0.7851 | −0.0201±0.0079, 1-9 |
| blend equal[clap+seg] | 0.2216/0.8197 | 0.2171±0.0114/0.8168 | 0.2186/0.8178 | −0.0205±0.0064, 1-9 |

Closest challengers (prior-α blend, sqrt-prior concat) are within ~1 SE of
the baseline on confirmation but pay 4–8 points of accuracy; none beats it.
Segment-level training was the primary-seed winner (0.2322) and regressed
hardest on fresh seeds (0.2194) — textbook winner's curse.

## Per-class recall (confirmation-seed mean)
- CLAP LDA: hungry 0.945, discomfort 0.044, tired 0.113, belly_pain 0.000, burping 0.050.
- Best challenger blend+prior-α: hungry 0.844, discomfort 0.096, tired 0.212, belly_pain 0.000, burping 0.037.
- Minority recall remains near zero for belly_pain (16 clips) / burping
  (8 clips) under every config. Non-diagnostic only; no clinical claim.

## What was tried (primary rep5 Macro-F1, full table in metrics_round3.json)
- **Concat embeddings** (per-block PCA32/64/128, whitened variants, raw
  2-block): best concat[clap+classical] PCA64 LDA 0.2194/acc 0.8101;
  adding PANNs/distil/WavLM/segagg/clapfull never helped (≤0.2154).
  Raw 3/4-block LDA dropped: 12–23 s/fit. SVC/ExtraTrees/HGB collapsed to
  majority (0.1821); QDA rank-deficient at these dims.
- **Fixed-weight blends** (equal/geometric, 28 combos): best
  equal[clap+seg] 0.2216/0.8197 primary, 0.2171 confirmation. Most
  multi-model blends collapse toward hungry (LDA probs are peaked).
- **Class-prior adjustment**: LDA sqrt-prior and inner-tuned prior-α were
  the strongest ideas (primary 0.2252 / 0.2300) but still below baseline
  on fresh seeds. Uniform prior: 0.2109, accuracy 0.5926. Per-class
  coordinate ascent (inner): 0.2137. Class-weight exponent α∈{0.25,0.5,0.75}: ≤0.1995.
- **Inner-CV stacking/calibration**: meta-LogReg/LDA on inner OOF log-probs
  0.141–0.187; calibration-as-meta collapsed to majority 0.1821. Honest
  stacking still does not generalize (cf. round 2 nested blend 0.2005).
- **Segment/TTA**: segment-level LogReg mean-prob primary winner, fresh-seed
  regression above; seg-aggregate features ≤0.2138.

## Files
- `run_round3.py` (fresh code, resumable OOF cache in `cache_oof/`),
  `metrics_round3.json` (all 143 configs + confirmation + paired diffs),
  `oof_round3_primary.npz`, `run_round3.log` (+ partial-run logs).
- **No new best-model pkl saved**: no config improved on confirmation
  seeds, so the round-2 CLAP LDA headline stands. Summary appended to
  `../REPORT.md` round 3 section by this agent.
- 95% accuracy remains not legitimately achievable; majority accuracy is
  83.6% with zero minority recall, best honest Macro-F1 ≈0.23.
