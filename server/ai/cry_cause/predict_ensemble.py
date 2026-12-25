#!/usr/bin/env python3
"""Ensemble predictor (documented, heavier): classical 0.30 + PANNs CNN14 0.25 + CNN 0.45
(OOF-tuned blend Macro-F1 0.268 acc 0.838 seed42, OPTIMISTIC - weights tuned on OOF;
nested blend selection gave 0.2005, so quote ensemble repeated-seed 0.215 for classical+PANNs).
Dependencies: cnn14.onnx (309MB, excluded from freeze - see README.md) + onnxruntime for PANNs embedding -> PCA128+LogReg in best_model_v2.pkl;
round2_cnn/model.pt + torch for CNN; classical_model.pkl here. This script currently runs
classical-only fallback and reports missing ensemble components rather than silently faking them."""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
from predict_classical import predict
if __name__=='__main__':
    here=os.path.dirname(os.path.abspath(__file__))
    missing=[f for f in ['cnn14.onnx','best_model_v2.pkl','model.pt']
             if not (os.path.exists(os.path.join(here,f)) or os.path.exists(os.path.join(here,'..',f)) or os.path.exists(os.path.join(here,'..','round2_cnn',f)))]
    r=predict(sys.argv[1])
    print(json.dumps({'label':max(r,key=r.get),'probs_classical_only':r,
      'ensemble_components_missing':missing,
      'note':'full ensemble needs PANNs ONNX embedding + CNN torch inference; see README_predict.md'},indent=1))
