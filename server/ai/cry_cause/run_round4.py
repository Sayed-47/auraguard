#!/usr/bin/env python3
"""Round4 approved by Abu. Grouped leakage-free. Primary seeds select, fresh 20-29 confirm."""
import json,time,warnings,itertools
warnings.filterwarnings("ignore")
from pathlib import Path
import numpy as np
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.neighbors import KNeighborsClassifier, NearestCentroid
from sklearn.metrics import f1_score, accuracy_score, recall_score
BASE=Path(__file__).resolve().parent.parent; OUT=Path(__file__).resolve().parent
CLASSES=["hungry","discomfort","tired","belly_pain","burping"]
PRIMARY=[42,0,1,2,3]; CONFIRM=list(range(20,30)); t0=time.time()
def log(*a): print(f"[{time.time()-t0:.0f}s]",*a,flush=True)
def load(p): return np.load(BASE/p,allow_pickle=False)
clap=load("round2_emb/emb_clap_onnx_int8_512f.npz"); y=clap["y"].astype(int); groups=clap["groups"]; files=clap["files"]
def aligned(z):
 assert np.array_equal(z["y"],y) and np.array_equal(z["groups"],groups); return z["X"].astype(float)
classical=load("features_classical_cache.npz"); Xseg=classical["Xseg"].astype(float); seg_clip=classical["seg_clip"].astype(int)
segmean=np.array([Xseg[seg_clip==i].mean(0) for i in range(457)])
distil=load("round2_emb/emb_distil_ast_512f.npz")
BLOCKS={"clap":clap["X"].astype(float),"clapfull":aligned(load("round2_emb/emb_clap_onnx_int8_full.npz")),
"distil":distil["X_pool"].astype(float),"panns":aligned(load("emb_panns.npz")),"wavlm":aligned(load("emb_wavlm.npz")),
"classical":classical["Xclip"].astype(float),"segmean":segmean}
log({k:v.shape for k,v in BLOCKS.items()},np.bincount(y).tolist())
def folds(seed,idx=None):
 idx=np.arange(len(y)) if idx is None else idx
 cv=StratifiedGroupKFold(5,shuffle=True,random_state=seed); out=[]
 for tr,te in cv.split(idx,y[idx],groups[idx]):
  a,b=idx[tr],idx[te]; assert not set(groups[a])&set(groups[b]); out.append((a,b))
 return out
_prep_cache={}
def prep(blocks,pca,tr,te):
 key=(tuple(blocks),pca,tr.tobytes(),te.tobytes())
 if key in _prep_cache: return _prep_cache[key]
 Xs_tr,Xs_te=[],[]
 for b in blocks:
  sc=StandardScaler().fit(BLOCKS[b][tr]); A=sc.transform(BLOCKS[b][tr]); B=sc.transform(BLOCKS[b][te])
  if pca:
   k=min(pca,A.shape[1],len(tr)-1); pc=PCA(k,random_state=0).fit(A); A,B=pc.transform(A),pc.transform(B)
  Xs_tr.append(A); Xs_te.append(B)
 out=(np.hstack(Xs_tr),np.hstack(Xs_te)); _prep_cache[key]=out; return out
def augment(X,ytr,kind,rng):
 if kind=="none": return X,ytr,None
 Xs,ys,ws=[X],[ytr],[np.ones(len(ytr))]
 counts=np.bincount(ytr,minlength=5); target=int(counts.max())
 for c in range(1,5):
  Xc=X[ytr==c]; need=max(0,target-len(Xc))
  if kind.startswith("smote"):
   frac=float(kind[5:]); need=int(need*frac)
   if need and len(Xc)>1:
    i=rng.integers(0,len(Xc),need); j=rng.integers(0,len(Xc),need); lam=rng.random((need,1))
    Xs.append(Xc[i]*lam+Xc[j]*(1-lam)); ys.append(np.full(need,c)); ws.append(np.ones(need))
  elif kind.startswith("noise"):
   frac=float(kind[5:]); need=int(need*frac); sd=X.std(0)*0.3
   if need:
    i=rng.integers(0,len(Xc),need); Xs.append(Xc[i]+rng.normal(0,1,(need,X.shape[1]))*sd); ys.append(np.full(need,c)); ws.append(np.ones(need))
  elif kind.startswith("mixup"):
   # minority x hungry interpolation, minority label, weight 0.7
   Xh=X[ytr==0]; need=int(need*0.5)
   if need:
    i=rng.integers(0,len(Xc),need); j=rng.integers(0,len(Xh),need); lam=rng.uniform(0.6,0.9,(need,1))
    Xs.append(Xc[i]*lam+Xh[j]*(1-lam)); ys.append(np.full(need,c)); ws.append(np.full(need,0.7))
 return np.vstack(Xs),np.concatenate(ys),np.concatenate(ws)
