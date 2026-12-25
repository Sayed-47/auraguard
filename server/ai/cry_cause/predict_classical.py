#!/usr/bin/env python3
"""Classical-only AuraGuard cry-cause predictor. Usage: python predict_classical.py file.wav
Requires: numpy scipy scikit-learn; improve_classical.py in same dir (or parent, feature extraction, 489-d).
Grouped OOF Macro-F1 0.2276 acc 0.766. Non-diagnostic."""
import sys, os, pickle, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),'..'))
from improve_classical import extract
from scipy.io import wavfile
from scipy.signal import resample_poly
def predict(path):
    sr,x=wavfile.read(path)
    if x.ndim>1: x=x[:,0]
    x=x.astype(np.float64)/(32768.0 if x.dtype==np.int16 else max(1,np.abs(x).max()))
    if sr!=8000:
        from math import gcd; g=gcd(sr,8000); x=resample_poly(x,8000//g,sr//g)
    d=pickle.load(open(os.path.join(os.path.dirname(__file__),'classical_model.pkl'),'rb'))
    p=d['model'].predict_proba(extract(x)[None])[0]
    return {c:round(float(v),4) for c,v in zip(d['classes'],p)}
if __name__=='__main__':
    r=predict(sys.argv[1]); print(json.dumps({'label':max(r,key=r.get),'probs':r},indent=1))
