"""Regularized ordinal experts for editorial prose and instruction responses."""
from functools import lru_cache
import numpy as np
from scipy.special import expit

@lru_cache(1)
def router_coefficients(path):
    with np.load(path,allow_pickle=False) as data:
        return data["coef"].astype("f")

@lru_cache(1)
def extent_model(path):
    import json
    model=json.loads(path.read_text(encoding="utf8"))
    if model["version"]!="SG-2.2": raise ValueError("Mismatched extent model.")
    return model["coefficients"]

def segment_stats(x,w,cut):
    """Compare two contiguous stretches of at least three sentences each."""
    x,w=np.asarray(x),np.asarray(w)
    strong=np.average(x>cut,weights=w)
    masses,sums=np.cumsum(w),np.cumsum(x*w)
    gap=fraction=high=low=0.
    for k in range(2,len(w)-3):
        left,right=masses[k],masses[-1]-masses[k]
        if min(left,right)<max(50,.2*masses[-1]):continue
        a,b=sums[k]/left,(sums[-1]-sums[k])/right
        if abs(a-b)>gap:
            gap=abs(a-b)
            high,low=max(a,b),min(a,b)
            fraction=(left if a>b else right)/masses[-1]
    return strong,gap,fraction,high,low

def blend_extent(coef,score,intensity,support,human,strong,gap,fraction,high,low):
    a,b,c,d,e,f=coef
    continuous=expit(a+b*score+(c+f*intensity)*intensity+d*support+e*strong)
    # Only trust a boundary when adjacent blocks support opposite verdicts.
    ramp=lambda x:min(1.,max(0.,5*x))
    shift=ramp(gap-.4)*ramp(.5-low)*ramp(high-.5)
    return float(min(1-.70*human,continuous*(1-shift)+shift*(support+fraction)/2))

def involvement(path,lines,score,intensity,eligible):
    valid=[l for l in lines if not l["excluded"] and l["words"]]
    if not eligible or not valid: return None,None
    words=sum(l["words"] for l in valid)
    support=sum(l["words"]*l["score"] for l in valid)/words
    human=sum(l["score"]<=.35 for l in valid)/len(valid)
    from .localize import line_model
    block=segment_stats([l["score"] for l in valid],[l["words"] for l in valid],line_model()["thresholds"]["0.05"])
    return blend_extent(extent_model(path),score,intensity,support,human,*block),support

def combine(raw, counts, cfg, genre):
    """Interpolate in log-odds, with per-component limits before length damping."""
    w = np.array(cfg["weights"])
    other = np.array(cfg["response_weights"])
    # A conservative upper weight for responses: where the two sources overlap,
    # prefer the expert with weaker evidence, not an overconfident positive.
    t = np.sqrt(genre)[:,None,None]
    theta = w[None,:,:]*(1-t) + other[None,:,:]*t
    n = np.asarray(counts,dtype=float)[:,None]
    r = n / (n + cfg["k"])
    gap = raw[:,0:1,:2] - raw[:,1:2,:2]
    hinge = np.maximum(0, gap.mean(2,keepdims=True)-1.5)
    lex = (raw[:,:,:2] * theta[:,:,1:3] + gap * theta[:,:,5:7]
           + (raw[:,2:3,:2]+4) * theta[:,:,7:9] + .5*hinge*theta[:,:,9:10])
    lex = np.clip(lex, -4., 4.)
    # Preserve human consensus even if the severity-head contrasts disagree.
    agree = raw[:,:,:2].max(axis=2) <= 0
    lex = np.where(agree[:,:,None], np.minimum(lex,0), lex)
    variance = raw[:,:,3] * theta[:,:,4]
    structure = np.clip(raw[:,:,2], -1.5, 1.5) * theta[:,:,3]
    intercept = r * theta[:,:,0]
    # Structure cannot flip a nonpositive lexical consensus into an alert.
    base = theta[:,:,0] + variance + lex.sum(2)
    bound = np.maximum(0., -base * .35)
    structure = np.where(lex.max(2)<=0, np.minimum(structure,bound), structure)
    parts = np.concatenate([lex,structure[:,:,None],variance[:,:,None]],2)*r[:,:,None]
    z = parts.sum(2)+intercept
    p = np.minimum.accumulate(expit(z),axis=1)
    if "evidence" in cfg:
        boost = agreement(raw,p,counts) @ np.asarray(cfg["evidence"])
        # Allocate the two lexical tests to their supporting evidence. Neither
        # test can trigger when both lexical scores favor the human class.
        parts[:,0,:2] += .5*boost[:,None]
        p[:,0] = expit(z[:,0]+boost)
    if "edit_contrast" in cfg:
        # A large gap between nested heads can indicate an edit. Only admit
        # corroborating lexical evidence and never promote to generation here.
        from scipy.special import logit
        light, substantial = cfg["edit_contrast"]
        a, b, c = raw[:,:,:2].mean(axis=2).T
        register = t[:,0,0]
        margin = np.maximum(
            np.where(raw[:,0,:2].max(1)>0, a-b-register-light, -np.inf),
            np.where(raw[:,0,:2].min(1)>0, a-.5*c-2*register-substantial, -np.inf),
        )
        cuts = cfg["thresholds"]
        target = np.minimum(logit(cuts["0.02"]), logit(cuts["0.05"])+2*margin)
        base = logit(p[:,0])
        extra = np.where(n[:,0]>=80, np.clip(target-base,0,1.35), 0.)
        parts[:,0,:2] += .5*extra[:,None]
        p[:,0] = np.where(extra>0, expit(base+extra), p[:,0])
    return p,parts,intercept

def agreement(raw, p, counts):
    gap = (raw[:,0,:2] - raw[:,1,:2]).mean(1)
    eligible = (np.asarray(counts)>=80) & (raw[:,0,:2].max(1)>0)
    return np.column_stack([eligible & (gap > 1.8), eligible & (p[:,2]>.5) & (p[:,0]>.65)])

def region(texts,artifact,cfg,vectorizer):
    """Classify the writing context without requiring domain information at runtime."""
    coeff = router_coefficients(artifact/"register.npz")
    z = np.zeros(len(texts),dtype=np.float64)
    for i,key in enumerate(("words","characters")):
        v = vectorizer(key).set_params(n_features=32768)
        block = v.transform(texts)
        z += block @ coeff[32768*i:32768*(i+1)]
    return expit(cfg["register_scale"]*z + cfg["register_bias"])
