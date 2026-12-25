#!/usr/bin/env python3
import json,time,warnings; warnings.filterwarnings("ignore")
from pathlib import Path
import numpy as np
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.metrics import f1_score,accuracy_score,recall_score
BASE=Path(__file__).resolve().parent.parent; OUT=Path(__file__).resolve().parent
CLASSES=["hungry","discomfort","tired","belly_pain","burping"]; t0=time.time()
def load(p): return np.load(BASE/p,allow_pickle=False)
clap=load("round2_emb/emb_clap_onnx_int8_512f.npz"); y=clap["y"].astype(int); groups=clap["groups"]
classical=load("features_classical_cache.npz")
BLOCKS={"clap":clap["X"].astype(float),"classical":classical["Xclip"].astype(float)}
_cache={}
def prep(blocks,tr,te):
 key=(tuple(blocks),tr.tobytes())
 if key in _cache:
  A,pcs,scs=_cache[key]
 else:
  A=[];pcs=[];scs=[]
  for b in blocks:
   sc=StandardScaler().fit(BLOCKS[b][tr]); Z=sc.transform(BLOCKS[b][tr])
   pc=PCA(64,random_state=0).fit(Z); A.append(pc.transform(Z)); pcs.append(pc); scs.append(sc)
  A=np.hstack(A); _cache[key]=(A,pcs,scs)
 B=np.hstack([pc.transform(sc.transform(BLOCKS[b][te])) for b,pc,sc in zip(blocks,pcs,scs)])
 return A,B
def augment(X,ytr,kind,frac,rng):
 Xs,ys=[X],[ytr]; counts=np.bincount(ytr,minlength=5); target=int(counts.max())
 for c in range(1,5):
  Xc=X[ytr==c]; need=int(max(0,target-len(Xc))*frac)
  if not need: continue
  if kind=="smote":
   i=rng.integers(0,len(Xc),need); j=rng.integers(0,len(Xc),need); lam=rng.random((need,1))
   Xs.append(Xc[i]*lam+Xc[j]*(1-lam))
  else:
   i=rng.integers(0,len(Xc),need); Xs.append(Xc[i]+rng.normal(0,1,(need,X.shape[1]))*X.std(0)*0.3)
  ys.append(np.full(need,c))
 return np.vstack(Xs),np.concatenate(ys)
def run(blocks,kind,frac,seeds):
 per=[]
 for seed in seeds:
  P=np.zeros((457,5)); cv=StratifiedGroupKFold(5,shuffle=True,random_state=seed)
  for fi,(tr,te) in enumerate(cv.split(np.zeros(457),y,groups)):
   assert not set(groups[tr])&set(groups[te])
   Xtr,Xte=prep(blocks,tr,te); rng=np.random.default_rng(seed*100+fi)
   Xa,ya=augment(Xtr,y[tr],kind,frac,rng) if frac else (Xtr,y[tr])
   m=LinearDiscriminantAnalysis(solver="lsqr",shrinkage="auto").fit(Xa,ya)
   Q=np.zeros((len(te),5)); Q[:,m.classes_]=m.predict_proba(Xte); P[te]=Q
  pred=P.argmax(1); per.append(dict(seed=seed,macro_f1=float(f1_score(y,pred,average="macro")),accuracy=float(accuracy_score(y,pred)),
   recall={CLASSES[i]:float(r) for i,r in enumerate(recall_score(y,pred,average=None,labels=range(5),zero_division=0))}))
 return dict(blocks=blocks,kind=kind,frac=frac,per_seed=per,macro_f1_mean=float(np.mean([p["macro_f1"] for p in per])),accuracy_mean=float(np.mean([p["accuracy"] for p in per])))
# baseline raw clap LDA for paired (no pca)
def run_baseline(seeds):
 per=[]
 for seed in seeds:
  P=np.zeros((457,5)); cv=StratifiedGroupKFold(5,shuffle=True,random_state=seed)
  for tr,te in cv.split(np.zeros(457),y,groups):
   m=LinearDiscriminantAnalysis(solver="lsqr",shrinkage="auto").fit(BLOCKS["clap"][tr],y[tr])
   Q=np.zeros((len(te),5)); Q[:,m.classes_]=m.predict_proba(BLOCKS["clap"][te]); P[te]=Q
  pred=P.argmax(1); per.append(dict(seed=seed,macro_f1=float(f1_score(y,pred,average="macro")),accuracy=float(accuracy_score(y,pred)),
   recall={CLASSES[i]:float(r) for i,r in enumerate(recall_score(y,pred,average=None,labels=range(5),zero_division=0))}))
 return dict(name="baseline",per_seed=per,macro_f1_mean=float(np.mean([p["macro_f1"] for p in per])),accuracy_mean=float(np.mean([p["accuracy"] for p in per])))
configs=[]
for blocks in [["clap"],["clap","classical"]]:
 for kind in ["noise","smote"]:
  for frac in [0.05,0.1,0.15,0.2,0.3,0.4]:
   configs.append((blocks,kind,frac))
res=[]
for blocks,kind,frac in configs:
 r=run(blocks,kind,frac,[42,0,1,2,3]+list(range(20,30))); r["name"]="+".join(blocks)+f"_{kind}{frac}"
 res.append(r); print(f"[{time.time()-t0:.0f}s]",r["name"],round(r["macro_f1_mean"],4),round(r["accuracy_mean"],4),flush=True)
# Pareto candidates: acc>=0.72 highest F1, plus top3 F1
cand=sorted([r for r in res if r["accuracy_mean"]>=0.72],key=lambda x:-x["macro_f1_mean"])[:3]
for r in sorted(res,key=lambda x:-x["macro_f1_mean"])[:3]:
 if r not in cand: cand.append(r)
print("CANDIDATES",[c["name"] for c in cand],flush=True)
final=[]
base=run_baseline(list(range(30,40))); final.append(base)
print("FINAL baseline",round(base["macro_f1_mean"],4),round(base["accuracy_mean"],4),flush=True)
for c in cand:
 r=run(c["blocks"],c["kind"],c["frac"],list(range(30,40))); r["name"]=c["name"]
 diffs=[a["macro_f1"]-b["macro_f1"] for a,b in zip(r["per_seed"],base["per_seed"])]
 r["paired_delta"]=float(np.mean(diffs)); r["paired_se"]=float(np.std(diffs,ddof=1)/np.sqrt(len(diffs)))
 r["wins"]=int(sum(d>0 for d in diffs))
 final.append(r); print("FINAL",r["name"],round(r["macro_f1_mean"],4),round(r["accuracy_mean"],4),round(r["paired_delta"],4),"+/-",round(r["paired_se"],4),r["wins"],flush=True)
json.dump(dict(sweep=res,final_fresh30_39=final),open(OUT/"metrics_round4b.json","w"),indent=1)
