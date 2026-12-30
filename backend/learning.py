"""Local profile state. Deterministic update from verified documents only."""
from __future__ import annotations
from collections import Counter
from hashlib import sha256
import math
import re
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, logit
from .detection.stats import parameters, config, batch_predict
from .detection.features import WORD

def key(text):
    return sha256(" ".join(text.casefold().split()).encode("utf8")).hexdigest()

def example(text):
    ps,x,raw,contributions,offset = batch_predict([text])
    return {"version":config()["version"],"score":float(ps[0,0]),"features":x[0].tolist(),
            "design":[1.,*np.clip(raw[0,0],-3,3).tolist()]}

def standardize(x):
    base=parameters()[0]
    return np.clip((np.asarray(x)-base["center"])/np.maximum(.001,base["spread"]),-4,4)

def differences(a,b):
    return np.sqrt(np.mean(np.square(a-b),axis=-1))

def similarity(x,refs):
    if not len(refs):
        return None
    # Shrink per-coordinate dispersion toward the global scale for small profiles.
    ref=standardize(refs)
    scale=np.sqrt((5+len(ref)*ref.var(axis=0))/(5+len(ref)))
    dist=differences(standardize(x)/scale,ref.mean(axis=0)/scale)
    return np.exp(-.50*dist**2)

def sets(calibration, score, alpha=.05):
    """Mondrian label-conditional set, with conservative ties and +1 correction."""
    if not calibration or not all(calibration.values()): return None
    labels=[]
    sizes=[]
    for label,values in calibration.items():
        trial=score if label=="Human" else 1-score
        p=(1+sum(v>=trial for v in values))/(1+len(values))
        if p>alpha: labels.append(label)
        sizes.append(len(values))
    return {"labels":labels,"alpha":alpha,"n":min(sizes),"support":sizes}

def rr(items):
    return np.asarray([x["design"] for x in items]),np.array([x["score"] for x in items]),np.array([float(x["label"]!="human") for x in items])

def log_odds(p):
    return logit(np.clip(p,1e-10,1-1e-10))

def delta(design,weights):
    # A malicious profile cannot increase a document's global positive score.
    return np.clip(np.asarray(design) @ weights,-.85,0)

def voice_discount(voice,n):
    if voice is None: return 0.
    return -.65 * np.clip((np.asarray(voice)-.35)/.65,0,1) * (n/(n+3))

def learn(examples):
    """Split deterministically by document. Evaluate the candidate on separate documents.
    Voice uses the fit pool only so calibration samples never serve as their own references.
    """
    state=dict(weights=[0.]*5,calibration=None,tier=1 if examples else 0,metrics={})
    groups=[sorted((x for x in examples if (x["label"]=="human")==is_human),key=lambda r:r["key"]) for is_human in (True,False)]
    train,validation,cal=[],[],[]
    enough = len(examples)>=10 and min(map(len,groups))>=3
    for group in groups:
        k=max(1,len(group)//5) if enough else 0
        validation.extend(group[:k])
        cal.extend(group[k:2*k])
        train.extend(group[2*k:])
    humans=[x for x in train if x["label"]=="human"]
    state["refs"]=[x["features"] for x in humans]
    state["samples"]=[x["text"] for x in humans]
    if not enough: return state
    X,old,y=rr(train)
    # Ridge on changes to the immutable global logits. Small N keeps a strong prior.
    ridge=12/(1+len(train)/60)
    def objective(w):
        z=log_odds(old)+X@w
        return float(np.sum(np.logaddexp(0,z)-y*z)+ridge*w@w/2), X.T@(expit(z)-y)+ridge*w
    result=minimize(objective,np.zeros(X.shape[1]),method="L-BFGS-B",jac=True,
                    bounds=[(-.6,.6)]+[(-.25,.25)]*(X.shape[1]-1))
    if not result.success: return state
    def adjusted(rows,w):
        X,old,y=rr(rows)
        matches=similarity([r["features"] for r in rows],state["refs"])
        z=log_odds(old)+delta(X,w)+voice_discount(matches,len(humans))
        return old,np.minimum(old,expit(z)),y
    old,new,y=adjusted(validation,result.x)
    cutoff=config()["thresholds"]["0.005"]
    m=state["metrics"]
    for name,p in [("before",old),("after",new)]:
        m["brier_"+name]=float(np.mean((p-y)**2))
        m["fpr_"+name]=float(np.mean(p[y==0]>cutoff))
    state["accepted"]=m["brier_after"]<=m["brier_before"] and m["fpr_after"]<=m["fpr_before"]
    if state["accepted"]:
        state.update(weights=result.x.tolist(),tier=2)
    # If the update fails retain the frozen prior and no profile discount.
    state["discount"]=state["accepted"]
    old,new,y=adjusted(cal,state["weights"])
    p=new if state["accepted"] else old
    state["calibration"]={"Human":p[y==0].tolist(),"Assisted or generated":(1-p[y==1]).tolist()}
    return state

def adjustment(state,raw,x):
    match=similarity(x,state["refs"])
    design=np.column_stack([np.ones(len(x)),np.clip(raw[:,0],-3,3)])
    change=delta(design,state["weights"])
    if state.get("discount",True):
        change+=voice_discount(match,len(state["refs"]))
    return match,change

def voice(state,profile,text):
    samples=state.get("samples",[])
    allowed={t.casefold():t for t in profile.get("whitelist",[])}
    traits=[]
    if samples:
        features=np.array(state["refs"])
        mu=features.mean(axis=0)
        variance=max(0.,float(np.mean(features[:,3]**2+features[:,4]**2)-mu[3]**2))
        traits=[f"Average {mu[3]:.1f} words per sentence",
                f"Sentence length variance {variance:.1f} words² (SD {math.sqrt(variance):.1f} words)",
                f"About {mu[8]*100:.1f} contractions per 100 words",
                f"About {mu[11]:.1f} commas or semicolons per sentence"]
        common=Counter()
        for s in samples:
            common.update({w.casefold() for w in WORD.findall(s) if len(w)>6})
        for t,n in common.most_common(50):
            if n>=max(2,math.ceil(.30*len(samples))): allowed.setdefault(t,t)
        target=set(WORD.findall(text.casefold()))
        def relevance(s):
            terms=set(WORD.findall(s.casefold()))
            return len(terms&target)/max(1,len(terms|target))
        samples=sorted(samples,key=relevance,reverse=True)[:2]
    return dict(notes=profile.get("notes",""),whitelist=list(allowed.values()),traits=traits,snippets=[s[:240] for s in samples])
