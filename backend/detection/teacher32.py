"""SpyGlass 3.2 frozen fusion. Two separate probability models, then an OR of operating margins."""
import re
import numpy as np
from scipy.special import expit,logit,logsumexp
from .teacher31 import structural,MODES,REGISTERS,BANDS

TRACKS=('generation','editing','union')
# The Desklib-SG31 backbone exposes a binary logit only. The editing calibrator
# learns a one-dimensional extent projection without altering that backbone.
A_NAMES=('Desklib-SG31','base Desklib','Fakespot','base agreement','adapted agreement','strong agreement')
B_NAMES=('3C edit contrast','3C involvement','3C extent','SG31 edit projection','peak','mean top two','p90',
         'cue count','peak lift','window count','sentence spread','type ratio','connectors','punctuation')
WORDS=re.compile(r"[^\W_]+(?:['’][^\W_]+)?")
SPLIT=re.compile(r'(?<=[.!?])\s+')
CONNECTORS=re.compile(r'\b(?:additionally|overall|moreover|furthermore|consequently|thus|however|ultimately|notably)\b',re.I)


def style(t):
    w=WORDS.findall(t.casefold())
    n=max(1,len(w))
    sentence=[len(s.split()) for s in SPLIT.split(t) if s]
    spread=float(np.std(sentence))/(1+np.mean(sentence)) if sentence else 0.
    return [structural(t),spread,len(set(w))/n,100*len(CONNECTORS.findall(t))/n,
            100*sum(t.count(c) for c in ',;:—!?')/n]


def evidence(base,adapt,fake,small,styles):
    s=np.asarray(small,dtype=float)
    n=len(s)
    if s.shape!=(n,12) or np.shape(styles)!=(n,5):raise ValueError('Window evidence mismatch')
    d,b,f=[np.clip(np.asarray(x,dtype=float).reshape(n),-14,14) for x in (adapt,base,fake)]
    consensus=np.minimum(b,f)
    # Positive conjunction prevents a low teacher from subtracting from another variable's coefficient.
    a=np.column_stack((d,b,f,consensus,np.minimum(d,f),np.clip(consensus-2,0,6)))
    p=np.asarray(styles)
    edit=logsumexp(s[:,2:4],axis=1)-s[:,1]
    any_ai=logsumexp(s[:,2:5],axis=1)-s[:,1]
    b_features=np.column_stack((edit,any_ai,s[:,0],d,s[:,8:11],p[:,0],s[:,8]-s[:,10],
                                np.log1p(s[:,11]),p[:,1:]))
    if (not np.isfinite(a).all() or not np.isfinite(b_features).all() or not np.isfinite(s).all()
            or np.any((s[:,8:11]<0)|(s[:,8:11]>1)) or np.any(s[:,11]<1)):
        raise ValueError('Invalid scores')
    return a,b_features,s[:,5:8].argmax(1)


def score_track(track,x,reg):
    weights=np.asarray(track['coef'])
    center=np.asarray(track['center'])
    scale=np.asarray(track['scale'])
    if (weights.shape!=(x.shape[1],) or np.any(scale<=0) or
            not np.isin(reg,np.arange(3)).all()):raise ValueError('Invalid track')
    margin=((x-center)/scale)@weights+track['intercept']+np.asarray(track['routes'])[reg]
    if not np.isfinite(margin).all():raise ValueError('Non-finite margin')
    return margin


def logits(model,a,b,reg):
    if model['features']!=[list(A_NAMES),list(B_NAMES)]:raise ValueError('Feature order')
    results=[]
    for fit in model['fits']:
        x=b.copy()
        slope,intercept=fit['projection']
        x[:,3]=expit(slope*b[:,3]+intercept)
        results.append(np.column_stack((score_track(fit['generation'],a,reg),score_track(fit['editing'],x,reg),x[:,3])))
    margin=np.mean(results,axis=0)
    # Independent register-specific positive temperature on each OOF logit.
    t=np.asarray(model['temperatures'])[reg]
    if not np.isfinite(t).all() or np.any(t<=0):raise ValueError('Invalid temperatures')
    margin[:,:2]/=t
    return margin


def disagreement(z,strength):
    """Only boost the leading high-confidence specialist. Never lower a score."""
    if strength<0:raise ValueError('Negative boost')
    p=expit(z)
    gap=np.abs(p[:,0]-p[:,1])
    strong=(p.max(axis=1)>=.70)&(gap>=.35)
    return z+strength*(p==p.max(axis=1,keepdims=True))*np.where(strong,gap,0.)[:,None]


def decide(model,margins,reg,small,eligible,short):
    n=len(margins)
    if (np.shape(margins)!=(n,3) or not np.isfinite(margins).all() or
            any(np.shape(x)!=(n,) for x in (reg,eligible,short)) or not np.isin(reg,[0,1,2]).all()):
        raise ValueError('Misaligned inputs')
    raw=margins[:,:2]
    f=disagreement(raw,model['boost'])
    # B's supervised edit extent and 3C's light/moderate contrast estimate severity.
    extent=.65*expit(small[:,0])+.25*expit(small[:,3]-small[:,2])+.10*margins[:,2]
    assist=np.where(extent<.4,1,2)
    output={key:dict(bands={}) for key in TRACKS}
    previous=None
    for mode in MODES:
        cut=np.asarray(model['cutoffs'][mode],dtype=float)
        if cut.shape!=(3,2) or not np.isfinite(cut).all() or (previous is not None and (cut<previous).any()):
            raise ValueError('Non-nested operating points')
        previous=cut
        normalized=f-cut[reg]
        usable=eligible|short if mode=='strict' else eligible
        for i,key in enumerate(TRACKS):
            delta=(normalized[:,i] if i<2 else normalized.max(axis=1))
            label=3 if i==0 else assist if i==1 else np.where(normalized[:,0]>=0,3,assist)
            score=expit(logit(.55)+delta)
            band=np.where(~usable,4,np.where(score>=.55,label,np.where(short|(score>=.30),5,0)))
            output[key]['bands'][mode]=band
            if mode=='strict':
                output[key].update(score=score,raw=expit(raw[:,i] if i<2 else raw.max(axis=1)))
    return output,extent
