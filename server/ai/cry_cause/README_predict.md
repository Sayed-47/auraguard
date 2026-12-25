# AuraGuard cry-cause predict artifact
- `predict_classical.py file.wav` — runnable, deps numpy/scipy/scikit-learn, model `classical_model.pkl`, features from `../improve_classical.py:extract` (489-d). Grouped OOF Macro-F1 0.2276, acc 0.766.
- `predict_ensemble.py` — documented ensemble (classical+PANNs CNN14 ONNX 309MB+CNN torch); currently classical fallback with explicit note, not a silent fake.
- Requirements: numpy, scipy, scikit-learn (ensemble additionally onnxruntime, torch).
- Non-diagnostic; minority recall near zero; do not quote accuracy alone (majority 83.6%).
