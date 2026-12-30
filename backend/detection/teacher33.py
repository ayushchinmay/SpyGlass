"""3.3 local operating policy. All evidence is per document, never relative to a test batch."""
import numpy as np
from scipy.special import expit, logit
from .teacher32 import MODES, TRACKS

HIT, REVIEW = .55, .30


def design(a):
    # Fixed scales from register32. Keep register/style offsets separate from teacher evidence.
    if a.ndim!=2 or a.shape[1]!=31 or not np.isfinite(a).all():
        raise ValueError('Invalid register features')
    return a[:,6:]/10


def adjusted(policy,z,a,reg):
    """Regularized, register-conditional Platt shifts. Positive slope in each raw track."""
    x=design(a)
    out=z.copy()
    for j,fit in enumerate(policy['offsets']):
        offset=(x-np.asarray(fit['center']))@np.asarray(fit['coefficients'])
        out[:,j]+=np.clip(offset,-fit['bound'],fit['bound'])*(reg==2)
    return out


def consensus(a,tail):
    # Fakespot plus at least one of the two related Desklib teachers.
    if not tail['active']:return np.zeros(len(a),bool)
    return (a[:,2]>=tail['fake']) & (np.maximum(a[:,0],a[:,1])>=tail['desklib'])


def routing(policy,a,reg):
    # A second register check splits the broad SG-3C response route into two tiers.
    fit=policy['register']
    odds=design(a)[:,:23]@np.asarray(fit['coef'])+fit['bias']
    return np.where((reg==2)&(odds>=logit(.75)),3,reg)


def signals(policy,z,a,reg):
    adjusted_z=adjusted(policy,z,a,reg)
    delta=adjusted_z-np.array(policy['cut'])[routing(policy,a,reg)]
    # Constrain the tail slope so a raw 0.90 on A or 0.50 on B always reaches review.
    # No clamping of positive scores or discontinuity at the decision boundary.
    gap=z-delta-np.array([logit(.90),0.])
    slope=np.minimum(1.,(logit(HIT)-logit(REVIEW))/np.maximum(gap,1.e-8))
    score=expit(logit(HIT)+slope*delta)
    caution=z>=np.array([logit(.90),0.])
    caution[:,0]|=consensus(a,policy['tail'])
    return np.maximum(score,REVIEW*caution)


def decide(policy,z,a,reg,extent,eligible,short,legacy):
    n=len(reg)
    if (z.shape!=(n,2) or not np.isfinite(z).all() or not np.isin(reg,[0,1,2]).all()
            or not np.isfinite(extent).all() or np.any((extent<0)|(extent>1))
            or any(v.shape!=(n,) for v in (reg,extent,eligible,short)) or (eligible&short).any()):
        raise ValueError('Misaligned policy inputs')
    scores=signals(policy,z,a,reg)
    result={}
    assist=np.where(extent<.4,1,2)
    for j,key in enumerate(TRACKS):
        p=scores[:,j] if j<2 else scores.max(1)
        label=3 if j==0 else assist if j==1 else np.where(scores[:,0]>=HIT,3,assist)
        strict=np.where(~(eligible|short),4,np.where(p>=HIT,label,np.where(short|(p>=REVIEW),5,0)))
        bands={'strict':strict}
        if j<2:
            # Bound both legacy modes by Strict. A B-only upgrade cannot change A in any mode.
            for mode in MODES[1:]:
                old=legacy[key]['bands'][mode]
                bands[mode]=np.where(~eligible,4,np.where((old>0)&(old<4)&(p>=HIT),label,
                                     np.where((old!=0)&(p>=REVIEW),5,0)))
        else:
            for mode in MODES[1:]:
                x,y=(result[k]['bands'][mode] for k in TRACKS[:2])
                bands[mode]=np.where(x==3,3,np.where((y==1)|(y==2),y,np.maximum(x,y)))
        result[key]=dict(bands=bands,score=p,raw=expit(z[:,j] if j<2 else z.max(1)))
    return result
