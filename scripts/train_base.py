"""Train the three small engines. Persist arrays only, never load executable model pickles."""
import os
import sys
from pathlib import Path
for key in ["OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"]:
    os.environ[key]="4"
import json
import time
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import SGDClassifier

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.detection.features import fingerprint, vectorizer, histogram

ART=Path(os.getenv("SPYGLASS_BUILD",ROOT/"backend/detection/artifacts"))
ART.mkdir(exist_ok=True,parents=True)
def main():
    start=time.monotonic()
    with (Path(os.getenv("SPYGLASS_ROWS",ROOT/"eval/rows"))/"train.jsonl").open(encoding="utf8") as f:
        rows=[json.loads(line) for line in f]
    texts=[r["text"] for r in rows]
    levels=np.asarray([r["level"] for r in rows])
    print("Rows by proxy level",np.bincount(levels),flush=True)
    del rows
    for name in ("words","characters"):
        X=vectorizer(name).transform(texts)
        print(name,X.shape,X.nnz,round(time.monotonic()-start,2),flush=True)
        params=[]
        # Nested labels let the mild and full tasks have different decision surfaces.
        for level in range(1,4):
            clf=SGDClassifier(loss="log_loss",average=True,random_state=772,
                              max_iter=22,tol=None,alpha=0.000004,penalty="l2")
            clf.fit(X,levels>=level)
            params.append(np.r_[clf.intercept_,clf.coef_[0]])
        np.savez_compressed(ART/(name+".npz"),params=np.array(params,dtype="f"))
        del X
        print(name,"trained",time.monotonic()-start,flush=True)
    X=np.array([fingerprint(t) for t in texts])
    human=X[levels==0]
    model=HistGradientBoostingClassifier(max_iter=140,l2_regularization=2.0,max_leaf_nodes=23,
                                          min_samples_leaf=65,learning_rate=.105,random_state=410,early_stopping=False)
    model.fit(X,levels>0)
    # Numeric-only features without missing values. Persist tree columns portably.
    trees=[]
    for stage in model._predictors:
        t=stage[0].nodes
        trees.append(np.array([t[k] for k in ("value","feature_idx","num_threshold","left","right","is_leaf")]).T)
    baseline=np.mean([histogram(texts[i]) for i in np.flatnonzero(levels==0)[:4000]],axis=0)
    arrays=dict(center=human.mean(0),spread=human.std(0),baseline=baseline,
                initial=model._baseline_prediction.ravel(),expected=model.decision_function(X[:128]),cases=X[:128])
    np.savez_compressed(ART/"structure.npz",**arrays,**{f"t{i}":a for i,a in enumerate(trees)})
    print("Complete",round(time.monotonic()-start,2),flush=True)
if __name__=="__main__":
    main()
