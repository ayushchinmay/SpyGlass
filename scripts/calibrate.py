"""Fit only on fit, choose human thresholds on cal. Never open test or audit here."""
import os
import sys
import json
from pathlib import Path
import hashlib
for key in ["OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"]:
    os.environ[key]="3"
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import backend.detection.stats as stats
if os.getenv("SPYGLASS_BUILD"):
    stats.ART=Path(os.environ["SPYGLASS_BUILD"])
from backend.detection.stats import ART, raw_features,meta,structure,WORD

def read(stage):
    path=Path(os.getenv("SPYGLASS_ROWS",ROOT/"eval/rows"))/(stage+".jsonl")
    rows=[json.loads(l) for l in path.open(encoding="utf8")]
    result=[]
    for i in range(0,len(rows),384):
        result.append(raw_features([r["text"] for r in rows[i:i+384]])[0])
    return np.concatenate(result), np.array([len(WORD.findall(r["text"])) for r in rows]),np.array([r["level"] for r in rows]),np.array([r["source"] for r in rows]),{r["group"] for r in rows}

def fit(x,n,y):
    params=[]
    for i in range(3):
        features=np.column_stack([np.ones(len(x)),x[:,i]])
        target=y>i
        def loss(theta):
            r=n/(n+theta[-1])
            z=(features@theta[:-1])*r
            error=expit(z)-target
            value=(np.logaddexp(0,z)-target*z).mean()+.0001*np.sum(theta[1:-1]**2)
            grad=np.r_[features.T@(r*error)/len(y),(-z/(n+theta[-1])*error).mean()]
            grad[1:-1]+=.0002*theta[1:-1]
            return value,grad
        opt=minimize(loss,[-1.,1,1,1,0,25.],jac=True,method="L-BFGS-B",
                     bounds=[(-12,12)]+[(0,8)]*3+[(-10,10),(10,100) if i==0 else (k,k)],options={"maxiter":400,"ftol":1e-12})
        if not opt.success: raise RuntimeError(opt.message)
        k=float(opt.x[-1])
        params.append(opt.x[:-1].tolist())
    rows=Path(os.getenv("SPYGLASS_ROWS",ROOT/"eval/rows"))
    version="SG-2.1" if (rows/"filter.json").exists() else "SG-2.0"
    return dict(k=k,weights=params,version="SG-1.0" if os.getenv("SPYGLASS_BASELINE")=="1" else version,fit_rows=len(y))

def main():
    with np.load(ART/"structure.npz",allow_pickle=False) as z:
        np.testing.assert_allclose(structure(z["cases"]),z["expected"],atol=1.e-6)
    x,n,y,domains,g=read("fit")
    model=fit(x,n,y)
    print("Fitted",model,flush=True)
    x,n,y,domains,h=read("cal")
    if g & h: raise RuntimeError("Overlapping validation groups")
    ps=meta(x,n,model)[0]
    cuts={}
    # Pool additional human controls to estimate the 0.5% tail with enough support.
    domains=np.where(np.isin(domains,["ELLIPSE","GRADTEX"]),domains,"external")
    for source in sorted(set(domains)):
        # Rank cutoffs on eligible human documents, then take the more conservative tail.
        human=np.sort(ps[(domains==source)&(y==0)&(n>=80),0])
        cuts[str(source)]={"n":len(human)}
        for alpha in (.05,.02,.005):
            idx=int(np.ceil((len(human)+1)*(1-alpha)))-1
            cuts[str(source)][str(alpha)]=float(human[idx]) if idx<len(human) else 1.
    model["human_tails"]=cuts
    model["thresholds"]={str(a):max(c[str(a)] for c in cuts.values()) for a in (.05,.02,.005)}
    model["sha256"]={n:hashlib.sha256((ART/n).read_bytes()).hexdigest() for n in ("words.npz","characters.npz","structure.npz")}
    print(json.dumps(model,indent=2))
    (ART/"calibration.json").write_text(json.dumps(model,indent=2)+"\n",encoding="utf8")
if __name__=="__main__": main()
