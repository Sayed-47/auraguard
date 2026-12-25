#!/usr/bin/env python3
"""AuraGuard cry-cause, classical track (fresh implementation).

Protocol: 5-fold StratifiedGroupKFold by UUID (first 36 chars of filename),
zero group overlap asserted per fold. All scaling / feature selection /
oversampling (via class/sample weights) happens inside train folds only.
Reports OOF Macro-F1, accuracy, per-class recall for every config.
Prior/threshold tuning and model selection are also done with NESTED inner
grouped CV (inner folds drawn from outer-train only) for a legitimate
estimate; any OOF-tuned number is explicitly labelled optimistic.
No librosa/torch: MFCC/mel/spectral/pitch implemented with numpy/scipy.
"""
import os, glob, json, warnings, itertools
import numpy as np
from scipy.io import wavfile
from scipy.fft import dct
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.ensemble import (RandomForestClassifier, ExtraTreesClassifier,
                              HistGradientBoostingClassifier)
from sklearn.neural_network import MLPClassifier
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.metrics import f1_score, accuracy_score, recall_score, confusion_matrix
from joblib import Parallel, delayed

warnings.filterwarnings("ignore")
rng_global = np.random.default_rng(42)
BASE = os.path.expanduser("~/workspace/auraguard-voice/corpus_src/donateacry_corpus_cleaned_and_updated_data")
OUT = os.path.expanduser("~/workspace/auraguard-voice/metrics_classical.json")
CACHE = os.path.expanduser("~/workspace/auraguard-voice/features_classical_cache.npz")
CLASSES = ["hungry", "discomfort", "tired", "belly_pain", "burping"]
SR = 8000

