import numpy as np, pickle, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# Corpus location: set AURAGUARD_CORPUS to donateacry_corpus_cleaned_and_updated_data dir;
# improve_classical.BASE defaults to ~/workspace/auraguard-voice/corpus_src/... if unset.
import improve_classical as _ic
if os.environ.get('AURAGUARD_CORPUS'): _ic.BASE=os.environ['AURAGUARD_CORPUS']; _ic.CACHE=os.path.join(os.path.dirname(os.path.abspath(__file__)),'features_classical_cache.npz')
from improve_classical import load_all, build_features, CLASSES
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
files,y,groups,meta=load_all(); X,_,_=build_features(files)
m=Pipeline([('sc',StandardScaler()),('m',LogisticRegression(C=10,class_weight='balanced',max_iter=3000))]).fit(X,y)
pickle.dump({'model':m,'classes':CLASSES,'feature_dim':X.shape[1]},open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'classical_model.pkl'),'wb'))
print('saved',X.shape)
