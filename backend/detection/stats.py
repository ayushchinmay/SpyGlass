"""Numerical inference. No GPU, pickle, hub imports or runtime fitting."""
from functools import lru_cache
import json
from pathlib import Path
import math
import numpy as np
from scipy.special import expit

from .features import fingerprint, vectorizer, WORD

ART = Path(__file__).resolve().parent / "artifacts"
BANDS = ("Human Written","Lightly AI-Assisted","Moderately AI-Assisted","AI-Generated","Inconclusive")
ENGINE_NAMES = (("words","Word patterns"),("characters","Character patterns"),("structure","Sentence structure"),("variance","Disagreement"))

@lru_cache(1)
def parameters():
    with np.load(ART/"structure.npz",allow_pickle=False) as z:
        trees=[z["t"+str(i)] for i in range(sum(k.startswith("t") for k in z.files))]
        common={k:z[k] for k in ("center","spread","baseline","initial")}
    linear=[]
    for name in ("words","characters"):
        with np.load(ART/(name+".npz"),allow_pickle=False) as z:
            linear.append((vectorizer(name),z["params"]))
    # Array of split nodes for low-latency parallel traversal.
    size=max(map(len,trees))
    table = np.zeros((len(trees),size,6))
    for i,tree in enumerate(trees): table[i,:len(tree)]=tree
    return common,linear,table

@lru_cache(1)
def config():
    return json.loads((ART/"calibration.json").read_text(encoding="utf8"))

def structure(x):
    common,_,trees = parameters()
    idx = np.zeros((len(x),len(trees)),dtype=np.int32)
    rows=np.arange(len(x))[:,None]
    cols=np.arange(len(trees))
    for _ in range(trees.shape[1]):
        nodes=trees[cols,idx]
        leaf=nodes[:,:,5].astype(bool)
        if leaf.all(): break
        left=x[rows,nodes[:,:,1].astype(int)]<=nodes[:,:,2]
        idx=np.where(leaf,idx,np.where(left,nodes[:,:,3],nodes[:,:,4])).astype(np.int32)
    return nodes[:,:,0].sum(axis=1)+common["initial"][0]

def raw_features(texts):
    """Return n x nested target x engine logits and fingerprints. Bound batches in callers."""
    _,models,_=parameters()
    x = np.array([fingerprint(t) for t in texts])
    linear=[m.transform(texts)@params[:,1:].T+params[:,0] for m,params in models]
    st=structure(x)
    base=np.stack([*linear,np.repeat(st[:,None],3,axis=1)],axis=2).astype(float)
    # Add variance as its own meta-feature, never a pseudo-probability.
    base=np.clip(base,-9,9)
    variance=np.var(expit(base),axis=2)
    return np.concatenate([base,variance[:,:,None]],axis=2),x

def meta(raw,counts,settings=None,genre=None):
    cfg=settings or config()
    if "response_weights" in cfg:
        from .wave2 import combine
        if genre is None:
            raise ValueError("Missing register estimate for SG-2.2")
        return combine(raw,counts,cfg,genre)
    w=np.array(cfg["weights"])
    r=np.asarray(counts,dtype=float)[:,None]
    r=r/(r+cfg["k"])
    pieces=raw*w[None,:,1:]*r[:,:,None]
    z=pieces.sum(axis=-1)+r*w[:,0]
    # P(any assistance), P(substantial edit or generation), P(generation).
    ps=np.minimum.accumulate(expit(z),axis=1)
    return ps,pieces,r*w[:,0]

def batch_predict(texts):
    genre=None
    if "response_weights" in config():
        from .wave2 import region
        texts=[" ".join(t.split()) for t in texts]
        genre=region(texts,ART,config(),vectorizer)
    raw,features=raw_features(texts)
    counts=[len(WORD.findall(t)) for t in texts]
    prob,pieces,intercept=meta(raw,counts,genre=genre)
    return prob,features,raw,pieces,intercept

def band(score,intensity,n,thresholds=None,unsupported=False):
    cutoffs=thresholds or config()["thresholds"]
    if n<80 or unsupported:
        return BANDS[4]
    if score>cutoffs["0.005"] and intensity>=.70: return BANDS[3]
    if thresholds is None and score>cutoffs["0.05"] and intensity>=.70: return BANDS[2]
    if score>cutoffs["0.02"] and intensity>=.46: return BANDS[2]
    if score>cutoffs["0.05"]: return BANDS[1]
    if score<=(.35 if thresholds is not None else config().get("human_max",.35)): return BANDS[0]
    return BANDS[4]

def tier(n,disagreement,decision):
    if n<80 or disagreement>.30 or decision==BANDS[4]:
        return "Low"
    return "High" if n>=220 and disagreement<.13 else "Medium"

def english_supported(text):
    letters=[c for c in text if c.isalpha()]
    if not letters or sum(c.isascii() for c in letters)<.8*len(letters): return False
    terms=WORD.findall(text.casefold())
    return len(terms)<50 or bool(set(terms)&{"a","an","the","with","is","was","we","i","who","or","what","have","had","and","of","are","but","they","their","would","should","could","be","were","you","then","for","which","that","not"})
