# AuraGuard round2 track B — faster AST/CLAP/BEATs embeddings

Corpus: `corpus_src/donateacry_corpus_cleaned_and_updated_data`, 457 wav 8kHz
(hungry 382, discomfort 27, tired 24, belly_pain 16, burping 8), 221 app-instance UUID groups.
Protocol unchanged: 5-fold StratifiedGroupKFold by UUID, zero group overlap asserted,
OOF Macro-F1/accuracy, seed42 + repeated seeds [42,0,1,2,3] for the chosen config.
Deps: existing `.venv` already had sklearn 1.10 / torch 2.16+cpu / transformers 5.27 /
onnxruntime 1.32 (system python lacks sklearn — use `.venv/bin/python`).
Note: VM CPU was heavily contended by a parallel CNN training job during extraction;
timings below are under contention, so uncontended would be faster.

## Speed trials (457-clip estimates from 16–32 clip benches)
| Candidate | Trick | s/clip | 457 est | Verdict |
|---|---|---|---|---|
| CLAP HTSAT (laion/clap-htsat-unfused) | Xenova ONNX int8 audio tower, batch8 | 0.42 | ~3.2 min | ✅ extracted (actual 357s for 2 variants) |
| AST base MIT | Xenova ONNX int8, fixed 1024f, logits only | 4.42 | ~33.6 min | ❌ >30min timebox, abandoned |
| AST base MIT torch fp32 (prior round) | batch16 1024f | ~13 | ~100 min | ❌ (prior) |
| distil-AST bookbot/distil-ast-audioset (6 layers, 43.7M) | center 5.12s, mel truncated 512f, pos-embed bilinear interp, fp32 | 2.31 | ~17.6 min | ✅ extracted (actual 1040s) |
| distil-AST 256f fp32 | as above, 2.56s | 1.18 | ~9 min | benched only |
| distil-AST torch dynamic int8 | quantize_dynamic Linear | 0.39–0.85 | 3–6.5 min | ❌ cos vs fp32 pooler = 0.42–0.43, embeddings destroyed |
| BEATs | — | — | — | ❌ no ONNX/small/transformers BEATs on HF; only ~90M ViT fairseq checkpoints, AST-class cost + custom code, would breach timebox |

Key tricks that worked: ONNX int8 audio-only tower for CLAP (skip text tower),
mel-frame truncation (CLAP ONNX has dynamic time axis; AST needs pos-embed interpolation
since transformers ASTFeatureExtractor ignores max_length and AST has fixed pos embeddings),
center-crop, batch 8–16, partial-embedding cache saved every batch.

## Results (grouped OOF; best config per embedding selected on seed42, repeated = same config, 5 seeds)
| Embedding | Dim | Best config | seed42 Macro-F1 | seed42 acc | rep5 Macro-F1 | rep5 acc |
|---|---|---|---|---|---|---|
| **CLAP ONNX int8, 512 frames (~5.1s center)** | 512 | LDA shrinkage | **0.2191** | 0.7943 | **0.2184** | 0.7965 |
| CLAP ONNX int8, full 1001f repeatpad | 512 | LogReg bal C1 | 0.2010 | 0.7024 | 0.1937 | 0.6976 |
| distil-AST 512f pooler | 768 | LDA shrinkage | 0.1995 | 0.7965 | 0.1932 | 0.7851 |
| distil-AST 512f pool+mean concat | 1536 | PCA64+LogReg bal C0.1 | 0.1993 | 0.6630 | 0.1823 | 0.6184 |
| distil-AST 512f mean | 768 | PCA32+LogReg bal C1 | 0.2199 | 0.4945 | 0.1842 | 0.4565 (unstable, ignore) |
| PANNs CNN14 (reference, re-evaluated same sweep) | 2048 | PCA128+LogReg bal C1 | 0.2035 | 0.6893 | 0.2032 | 0.6858 |
| Majority baseline | — | — | 0.1821 | 0.8359 | — | — |

**CLAP truncated beats PANNs**: 0.2191/0.2184 rep vs 0.2035/0.2032, and much higher
accuracy (0.79 vs 0.69). Truncation helped CLAP a lot (512f ≫ full repeatpad 1001f).
CLAP-512 LDA per-class recall (seed42): hungry 0.940, discomfort 0.037, tired 0.125,
belly_pain 0.0, burping 0.0 — still near-zero minority recall; non-diagnostic only.

## Probability ensembles with existing OOF (seed42, `metrics_ensemble_oof.json`)
- classical489 0.5 + PANNs 0.5 (prior best): 0.2379 / acc 0.8053 — still best overall.
- CLAP512 0.7 + classical 0.3: 0.2271 / 0.8162; CLAP 0.7 + PANNs 0.3: 0.2226 / 0.8053.
- CLAP+PANNs+classical equal: 0.2087 / 0.8293. CLAP does not improve the prior ensemble.
- Concat CLAP+PANNs: PCA64+LogReg C0.1 seed42 0.2214/0.6149, rep5 0.2038/0.5764;
  PCA128+LDA seed42 0.1787/0.7987, rep5 0.2008/0.8039 — no gain over CLAP alone.

## Files
- `emb_clap_onnx_int8_512f.npz`, `emb_clap_onnx_int8_full.npz` (X 457×512, y, groups, files)
- `emb_distil_ast_512f.npz` (X pool+mean 457×1536, X_pool, X_mean, y, groups, files)
- `metrics_round2.json` (full sweep), `metrics_ensemble_oof.json`, `oof_round2.npz`
- Scripts: `common.py`, `bench_onnx.py`, `bench_distil_local.py`, `extract_clap.py`,
  `extract_distil_ast.py`, `evaluate.py`, `ensemble_oof.py`; models in `models/`
  (clap_audio_quantized.onnx 33MB, ast_quantized.onnx 87MB unused, distil-ast/ 169MB).

## Recommendation
Use CLAP ONNX int8 512f + LDA as the embedding model (fast: ~0.4s/clip CPU, 33MB model,
beats PANNs on both Macro-F1 and accuracy under grouped split). Keep classical+PANNs
ensemble if max seed42 Macro-F1 is the goal. Do not spend more time on AST/BEATs on this VM.