def probs_clf(spec,Xtr,ytr,w,Xte):
 if spec=="lda": m=LinearDiscriminantAnalysis(solver="lsqr",shrinkage="auto")
 elif spec.startswith("lda_sh"): m=LinearDiscriminantAnalysis(solver="lsqr",shrinkage=float(spec[6:]))
 elif spec=="lda_sqrt":
  cnt=np.bincount(ytr,minlength=5).astype(float); pr=np.sqrt(cnt/cnt.sum()); pr/=pr.sum()
  m=LinearDiscriminantAnalysis(solver="lsqr",shrinkage="auto",priors=pr)
 elif spec.startswith("logreg"):
  C=float(spec.split("_C")[1]); bal="bal" in spec
  m=LogisticRegression(C=C,max_iter=2000,class_weight="balanced" if bal else None)
 elif spec.startswith("knn"):
  k=int(spec[3:]); m=KNeighborsClassifier(k,weights="distance")
 elif spec=="centroid": m=NearestCentroid()
 else: raise ValueError(spec)
 try: m.fit(Xtr,ytr,sample_weight=w)
 except TypeError: m.fit(Xtr,ytr)
 if hasattr(m,"predict_proba"):
  P=np.zeros((len(Xte),5)); P[:,m.classes_]=m.predict_proba(Xte); return P
 d=m.transform(Xte) if hasattr(m,"transform") else None
 # centroid distances
 from sklearn.metrics import pairwise_distances
 D=pairwise_distances(Xte,m.centroids_); P=np.exp(-D/ (D.std()+1e-9)); return P/P.sum(1,keepdims=True)
def focal_mlp(Xtr,ytr,Xte,gamma=2.0,bal=True,epochs=120,seed=0,hidden=64,wd=1e-3):
 import torch, torch.nn as nn
 torch.manual_seed(seed); np.random.seed(seed)
 mu,sd=Xtr.mean(0),Xtr.std(0)+1e-9; A=torch.tensor((Xtr-mu)/sd,dtype=torch.float32); B=torch.tensor((Xte-mu)/sd,dtype=torch.float32)
 yt=torch.tensor(ytr); cnt=np.bincount(ytr,minlength=5).astype(float)
 cw=torch.tensor((len(ytr)/(5*cnt))**0.5,dtype=torch.float32) if bal else None
 net=nn.Sequential(nn.Linear(Xtr.shape[1],hidden),nn.ReLU(),nn.Dropout(0.3),nn.Linear(hidden,5))
 opt=torch.optim.AdamW(net.parameters(),lr=3e-3,weight_decay=wd)
 for ep in range(epochs):
  net.train(); opt.zero_grad(); logits=net(A)
  logp=torch.log_softmax(logits,1); p=torch.exp(logp)
  loss=-((1-p.gather(1,yt[:,None]))**gamma)*logp.gather(1,yt[:,None])
  if cw is not None: loss=loss*cw[yt][:,None]
  loss.mean().backward(); opt.step()
 net.eval()
 with torch.no_grad(): return torch.softmax(net(B),1).numpy()
