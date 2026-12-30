"""Frozen inference mathematics. Severity never influences whether a document fires."""
import numpy as np
from scipy.special import expit,logit
from .teacher32 import BANDS,MODES

LABELS=(*BANDS,'Heavily AI-Assisted')


def binary_design(values,r):
    # Only token-span evidence and predicted register enter the B detector.
    return np.column_stack([np.ones(len(values)),values[:,0],np.eye(3)[r]])


def type_design(a,s,z,token):
    # This attribution is conditional on an independent any-AI call.
    return np.column_stack([z[:,0],a[:,:3],s[:,4]-s[:,2],s[:,4]-s[:,3],
                            s[:,4]-s[:,1],token[:,0]])


def score(policy,a,r,z,tier,s,gen_margin,gen_score,token,eligible,short,stable):
    n=len(r)
    if (token.shape!=(n,3) or not np.isfinite(token).all() or
        np.any((token[:,1:]<0)|(token[:,1:]>1)) or np.any(eligible&short)):
        raise ValueError('Invalid token observations')
    b=binary_design(token,r)@np.array(policy['detector'])
    delta=b-np.array(policy['cuts'])[tier]
    slope=np.minimum(1.,(logit(.55)-logit(.30))/np.maximum(b-delta,1.e-7))
    edit_score=np.maximum(.30*(b>=0),expit(logit(.55)+delta*slope))
    any_score=np.maximum(gen_score,edit_score)
    extent=np.clip(np.column_stack([np.ones(n),token[:,1:]])@policy['extent'],0,1)
    light,heavy=policy['boundaries']
    degree=np.where(extent<light,1,np.where(extent<heavy,2,6))
    kind=type_design(a,s,z,token)
    gen_type=expit((kind-policy['center'])@policy['type']+policy['intercept'])
    label=np.where(gen_type>=.5,3,degree)
    a_hit=gen_margin>=0
    b_hit=delta>=0
    pos=a_hit|b_hit
    if not np.array_equal(pos,any_score>=.55):raise ValueError('Decision drift')
    bands=[np.where(~(eligible|short),4,np.where(pos,label,np.where(short|(any_score>=.30),5,0)))]
    for j in (0,2):
        keep=((a_hit & (stable[:,j]==3))|(b_hit&np.isin(stable[:,j+1],[1,2])))
        bands.append(np.where(~eligible,4,np.where(keep,label,np.where(any_score>=.30,5,0))))
    return dict(raw=np.maximum(expit(z[:,0]),expit(b)),score=any_score,bands=np.stack(bands,axis=1),
                p_gen=gen_type,extent=extent,editing=edit_score,raw_edit=expit(b),a=a_hit,b=b_hit)
