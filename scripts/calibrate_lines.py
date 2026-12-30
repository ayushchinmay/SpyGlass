"""Fit and independently check an empirical sentence model on synthetic same-domain splices."""
import json
import os
from collections import defaultdict
from pathlib import Path
import sys
import hashlib
import numpy as np
from scipy.special import expit
from scipy.optimize import minimize
from sklearn.metrics import roc_auc_score

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.detection.features import spans,WORD
from backend.detection.scan import windows,weights
from backend.detection.stats import ART,batch_predict,config
from backend.detection.localize import design,predict
from eval.metrics import ece
from eval.score import offline

def paragraph(text):
    tokens=0
    buf=[]
    for a,b in spans(text):
        count=len(WORD.findall(text[a:b]))
        if count>90: return None
        buf.append(text[a:b])
        tokens+=count
        if tokens>=95: break
    if tokens<65 or len(buf)<3: return None
    return " ".join(buf)

def pairs(stage):
    corpus=defaultdict(lambda:defaultdict(list))
    seen=set()
    for raw in (ROOT/"eval/rows"/(stage+".jsonl")).open(encoding="utf8"):
        r=json.loads(raw)
        if r["source"]!="GRADTEX" or r["label"]=="assisted" or r["group"] in seen: continue
        block=paragraph(r["text"])
        if not block: continue
        seen.add(r["group"])
        corpus[r["domain"]][r["label"]].append((r["group"],block))
    for domain,part in sorted(corpus.items()):
        for i,((a,human),(b,ai)) in enumerate(zip(part["human"],part["ai"])):
            first,second=(human,ai) if i%2 else (ai,human)
            yield a+b,first+"\n\n"+second,len(first),bool(i%2)

def matrix(stage):
    docs=list(pairs(stage))
    X,Y,N,folds=[],[],[],[]
    for start in range(0,len(docs),50):
        work=docs[start:start+50]
        all_windows=[windows(t) for _,t,_,_ in work]
        texts=[t[a:b] for (_,t,_,_),w in zip(work,all_windows) for a,b in w]
        p=batch_predict(texts)[0][:,0]
        idx=0
        strings,context=[],[]
        for (key,t,cut,human_first),w in zip(work,all_windows):
            for a,b in spans(t):
                n=len(WORD.findall(t[a:b]))
                if not n: continue
                assert a>=cut or b<=cut
                strings.append(t[a:b])
                context.append(weights(a,b,w)@p[idx:idx+len(w)])
                Y.append(int((a<cut)!=human_first))
                N.append(n)
                folds.append(int(hashlib.sha256(key.encode()).hexdigest()[:8],16)%4)
            idx+=len(w)
        X.append(design(strings,context))
    print(stage,len(docs),"pairs",len(N),"spans",flush=True)
    return np.concatenate(X),np.array(Y),np.array(N),np.array(folds),len(docs)

def fit():
    x,y,n,folds,count=matrix("cal")
    keep=folds!=0
    def loss(q):
        logits=(x[keep]@q[1:-1]+q[0])*n[keep]/(n[keep]+q[-1])
        return np.mean(np.logaddexp(0,logits)-y[keep]*logits)+.0005*sum(q[1:-1]**2)
    opt=minimize(loss,[0,.5,.5,.5,.5,.5,10],method="L-BFGS-B",bounds=[(-12,12),(.05,5)]+[(0,6)]*4+[(4,50)])
    if not opt.success: raise RuntimeError(opt.message)
    model=dict(version=config()["version"],offset=opt.x[0],coef=opt.x[1:-1].tolist(),k=opt.x[-1],
               fit_n=int(keep.sum()),pairs=count,description="Same-domain human/generated paragraph splice")
    scores=predict(x,n,model)[0]
    neg=scores[(~keep)&(y==0)]
    model["tail_n"]=len(neg)
    model["thresholds"]={str(a):float(np.quantile(neg,1-a,method="higher")) for a in [.05,.02,.005]}
    (ART/"lines.json").write_text(json.dumps(model,indent=2)+"\n",encoding="utf8")
    return model

def verify(model):
    x,y,n,_,pairs=matrix("test")
    p=predict(x,n,model)[0]
    result=dict(model=model,pairs=pairs,n=len(y),auc=float(roc_auc_score(y,p)),ece=ece(y,p),
                brier=float(np.mean((p-y)**2)),short=int((n<80).sum()),
                fpr={a:float(np.mean(p[y==0]>t)) for a,t in model["thresholds"].items()},
                tpr={a:float(np.mean(p[y==1]>t)) for a,t in model["thresholds"].items()})
    target=ROOT/"eval/results"/("lines-v"+config()["version"][3:]+".json")
    target.parent.mkdir(exist_ok=True,parents=True)
    target.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    if not os.getenv("SPYGLASS_BUILD"):
        (target.parent/"lines.json").write_bytes(target.read_bytes())
    print(result)
if __name__=="__main__":
    with offline():
        verify(fit())
