"""Shared arithmetic for the local SpyGlass 3.1 teacher. Never loads user writing from disk."""
from __future__ import annotations
import re
import numpy as np
from scipy.special import expit,logsumexp

REGISTERS=('narrative_prose','professional_writing','prompt_response')
MODES=('strict','balanced','conservative')
BANDS=('Human Written','Lightly AI-Assisted','Moderately AI-Assisted','AI-Generated','Inconclusive','Possible AI / Review')
FEATURES=('Desklib-SG31','SG-3C any AI','SG-3C edit intensity','SG-3C generation','Fakespot RoBERTa','Structural cues')
LEAD=re.compile(r'^\s*(?:certainly|absolutely|of course|sure)[!,.:]\s+(?:here|below|let|I\b)',re.I)
SECTION=re.compile(r'(?m)^\s{0,4}(?:#{1,4}\s+|\d+[.)]\s+\*\*|[-*]\s+\*\*)')
OUTRO=re.compile(r'\b(?:let me know if you(?:.d| would) like|I hope this helps|feel free to ask|would you like me to)\b',re.I)
LINKER=re.compile(r'(?im)(?:^|[.!?]\s+)(?:furthermore|additionally|moreover|in conclusion|in summary|ultimately),')
STRUCTURE_VERSION='reply-boundaries-v1'


def structural(text):
    """Bound evidence to explicit reply framing or multiple formatting patterns."""
    lead=bool(LEAD.search(text))
    conclusion=bool(OUTRO.search(text[-325:]))
    headings=len(SECTION.findall(text))>=3
    markers=len(LINKER.findall(text))>=3
    return float(lead)+float(conclusion)+float(headings and (markers or lead or conclusion))+.5*float(markers)


def design(desklib,paired,fakespot,structure):
    x=np.asarray(paired,dtype=np.float64)
    if x.ndim!=2 or x.shape[1]!=8:raise ValueError('Expected eight paired logits')
    X=np.column_stack([desklib,logsumexp(x[:,2:5],axis=1)-x[:,1],x[:,0],x[:,4]-x[:,1],
                       fakespot,structure])
    if not np.isfinite(X).all():raise ValueError('Missing or invalid teacher evidence')
    return np.clip(X,-14,14),x[:,5:].argmax(axis=1)


def decisions(model,X,register,paired,eligible,short):
    """Review is neither a human verdict nor a positive detection."""
    if model['features']!=list(FEATURES):raise ValueError('Feature order changed')
    weights=np.asarray(model['weights'])
    X=np.asarray(X,dtype=float)
    n=len(X)
    if (X.shape!=(n,len(FEATURES)) or weights.shape!=(len(FEATURES),) or
            np.shape(paired)!=(n,8) or any(np.shape(v)!=(n,) for v in (register,eligible,short))):
        raise ValueError('Missing or misaligned inputs')
    if not np.isin(register,np.arange(len(REGISTERS))).all():raise ValueError('Unknown register')
    if (weights<0).any() or not np.isfinite(weights).all():raise ValueError('Invalid ensemble weights')
    margin=X@weights+model['intercept']
    raw=expit(margin)
    policy=[model['curves'][REGISTERS[i]] for i in register]
    temp=np.asarray([c['temperature'] for c in policy])
    offset=np.asarray([c['bias'] for c in policy])
    if not np.isfinite([margin,temp,offset]).all() or not (temp>0).all():
        raise ValueError('Invalid calibration')
    score=expit(margin/temp+offset)
    # Severity is a separate estimate from binary involvement.
    x=np.asarray(paired)
    subtype=1+x[:,2:5].argmax(axis=1)
    severity=np.select([(subtype==3)&(x[:,0]>=0),(subtype>=2)|(x[:,0]>=0)], [3,2],default=1)
    bands={}
    previous=.55
    for mode in MODES:
        cutoff=.55 if mode=='strict' else np.asarray([c[mode] for c in policy])
        if np.any(np.asarray(cutoff)<previous) or not np.isfinite(cutoff).all() or np.any(np.asarray(cutoff)>1):
            raise ValueError('Mode order')
        previous=cutoff
        valid=np.asarray(eligible,dtype=bool)
        brief=np.asarray(short,dtype=bool) if mode=='strict' else np.zeros_like(valid)
        bands[mode]=np.where(~(valid|brief),4,np.where(score>=cutoff,severity,
                    np.where((score>=.30)|brief,5,0)))
    return raw,score,bands