# ---------------- feature extraction (numpy/scipy only) ----------------
def mel_filterbank(nfilt=40, nfft=512, sr=SR, lo=50, hi=4000):
    def hz2mel(h): return 2595 * np.log10(1 + h / 700.0)
    def mel2hz(m): return 700 * (10 ** (m / 2595.0) - 1)
    pts = mel2hz(np.linspace(hz2mel(lo), hz2mel(hi), nfilt + 2))
    bins = np.floor((nfft + 1) * pts / sr).astype(int)
    fb = np.zeros((nfilt, nfft // 2 + 1))
    for j in range(nfilt):
        a, b, c = bins[j], bins[j + 1], bins[j + 2]
        for k in range(a, b):
            if b > a: fb[j, k] = (k - a) / (b - a)
        for k in range(b, c):
            if c > b: fb[j, k] = (c - k) / (c - b)
    return fb

FB = mel_filterbank()
FREQS = np.fft.rfftfreq(512, 1 / SR)

def frame_signal(x, win=200, hop=80):
    if len(x) < win:
        x = np.pad(x, (0, win - len(x)))
    n = 1 + (len(x) - win) // hop
    idx = np.arange(win)[None, :] + hop * np.arange(n)[:, None]
    return x[idx]

def stats(a, axis=0):
    """mean,std,p10,p50,p90 along axis -> stacked last dim"""
    return np.concatenate([a.mean(axis, keepdims=True), a.std(axis, keepdims=True),
                           np.percentile(a, [10, 50, 90], axis=axis)], axis=axis)

def pitch_track(frames):
    """Autocorrelation F0 per frame, search 120-900 Hz (cry range)."""
    lo, hi = int(SR / 900), int(SR / 120)  # lag 8..66
    f0 = np.zeros(len(frames)); strength = np.zeros(len(frames))
    fr = frames - frames.mean(1, keepdims=True)
    for i, f in enumerate(fr):
        ac = np.correlate(f, f, "full")[len(f) - 1:]
        if ac[0] <= 1e-12:
            continue
        seg = ac[lo:hi + 1] / ac[0]
        k = int(np.argmax(seg))
        strength[i] = seg[k]
        # parabolic interpolation
        lag = lo + k
        if 0 < k < len(seg) - 1:
            d = 0.5 * (seg[k - 1] - seg[k + 1]) / (seg[k - 1] - 2 * seg[k] + seg[k + 1] + 1e-12)
            lag = lag + d
        f0[i] = SR / lag
    return f0, strength

def extract(x):
    """x: float waveform in [-1,1] at 8kHz -> 1-D feature vector."""
    dur = len(x) / SR
    # gentle high-pass via pre-emphasis copy for spectral feats; keep raw for RMS
    xe = np.append(x[0], x[1:] - 0.97 * x[:-1])
    frames = frame_signal(xe) * np.hanning(200)
    spec = np.fft.rfft(frames, n=512, axis=1)
    power = (np.abs(spec) ** 2) / 512.0
    mag = np.abs(spec)
    mel = power @ FB.T
    logmel = np.log(mel + 1e-10)
    mfcc = dct(logmel, type=2, axis=1, norm="ortho")[:, :20]
    d1 = np.gradient(mfcc, axis=0)
    d2 = np.gradient(d1, axis=0)
    feats = []
    for a in (mfcc, d1, d2):
        feats.append(stats(a).ravel())                    # 20*5 each
    feats.append(np.concatenate([logmel.mean(0), logmel.std(0)]))  # 80
    # spectral descriptors per frame
    pnorm = power / (power.sum(1, keepdims=True) + 1e-12)
    centroid = pnorm @ FREQS
    bandwidth = np.sqrt(pnorm @ (FREQS ** 2) - centroid ** 2 + 1e-9)
    cum = np.cumsum(pnorm, axis=1)
    rolloff = FREQS[np.argmax(cum >= 0.85, axis=1)]
    flatness = np.exp(np.log(power + 1e-12).mean(1)) / (power.mean(1) + 1e-12)
    flux = np.zeros(len(frames)); flux[1:] = np.sqrt(((mag[1:] - mag[:-1]) ** 2).sum(1))
    # band energy ratios
    bands = [(0, 300), (300, 600), (600, 1000), (1000, 1500), (1500, 2500), (2500, 4000)]
    band_ratio = np.stack([pnorm[:, (FREQS >= a) & (FREQS < b)].sum(1) for a, b in bands], 1)
    for a in (centroid, bandwidth, rolloff, flatness, flux):
        feats.append(stats(a[:, None]).ravel())
    feats.append(stats(band_ratio).ravel())
    # chroma-ish: fold magnitude into 12 pitch classes (fundamental range only)
    chroma = np.zeros((len(frames), 12))
    valid = (FREQS >= 100) & (FREQS <= 2000)
    pc = np.round(12 * np.log2(FREQS[valid] / 440.0)).astype(int) % 12
    for c in range(12):
        chroma[:, c] = mag[:, valid][:, pc == c].sum(1)
    chroma /= (chroma.sum(1, keepdims=True) + 1e-12)
    feats.append(np.concatenate([chroma.mean(0), chroma.std(0)]))
    # time-domain on raw frames
    raw_frames = frame_signal(x)
    rms = np.sqrt((raw_frames ** 2).mean(1) + 1e-12)
    loge = np.log(rms + 1e-9)
    zcr = (np.abs(np.diff(np.sign(raw_frames), axis=1)) > 0).mean(1)
    for a in (rms, loge, zcr):
        feats.append(stats(a[:, None]).ravel())
    # pitch (every 2nd frame for speed)
    f0, strength = pitch_track(raw_frames[::2])
    voiced = strength > 0.35
    f0v = f0[voiced] if voiced.sum() >= 3 else f0
    lf0 = np.log(f0v + 1e-6)
    feats.append(np.array([lf0.mean(), lf0.std(), np.percentile(lf0, 10),
                           np.percentile(lf0, 50), np.percentile(lf0, 90),
                           voiced.mean(), strength.mean(), strength.std(),
                           np.abs(np.diff(lf0)).mean() if len(lf0) > 1 else 0.0]))
    # envelope / activity structure
    thr = np.percentile(rms, 30) + 0.3 * (np.percentile(rms, 95) - np.percentile(rms, 30))
    active = rms > thr
    # number of active runs (cry bursts), mean run length
    runs = int(np.sum(np.diff(np.concatenate([[0], active.view(np.int8), [0]])) == 1))
    feats.append(np.array([dur, active.mean(), runs, active.sum() / max(runs, 1),
                           np.abs(np.diff(loge)).mean(), loge.max() - loge.min()]))
    return np.concatenate(feats).astype(np.float64)

def load_all():
    files, y, groups, meta = [], [], [], []
    for ci, cls in enumerate(CLASSES):
        for f in sorted(glob.glob(os.path.join(BASE, cls, "*.wav"))):
            name = os.path.basename(f)
            parts = name[:-4].split("-")
            # <uuid 5 parts>-<ts>-<ver>-<gender>-<age>-<reason>
            gender = 1.0 if parts[-3] == "m" else 0.0
            try: age = float(parts[-2])
            except ValueError: age = 26.0
            files.append(f); y.append(ci); groups.append(name[:36].lower())
            meta.append([age, np.log1p(age), gender,
                         1.0 if age <= 4 else 0.0, 1.0 if age == 26 else 0.0,
                         1.0 if age == 48 else 0.0, 1.0 if age >= 72 else 0.0])
    return files, np.array(y), np.array(groups), np.array(meta)

def build_features(files):
    if os.path.exists(CACHE):
        z = np.load(CACHE, allow_pickle=True)
        if list(z["files"]) == files:
            return z["Xclip"], z["Xseg"], z["seg_clip"]
    def one(f):
        sr, x = wavfile.read(f)
        assert sr == SR, (f, sr)
        if x.ndim > 1: x = x[:, 0]
        x = x.astype(np.float64) / 32768.0
        clip = extract(x)
        # 2s windows, 1s hop -> segment features (duration feat ~const, harmless)
        segs = []
        W, H = 2 * SR, SR
        starts = list(range(0, max(len(x) - W, 0) + 1, H)) or [0]
        for s in starts:
            segs.append(extract(x[s:s + W]))
        return clip, np.stack(segs)
    res = Parallel(n_jobs=-1)(delayed(one)(f) for f in files)
    Xclip = np.stack([r[0] for r in res])
    Xseg = np.concatenate([r[1] for r in res])
    seg_clip = np.concatenate([np.full(len(r[1]), i) for i, r in enumerate(res)])
    np.savez_compressed(CACHE, files=np.array(files), Xclip=Xclip, Xseg=Xseg, seg_clip=seg_clip)
    return Xclip, Xseg, seg_clip

# ---------------- modelling ----------------
def make_model(name, seed=0):
    if name == "logreg_bal":
        return Pipeline([("sc", StandardScaler()),
                         ("m", LogisticRegression(C=1.0, class_weight="balanced",
                                                  max_iter=3000))])
    if name == "logreg_bal_k150":
        return Pipeline([("sc", StandardScaler()), ("k", SelectKBest(score_func=f_classif, k=150)),
                         ("m", LogisticRegression(C=1.0, class_weight="balanced",
                                                  max_iter=3000))])
    if name == "logreg_none":
        return Pipeline([("sc", StandardScaler()),
                         ("m", LogisticRegression(C=1.0, max_iter=3000))])
    if name == "logreg_C0.1_bal":
        return Pipeline([("sc", StandardScaler()),
                         ("m", LogisticRegression(C=0.1, class_weight="balanced",
                                                  max_iter=3000))])
    if name == "logreg_C10_bal":
        return Pipeline([("sc", StandardScaler()),
                         ("m", LogisticRegression(C=10.0, class_weight="balanced",
                                                  max_iter=3000))])
    if name == "logreg_C3_bal":
        return Pipeline([("sc", StandardScaler()),
                         ("m", LogisticRegression(C=3.0, class_weight="balanced", max_iter=3000))])
    if name == "logreg_C30_bal":
        return Pipeline([("sc", StandardScaler()),
                         ("m", LogisticRegression(C=30.0, class_weight="balanced", max_iter=3000))])
    if name == "logreg_C10_none":
        return Pipeline([("sc", StandardScaler()),
                         ("m", LogisticRegression(C=10.0, max_iter=3000))])
    if name == "logreg_C100_bal":
        return Pipeline([("sc", StandardScaler()),
                         ("m", LogisticRegression(C=100.0, class_weight="balanced", max_iter=3000))])
    if name == "svc_bal":
        return Pipeline([("sc", StandardScaler()),
                         ("m", SVC(C=3.0, gamma="scale", class_weight="balanced",
                                   probability=True, random_state=seed))])
    if name == "svc_bal_k150":
        return Pipeline([("sc", StandardScaler()), ("k", SelectKBest(score_func=f_classif, k=150)),
                         ("m", SVC(C=3.0, gamma="scale", class_weight="balanced",
                                   probability=True, random_state=seed))])
    if name == "svc_C1_bal":
        return Pipeline([("sc", StandardScaler()),
                         ("m", SVC(C=1.0, gamma="scale", class_weight="balanced",
                                   probability=True, random_state=seed))])
    if name == "svc_none":
        return Pipeline([("sc", StandardScaler()),
                         ("m", SVC(C=3.0, gamma="scale", probability=True, random_state=seed))])
    if name == "rf_bal":
        return RandomForestClassifier(400, class_weight="balanced_subsample",
                                      min_samples_leaf=2, n_jobs=-1, random_state=seed)
    if name == "rf_none":
        return RandomForestClassifier(400, min_samples_leaf=2, n_jobs=-1, random_state=seed)
    if name == "et_bal":
        return ExtraTreesClassifier(400, class_weight="balanced", min_samples_leaf=2, max_features="sqrt",
                                    n_jobs=-1, random_state=seed)
    if name == "et_none":
        return ExtraTreesClassifier(400, min_samples_leaf=2, max_features="sqrt", n_jobs=-1, random_state=seed)
    if name == "et_bal_leaf1":
        return ExtraTreesClassifier(400, class_weight="balanced", min_samples_leaf=1, max_features="sqrt",
                                    n_jobs=-1, random_state=seed)
    if name == "histgb_bal":
        return Pipeline([("k", SelectKBest(score_func=f_classif, k=150)),
                         ("m", HistGradientBoostingClassifier(
                             max_iter=250, learning_rate=0.06, max_leaf_nodes=15,
                             l2_regularization=1.0, class_weight="balanced",
                             random_state=seed))])
    if name == "histgb_none":
        return Pipeline([("k", SelectKBest(score_func=f_classif, k=150)),
                         ("m", HistGradientBoostingClassifier(
                             max_iter=250, learning_rate=0.06, max_leaf_nodes=15,
                             l2_regularization=1.0, random_state=seed))])
    if name == "mlp_bal":  # balanced via sample_weight at fit time (handled by caller flag)
        return Pipeline([("sc", StandardScaler()), ("k", SelectKBest(score_func=f_classif, k=200)),
                         ("m", MLPClassifier((96,), alpha=1.0, max_iter=300, random_state=seed))])
    if name == "mlp_none":
        return Pipeline([("sc", StandardScaler()), ("k", SelectKBest(score_func=f_classif, k=200)),
                         ("m", MLPClassifier((96,), alpha=1.0, max_iter=300, random_state=seed))])
    if name == "lda_shrink":
        return Pipeline([("sc", StandardScaler()),
                         ("m", LinearDiscriminantAnalysis(solver="lsqr", shrinkage="auto"))])
    raise ValueError(name)

NEEDS_SW = {"mlp_bal", "histgb_bal"}  # histgb also accepts class_weight; sw unused there

def class_weights(ytr, power=1.0):
    cnt = np.bincount(ytr, minlength=len(CLASSES)).astype(float)
    w = (len(ytr) / (len(CLASSES) * np.maximum(cnt, 1))) ** power
    return w

def fit_predict(name, Xtr, ytr, Xte, seed=0, sw_power=None):
    """Ensemble names joined by '+': average predicted probabilities."""
    if "+" in name:
        ps = [fit_predict(n, Xtr, ytr, Xte, seed=seed + i, sw_power=sw_power)
              for i, n in enumerate(name.split("+"))]
        return np.mean(ps, axis=0)
    model = make_model(name, seed)
    if name == "mlp_bal" or sw_power is not None:
        w = class_weights(ytr, 1.0 if sw_power is None else sw_power)
        sw = w[ytr]
        try:
            model.fit(Xtr, ytr, m__sample_weight=sw)
        except Exception:
            model.fit(Xtr, ytr, sample_weight=sw)
    else:
        model.fit(Xtr, ytr)
    p = np.zeros((len(Xte), len(CLASSES)))
    proba = model.predict_proba(Xte)
    for j, c in enumerate(model.classes_):
        p[:, c] = proba[:, j]
    return p

def oof_probs(name, X, y, groups, n_splits=5, seed=42, sw_power=None,
              Xseg=None, seg_clip=None, seg_agg="mean"):
    cv = StratifiedGroupKFold(n_splits, shuffle=True, random_state=seed)
    P = np.zeros((len(y), len(CLASSES)))
    for fold, (tr, te) in enumerate(cv.split(X, y, groups)):
        assert len(set(groups[tr]) & set(groups[te])) == 0, "group leakage!"
        if Xseg is not None:
            seg_tr_mask = np.isin(seg_clip, tr)
            # remap clip idx -> position not needed; segment labels from clip labels
            yseg_tr = y[seg_clip[seg_tr_mask]]
            # balanced sample weight per segment class (train only)
            w = class_weights(yseg_tr, 1.0)
            model = make_model(name, seed + fold) if "+" not in name else None
            if model is None:
                ps = []
                for i, n in enumerate(name.split("+")):
                    ps.append(seg_predict(n, Xseg, seg_clip, y, tr, te, seed + fold * 7 + i))
                P[te] = np.mean(ps, axis=0)
            else:
                P[te] = seg_predict(name, Xseg, seg_clip, y, tr, te, seed + fold, agg=seg_agg)
        else:
            P[te] = fit_predict(name, X[tr], y[tr], X[te], seed=seed + fold, sw_power=sw_power)
    return P

def seg_predict(name, Xseg, seg_clip, y, tr_clips, te_clips, seed, agg="mean"):
    tr_mask = np.isin(seg_clip, tr_clips)
    yseg = y[seg_clip[tr_mask]]
    model = make_model(name, seed)
    # oversample minority segments via sample weights (train-fold only)
    w = class_weights(yseg, 1.0)[yseg]
    # trees/logreg/svc accept sample_weight (pipeline: last step name 'm' if pipeline)
    try:
        if isinstance(model, Pipeline):
            model.fit(Xseg[tr_mask], yseg, m__sample_weight=w)
        else:
            model.fit(Xseg[tr_mask], yseg, sample_weight=w)
    except TypeError:
        model.fit(Xseg[tr_mask], yseg)
    out = np.zeros((len(te_clips), len(CLASSES)))
    for i, c in enumerate(te_clips):
        m = seg_clip == c
        p = np.zeros((m.sum(), len(CLASSES)))
        proba = model.predict_proba(Xseg[m])
        for j, cl in enumerate(model.classes_):
            p[:, cl] = proba[:, j]
        if agg == "mean":
            out[i] = p.mean(0)
        elif agg == "trimmean":
            out[i] = np.sort(p, axis=0)[1:-1].mean(0) if len(p) > 2 else p.mean(0)
        elif agg == "max":
            out[i] = p.max(0)
        out[i] /= out[i].sum()
    return out

def metrics(y, P, weights=None):
    pred = np.argmax(P * (weights if weights is not None else 1.0), axis=1)
    return {
        "macro_f1": round(float(f1_score(y, pred, average="macro", zero_division=0)), 4),
        "accuracy": round(float(accuracy_score(y, pred)), 4),
        "per_class_recall": {CLASSES[i]: round(float(r), 4) for i, r in
                             enumerate(recall_score(y, pred, average=None,
                                                    labels=range(len(CLASSES)), zero_division=0))},
        "confusion": confusion_matrix(y, pred, labels=range(len(CLASSES))).tolist(),
    }

def tune_weights(y, P, iters=60):
    """Coordinate ascent on class multipliers maximising Macro-F1 (inner data only)."""
    w = np.ones(len(CLASSES))
    best = f1_score(y, np.argmax(P * w, 1), average="macro", zero_division=0)
    grid = np.exp(np.linspace(-2.2, 2.2, 45))
    for _ in range(iters):
        improved = False
        for c in range(len(CLASSES)):
            for g in grid:
                w2 = w.copy(); w2[c] = g
                s = f1_score(y, np.argmax(P * w2, 1), average="macro", zero_division=0)
                if s > best + 1e-9:
                    best, w, improved = s, w2, True
        if not improved:
            break
    return w, float(best)

def nested_eval(candidates, X, y, groups, meta_mode="none", Xmeta=None, seed=42):
    """Outer 5-fold; inner 4-fold grouped CV on outer-train picks candidate
    and class-multiplier weights. Returns (P_plain, P_prior_tuned, chosen, weights).
    Legitimate nested estimate: nothing from outer-test is used for choices."""
    outer = StratifiedGroupKFold(5, shuffle=True, random_state=seed)
    P = np.zeros((len(y), len(CLASSES))); Pw = np.zeros_like(P)
    chosen = []; fold_weights = []
    Xfull = X if meta_mode == "none" else np.hstack([X, Xmeta])
    for fold, (tr, te) in enumerate(outer.split(Xfull, y, groups)):
        assert len(set(groups[tr]) & set(groups[te])) == 0
        inner_scores, inner_P = {}, {}
        for cand in candidates:
            Pi = oof_probs(cand, Xfull[tr], y[tr], groups[tr], n_splits=4, seed=seed + fold)
            inner_P[cand] = Pi
            inner_scores[cand] = f1_score(y[tr], np.argmax(Pi, 1), average="macro", zero_division=0)
        best_cand = max(inner_scores, key=inner_scores.get)
        chosen.append(best_cand)
        w, _ = tune_weights(y[tr], inner_P[best_cand])
        fold_weights.append(w.tolist())
        p_te = fit_predict(best_cand, Xfull[tr], y[tr], Xfull[te], seed=seed + fold)
        P[te] = p_te; Pw[te] = p_te * w
    return P, Pw, chosen, fold_weights

def aug_oof(X, y, groups, mode="noise", sigma=0.2, target=150, C=1.0, seed=42):
    """Train-fold-only augmentation in scaled feature space + LogReg.
    mode=noise: oversample minority with Gaussian-noise copies.
    mode=smote: interpolate minority samples toward same-class neighbours."""
    cv = StratifiedGroupKFold(5, shuffle=True, random_state=seed)
    P = np.zeros((len(y), len(CLASSES)))
    rng = np.random.default_rng(seed)
    for tr, te in cv.split(X, y, groups):
        assert len(set(groups[tr]) & set(groups[te])) == 0
        sc = StandardScaler().fit(X[tr])
        Xtr, ytr = sc.transform(X[tr]), y[tr]
        Xa, ya = [Xtr], [ytr]
        for c in range(len(CLASSES)):
            Xc = Xtr[ytr == c]
            need = max(0, target - len(Xc))
            if need == 0 or len(Xc) == 0:
                continue
            idx = rng.integers(0, len(Xc), need)
            if mode == "noise":
                Xa.append(Xc[idx] + rng.normal(0, sigma, (need, X.shape[1])))
            else:  # smote
                jdx = rng.integers(0, len(Xc), need)
                lam = rng.random((need, 1))
                Xa.append(Xc[idx] + lam * (Xc[jdx] - Xc[idx]))
            ya.append(np.full(need, c))
        clf = LogisticRegression(C=C, max_iter=3000)
        clf.fit(np.vstack(Xa), np.concatenate(ya))
        P[te] = clf.predict_proba(sc.transform(X[te]))
    return P

def main():
    files, y, groups, meta = load_all()
    print(f"n={len(y)} counts={np.bincount(y)} groups={len(set(groups))}", flush=True)
    X, Xseg, seg_clip = build_features(files)
    print(f"clip feats {X.shape}, seg feats {Xseg.shape} ({len(Xseg)/len(y):.1f}/clip)", flush=True)
    X = np.nan_to_num(X); Xseg = np.nan_to_num(Xseg)
    results = {"protocol": "5-fold StratifiedGroupKFold by uuid, seed42, OOF",
               "n": int(len(y)), "class_counts": {CLASSES[i]: int(c) for i, c in enumerate(np.bincount(y))},
               "n_groups": int(len(set(groups))), "feature_dim": int(X.shape[1]),
               "baseline_ann_macro_f1": 0.2059, "majority_macro_f1": 0.182,
               "configs": {}}
    # majority reference
    Pmaj = np.zeros((len(y), len(CLASSES))); Pmaj[:, 0] = 1
    results["configs"]["majority"] = metrics(y, Pmaj)

    clip_models = ["logreg_bal", "logreg_bal_k150", "logreg_none", "logreg_C0.1_bal",
                   "logreg_C3_bal", "logreg_C10_bal", "logreg_C30_bal", "logreg_C10_none",
                   "svc_bal", "svc_bal_k150", "rf_bal", "et_bal",
                   "histgb_bal", "mlp_bal", "mlp_none", "lda_shrink"]
    oof = {}
    for name in clip_models:
        P = oof_probs(name, X, y, groups)
        oof[name] = P
        results["configs"][name] = metrics(y, P)
        print(name, results["configs"][name]["macro_f1"], results["configs"][name]["accuracy"], flush=True)

    # sqrt-balanced sample weighting for a few (softer than full balanced)
    for name in ["logreg_none"]:
        P = oof_probs(name, X, y, groups, sw_power=0.5)
        key = name + "_sqrtbal_sw"
        oof[key] = P; results["configs"][key] = metrics(y, P)
        print(key, results["configs"][key]["macro_f1"], flush=True)

    for pw in (0.75, 1.25, 1.5):
        P = oof_probs("logreg_none", X, y, groups, sw_power=pw)
        key = f"logreg_none_sw{pw}"
        oof[key] = P; results["configs"][key] = metrics(y, P)
        print(key, results["configs"][key]["macro_f1"], flush=True)
    # feature subsets (layout: mfcc/d/d2 stats 0:300, logmel 300:380, rest 380:489)
    subsets = {"mfcc300": np.arange(300), "mfcc_logmel380": np.arange(380),
               "no_logmel": np.r_[0:300, 380:489],
               "compact": np.r_[0:40, 100:140, 200:240, 300:340, 380:489]}
    for sname, cols in subsets.items():
        P = oof_probs("logreg_C10_bal", X[:, cols], y, groups)
        key = "logreg_C10_bal_" + sname
        oof[key] = P; results["configs"][key] = metrics(y, P)
        print(key, results["configs"][key]["macro_f1"], flush=True)
    # train-fold-only augmentation / oversampling
    for mode, kw in [("noise", {"sigma": 0.1}), ("noise", {"sigma": 0.3}),
                     ("smote", {}), ("noise", {"sigma": 0.2, "target": 300})]:
        P = aug_oof(X, y, groups, mode=mode, **kw)
        key = f"aug_{mode}_" + "_".join(f"{k}{v}" for k, v in kw.items())
        oof[key] = P; results["configs"][key] = metrics(y, P)
        print(key, results["configs"][key]["macro_f1"], flush=True)

    # metadata ablation on representative models
    Xm = np.hstack([X, meta])
    for name in ["logreg_bal", "logreg_C10_bal", "et_bal"]:
        P = oof_probs(name, Xm, y, groups)
        key = name + "+meta"
        oof[key] = P; results["configs"][key] = metrics(y, P)
        print(key, results["configs"][key]["macro_f1"], flush=True)
    # metadata only (sanity: how much do age/gender alone carry?)
    P = oof_probs("logreg_bal", meta, y, groups)
    results["configs"]["meta_only_logreg_bal"] = metrics(y, P)
    print("meta_only", results["configs"]["meta_only_logreg_bal"]["macro_f1"], flush=True)

    # seed-averaged MLP / ET (variance reduction, same protocol)
    for name in ["mlp_bal"]:
        Ps = [oof_probs(name, X, y, groups, seed=s) for s in (1, 2, 3)]
        # NOTE: different seeds also reshuffle folds; averaging OOF probs across
        # fold assignments is still leakage-free (each pred from unseen group).
        P = np.mean(Ps, axis=0); key = name + "_seedavg3"
        oof[key] = P; results["configs"][key] = metrics(y, P)
        print(key, results["configs"][key]["macro_f1"], flush=True)

    # ensembles: probability averaging of OOF (each member OOF, so legit;
    # member choice by OOF = mild selection, nested eval below is the clean one)
    ranked = sorted([k for k in oof if "+meta" not in k],
                    key=lambda k: -results["configs"][k]["macro_f1"])
    print("ranked:", [(k, results["configs"][k]["macro_f1"]) for k in ranked[:10]], flush=True)
    ens_sets = {
        "ens_top3_oof": ranked[:3],
        "ens_top5_oof": ranked[:5],
        "ens_diverse": ["et_bal", "svc_bal", "logreg_bal", "mlp_bal"],
        "ens_et_svc_logreg": ["et_bal", "svc_bal", "logreg_bal"],
        "ens_et_svc": ["et_bal", "svc_bal"],
    }
    for key, members in ens_sets.items():
        members = [m for m in members if m in oof]
        P = np.mean([oof[m] for m in members], axis=0)
        oof[key] = P
        results["configs"][key] = {**metrics(y, P), "members": members}
        print(key, members, results["configs"][key]["macro_f1"], flush=True)

    geo_members = ["logreg_C10_bal", "logreg_bal", "mlp_bal", "logreg_none", "logreg_C0.1_bal"]
    P = np.exp(np.mean([np.log(oof[m] + 1e-12) for m in geo_members], axis=0))
    oof["ens_top5_geomean"] = P
    results["configs"]["ens_top5_geomean"] = {**metrics(y, P), "members": geo_members}
    print("ens_top5_geomean", results["configs"]["ens_top5_geomean"]["macro_f1"], flush=True)

    # segment-window training with clip aggregation
    for name in ["et_bal", "logreg_bal", "svc_bal"]:
        P = oof_probs(name, X, y, groups, Xseg=Xseg, seg_clip=seg_clip)
        key = "seg2s_" + name
        oof[key] = P; results["configs"][key] = metrics(y, P)
        print(key, results["configs"][key]["macro_f1"], flush=True)
    # segment + clip ensemble of best seg with best clip ensemble
    seg_keys = [k for k in oof if k.startswith("seg2s_")]
    best_seg = max(seg_keys, key=lambda k: results["configs"][k]["macro_f1"])
    for key, members in [("ens_seg+clip", [best_seg, "ens_top5_oof"]),
                         ("ens_seg_top2", sorted(seg_keys, key=lambda k: -results["configs"][k]["macro_f1"])[:2])]:
        P = np.mean([oof[m] for m in members], axis=0)
        oof[key] = P; results["configs"][key] = {**metrics(y, P), "members": members}
        print(key, members, results["configs"][key]["macro_f1"], flush=True)

    # prior/weight tuning: OPTIMISTIC if tuned on OOF (labelled), legit via nested below
    best_key = max(oof, key=lambda k: results["configs"][k]["macro_f1"])
    w_oof, _ = tune_weights(y, oof[best_key])
    results["oof_tuned_OPTIMISTIC"] = {"base": best_key, "weights": w_oof.tolist(),
                                       **metrics(y, oof[best_key], w_oof)}
    print("OOF-tuned (OPTIMISTIC)", best_key, w_oof,
          results["oof_tuned_OPTIMISTIC"]["macro_f1"], flush=True)

    # ---- nested (legitimate) evaluations ----
    ens5 = "logreg_C10_bal+logreg_bal+mlp_bal+logreg_none+logreg_C0.1_bal"
    candidates = ["et_bal", "logreg_bal", "logreg_C10_bal", "svc_bal", "mlp_bal",
                  "et_bal+svc_bal+logreg_bal", ens5]
    P, Pw, chosen, fw = nested_eval(candidates, X, y, groups)
    results["nested_model_selection"] = {**metrics(y, P), "chosen_per_fold": chosen}
    results["nested_model_selection+prior_tuning"] = {
        **metrics(y, Pw), "chosen_per_fold": chosen, "fold_weights": fw}
    print("nested_model_selection", results["nested_model_selection"]["macro_f1"], chosen, flush=True)
    print("nested+prior", results["nested_model_selection+prior_tuning"]["macro_f1"], flush=True)
    # fixed ensemble, prior tuned inner only
    P, Pw, chosen, fw = nested_eval([ens5], X, y, groups)
    results["nested_fixed_ens5"] = {**metrics(y, P), "chosen_per_fold": chosen}
    results["nested_fixed_ens5+prior_tuning"] = {
        **metrics(y, Pw), "chosen_per_fold": chosen, "fold_weights": fw}
    print("nested_fixed_ens5", results["nested_fixed_ens5"]["macro_f1"],
          "prior", results["nested_fixed_ens5+prior_tuning"]["macro_f1"], flush=True)
    # nested with metadata (ablation, legit): fixed ens5 + meta
    P, Pw, chosen, fw = nested_eval([ens5], X, y, groups, meta_mode="meta", Xmeta=meta)
    results["nested_fixed_ens5+meta"] = {**metrics(y, P), "chosen_per_fold": chosen}
    results["nested_fixed_ens5+prior_tuning+meta"] = {
        **metrics(y, Pw), "chosen_per_fold": chosen, "fold_weights": fw}
    print("nested_ens5+meta", results["nested_fixed_ens5+meta"]["macro_f1"],
          "prior", results["nested_fixed_ens5+prior_tuning+meta"]["macro_f1"], flush=True)
    # per-model nested prior tuning for tree/svc (argmax was all-hungry)
    for cand in ["et_bal", "svc_bal"]:
        P, Pw, chosen, fw = nested_eval([cand], X, y, groups)
        results[f"nested_{cand}+prior_tuning"] = {
            **metrics(y, Pw), "fold_weights": fw}
        print(f"nested_{cand}+prior", results[f"nested_{cand}+prior_tuning"]["macro_f1"], flush=True)

    # repeated outer seeds (fold reshuffle) for stability of headline configs
    for label, cand in [("logreg_C10_bal", "logreg_C10_bal"), ("ens5", ens5)]:
        rep = []
        for sd in (42, 7, 123, 2024, 555):
            P = oof_probs(cand, X, y, groups, seed=sd)
            rep.append(metrics(y, P)["macro_f1"])
        results[f"{label}_repeated_seeds_macro_f1"] = {
            "seeds": [42, 7, 123, 2024, 555], "macro_f1": rep,
            "mean": round(float(np.mean(rep)), 4), "std": round(float(np.std(rep)), 4)}
        print(label, "repeated", rep, flush=True)

    with open(OUT, "w") as f:
        json.dump(results, f, indent=2)
    print("wrote", OUT)

def phase3():
    """380-feature (MFCC+delta+delta2 stats + log-mel stats) focus.
    Loads metrics_classical.json, adds phase3 keys, writes back."""
    files, y, groups, meta = load_all()
    X, Xseg, seg_clip = build_features(files)
    X = np.nan_to_num(X); Xseg = np.nan_to_num(Xseg)
    X380 = X[:, :380]
    with open(OUT) as f:
        results = json.load(f)
    cfg = results.setdefault("configs", {})
    oof = {}
    def run(key, P):
        oof[key] = P; cfg[key] = metrics(y, P)
        print(key, cfg[key]["macro_f1"], cfg[key]["accuracy"], flush=True)
    for name in ["logreg_bal", "logreg_C3_bal", "logreg_C10_bal", "logreg_C30_bal",
                 "logreg_C100_bal", "mlp_bal", "svc_bal_k150", "et_bal", "lda_shrink"]:
        run(f"{name}_380", oof_probs(name, X380, y, groups))
    run("logreg_none_sw0.75_380", oof_probs("logreg_none", X380, y, groups, sw_power=0.75))
    subsets = {"logmel80": np.arange(300, 380),
               "mfcc_meanstd_logmel": np.r_[0:40, 100:140, 200:240, 300:380],
               "380+band": np.r_[0:380, 405:435],
               "380+pitch": np.r_[0:380, 474:483],
               "380+chroma": np.r_[0:380, 435:459],
               "380+energy": np.r_[0:380, 459:489]}
    for sname, cols in subsets.items():
        run("logreg_C10_bal_" + sname, oof_probs("logreg_C10_bal", X[:, cols], y, groups))
    run("aug_noise_sigma0.3_380", aug_oof(X380, y, groups, mode="noise", sigma=0.3))
    ens380 = "logreg_C10_bal+logreg_C30_bal+mlp_bal"
    run("ens380_logreg10_logreg30_mlp", oof_probs(ens380, X380, y, groups))
    run("ens380_logreg_only", oof_probs("logreg_C10_bal+logreg_C30_bal+logreg_bal", X380, y, groups))
    # segment model on 380
    run("seg2s_logreg_bal_380", oof_probs("logreg_bal", X380, y, groups,
                                          Xseg=Xseg[:, :380], seg_clip=seg_clip))
    if "seg2s_logreg_bal_380" in oof and "logreg_C10_bal_380" in oof:
        P = np.mean([oof["seg2s_logreg_bal_380"], oof["logreg_C10_bal_380"]], axis=0)
        run("ens_seg380+clip380", P)
    # nested selection on 380 (legitimate)
    candidates = ["logreg_bal", "logreg_C10_bal", "logreg_C30_bal", "mlp_bal", ens380]
    P, Pw, chosen, fw = nested_eval(candidates, X380, y, groups)
    results["nested380_model_selection"] = {**metrics(y, P), "chosen_per_fold": chosen}
    results["nested380_model_selection+prior_tuning"] = {
        **metrics(y, Pw), "chosen_per_fold": chosen, "fold_weights": fw}
    print("nested380", results["nested380_model_selection"]["macro_f1"],
          "prior", results["nested380_model_selection+prior_tuning"]["macro_f1"], chosen, flush=True)
    # repeated seeds for headline 380 config
    rep = []
    for sd in (42, 7, 123, 2024, 555):
        P = oof_probs("logreg_C10_bal", X380, y, groups, seed=sd)
        rep.append(metrics(y, P)["macro_f1"])
    results["logreg_C10_bal_380_repeated_seeds_macro_f1"] = {
        "seeds": [42, 7, 123, 2024, 555], "macro_f1": rep,
        "mean": round(float(np.mean(rep)), 4), "std": round(float(np.std(rep)), 4)}
    print("logreg_C10_380 repeated", rep, flush=True)
    with open(OUT, "w") as f:
        json.dump(results, f, indent=2)
    print("wrote", OUT)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "phase3":
        phase3()
    else:
        main()