def hierarchical(blocks,pca,tr,te,rng):
 # stage1 hungry vs rest (LDA), stage2 minority-only LDA; combine
 Xtr,Xte=prep(blocks,pca,tr,te)
 m1=LinearDiscriminantAnalysis(solver="lsqr",shrinkage="auto").fit(Xtr,(y[tr]>0).astype(int))
 p_rest=m1.predict_proba(Xte)[:,list(m1.classes_).index(1)]
 mask=y[tr]>0; m2=LinearDiscriminantAnalysis(solver="lsqr",shrinkage="auto").fit(Xtr[mask],y[tr][mask])
 P=np.zeros((len(te),5)); P[:,0]=1-p_rest
 Pm=np.zeros((len(te),5)); Pm[:,m2.classes_]=m2.predict_proba(Xte); P[:,1:]=p_rest[:,None]*Pm[:,1:]
 return P
def segment_vote(tr,te,spec="logreg_bal_C1"):
 # train on segments of train clips, mean prob per test clip (classical seg features)
 str_idx=np.where(np.isin(seg_clip,tr))[0]; 
 sc=StandardScaler().fit(Xseg[str_idx]); A=sc.transform(Xseg[str_idx]); ytr=y[seg_clip[str_idx]]
 # balance by clip counts approx via sample weight inverse segments per clip
 w=np.array([1.0/max(1,(seg_clip==c).sum()) for c in seg_clip[str_idx]])
 cnt=np.bincount(y[tr],minlength=5).astype(float); w=w*(len(tr)/(5*cnt))[ytr]
 P=np.zeros((len(te),5))
 for i,clip in enumerate(te):
  S=sc.transform(Xseg[seg_clip==clip])
  # fit once outside loop would be better; handled by caller cache hack: fit here first iter
  if i==0:
   global _seg_model
   _seg_model=LogisticRegression(C=1,max_iter=2000).fit(A,ytr,sample_weight=w)
  pp=np.zeros((len(S),5)); pp[:,_seg_model.classes_]=_seg_model.predict_proba(S)
  P[i]=pp.mean(0)
 return P
CONFIGS=[]
def add(name,**kw): CONFIGS.append((name,kw))
add("baseline_clap_lda",blocks=["clap"],pca=0,spec="lda")
for sh in [0.1,0.3,0.5,0.7,0.9,0.95]: add(f"clap_lda_sh{sh}",blocks=["clap"],pca=0,spec=f"lda_sh{sh}")
for aug in ["smote0.5","smote1.0","noise0.5","noise1.0","mixup"]:
 for spec in ["lda","logreg_bal_C1","logreg_C1"]:
  add(f"clap_pca64_{aug}_{spec}",blocks=["clap"],pca=64,spec=spec,aug=aug)
  add(f"clapclass_pca64_{aug}_{spec}",blocks=["clap","classical"],pca=64,spec=spec,aug=aug)
for gamma in [0,1,2,3]:
 add(f"clap_pca64_focal{gamma}",blocks=["clap"],pca=64,spec=f"focal{gamma}")
 add(f"clapclass_pca64_focal{gamma}",blocks=["clap","classical"],pca=64,spec=f"focal{gamma}")
add("clap_pca64_focal2_nobal",blocks=["clap"],pca=64,spec="focal2_nobal")
add("hier_clap",blocks=["clap"],pca=0,spec="hier")
add("hier_clapclass_pca64",blocks=["clap","classical"],pca=64,spec="hier")
add("hier_clap_pca64",blocks=["clap"],pca=64,spec="hier")
for k in [3,5,9,15]:
 add(f"clap_pca32_knn{k}",blocks=["clap"],pca=32,spec=f"knn{k}")
 add(f"clapclass_pca32_knn{k}",blocks=["clap","classical"],pca=32,spec=f"knn{k}")
add("clap_pca32_centroid",blocks=["clap"],pca=32,spec="centroid")
add("seg_vote_logreg",blocks=["classical"],pca=0,spec="segvote")
# larger embedding combos with smote/focal
for blocks,label in [(["clap","panns"],"clappanns"),(["clap","distil"],"clapdistil"),(["clap","wavlm"],"clapwavlm"),(["clap","panns","distil"],"clappannsdistil")]:
 add(f"{label}_pca64_lda",blocks=blocks,pca=64,spec="lda")
 add(f"{label}_pca64_smote0.5_lda",blocks=blocks,pca=64,spec="lda",aug="smote0.5")
 add(f"{label}_pca64_focal2",blocks=blocks,pca=64,spec="focal2")
def run_config(name,kw,seeds):
 per=[]
 for seed in seeds:
  P=np.zeros((457,5))
  for fi,(tr,te) in enumerate(folds(seed)):
   rng=np.random.default_rng(seed*100+fi)
   if kw["spec"]=="hier": P[te]=hierarchical(kw["blocks"],kw["pca"],tr,te,rng)
   elif kw["spec"]=="segvote": P[te]=segment_vote(tr,te)
   else:
    Xtr,Xte=prep(kw["blocks"],kw["pca"],tr,te)
    Xtr,ytr,w=augment(Xtr,y[tr],kw.get("aug","none"),rng)
    if kw["spec"].startswith("focal"):
     g=float(kw["spec"][5:].split("_")[0]); P[te]=focal_mlp(Xtr,ytr,Xte,gamma=g,bal="nobal" not in kw["spec"],seed=seed*10+fi)
    else: P[te]=probs_clf(kw["spec"],Xtr,ytr,w,Xte)
  pred=P.argmax(1)
  per.append(dict(seed=seed,macro_f1=float(f1_score(y,pred,average="macro")),accuracy=float(accuracy_score(y,pred)),
   recall={CLASSES[i]:float(r) for i,r in enumerate(recall_score(y,pred,average=None,labels=range(5),zero_division=0))}))
 return dict(name=name,kw={k:v for k,v in kw.items()},per_seed=per,
  macro_f1_mean=float(np.mean([p["macro_f1"] for p in per])),accuracy_mean=float(np.mean([p["accuracy"] for p in per])))
results=[]
for name,kw in CONFIGS:
 r=run_config(name,kw,PRIMARY); results.append(r); log(name,round(r["macro_f1_mean"],4),round(r["accuracy_mean"],4))
results_sorted=sorted(results,key=lambda r:-r["macro_f1_mean"])
log("TOP primary",[(r["name"],round(r["macro_f1_mean"],4)) for r in results_sorted[:10]])
# confirm top8 + baseline on fresh seeds 20-29
confirm_names=[]
for r in results_sorted[:8]:
 if r["name"] not in confirm_names: confirm_names.append(r["name"])
if "baseline_clap_lda" not in confirm_names: confirm_names.append("baseline_clap_lda")
confirm=[]
cfg=dict(CONFIGS)
for name in confirm_names:
 r=run_config(name,cfg[name],CONFIRM); confirm.append(r); log("CONFIRM",name,round(r["macro_f1_mean"],4),round(r["accuracy_mean"],4))
base=[r for r in confirm if r["name"]=="baseline_clap_lda"][0]
for r in confirm:
 diffs=[a["macro_f1"]-b["macro_f1"] for a,b in zip(r["per_seed"],base["per_seed"])]
 r["paired_delta_mean"]=float(np.mean(diffs)); r["paired_delta_se"]=float(np.std(diffs,ddof=1)/np.sqrt(len(diffs)))
 r["wins"]=int(sum(d>0 for d in diffs)); r["losses"]=int(sum(d<0 for d in diffs))
json.dump(dict(primary=results,confirm=confirm,primary_seeds=PRIMARY,confirm_seeds=CONFIRM),open(OUT/"metrics_round4.json","w"),indent=1)
log("DONE")
for r in sorted(confirm,key=lambda x:-x["macro_f1_mean"]):
 log(r["name"],round(r["macro_f1_mean"],4),round(r["accuracy_mean"],4),"delta",round(r["paired_delta_mean"],4),"+/-",round(r["paired_delta_se"],4),r["wins"],"-",r["losses"])
