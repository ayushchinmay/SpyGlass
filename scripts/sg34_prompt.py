"""Independent response calibration. Never read benchmark writing or labels during fitting."""
import itertools
import numpy as np
from scipy.special import expit,logit
from scipy.optimize import minimize
from sg33_fit import development,adjusted,routing,signals,PRE,WORK as LAST,REPORT,ROOT,read,write,sha
from sg33_bfit import design,values_for
from sg34_diagnose import WORK


def data():
    rows,y,fold,a,r,z,controls,slices=development()
    old=read(LAST/'b/model.json')
    v=values_for('cal',rows)
    z[:,1]=(design(z,v)*np.array(old['reader']['fits'])[fold]).sum(1)
    tier=routing(old,a,r)
    q=adjusted(old,z,a,r)-np.array(old['cut'])[tier]
    return rows,y,fold,a,r,z,tier,q,controls,slices


def features(a,s,z):
    # Continuous register conditioning and generation cues. No detector disagreement term.
    c=a[:,6:]/10
    h=s[:,4]-s[:,1]
    return np.column_stack([z[:,0],a[:,:3],h,s[:,5:8],c,c**2])


def fit_one(x,y,train,weights):
    mean=x[train].mean(0)
    scale=x[train].std(0).clip(.08)
    X=np.column_stack([np.ones(train.sum()),(x[train]-mean)/scale])
    truth=y[train]==3
    w=weights[train].copy()
    for b in (True,False):w[truth==b]*=.5/w[truth==b].sum()
    def loss(v):
        m=X@v
        reg=.002*np.r_[0.,v[1:]]
        return w@(np.logaddexp(0,m)-truth*m)+.5*v@reg,X.T@(w*(expit(m)-truth))+reg
    res=minimize(loss,np.zeros(X.shape[1]),jac=True,method='L-BFGS-B',
                 bounds=[(None,None),(.25,None)]+[(0,None)]*4+[(None,None)]*(x.shape[1]-5))
    if not res.success:raise ValueError(res.message)
    coef=res.x[1:]/scale
    return np.r_[res.x[0]-mean@coef,coef]


def margin(policy,a,s,z,r,q,fold=None):
    if 'context' in policy:
        c=policy['context']
        x=(a[:,c['indices']]-np.array(c['center']))/np.array(c['scale'])
        change=np.clip(np.clip(x,-1.5,1.5)@c['weight'],-2.,2.)
        return np.where(r==2,q[:,0]+change-policy['shift'],q[:,0])
    X=features(a,s,z)
    X=np.column_stack([np.ones(len(a)),X])
    coef=np.array(policy['coefficients'])
    m=X@coef.mean(0) if fold is None else (X*coef[fold]).sum(1)
    # Smooth monotone margin. Non-response generation cutoffs never move.
    return np.where(r==2,(1-policy['blend'])*q[:,0]+policy['blend']*m-policy['shift'],q[:,0])


def operating(m,raw,threshold):
    # Avoid suppressing caution on strong unshifted evidence.
    gap=np.maximum(raw-m-logit(threshold),1e-7)
    slope=np.minimum(1.,(logit(.55)-logit(.30))/gap)
    return np.maximum(.30*(raw>=logit(threshold)),expit(logit(.55)+slope*m))


def fit():
    if (WORK/'prompt.json').exists():raise RuntimeError('Frozen')
    if read(REPORT/'v34-floor.json')['active']:raise RuntimeError('Floor is not approved')
    rows,y,fold,a,r,z,tier,q,controls,slices=data()
    s=np.load(PRE/'cal.npz')['small']
    x=features(a,s,z)
    protected=np.array([int(g[q.max(1)>=0].sum()) for g in controls])
    caps=np.r_[protected[:2],int(.04*controls[2].sum())]
    use=(r==2)&((y==0)|(y==3))
    candidates=[]
    for up in (1.,4.,12.,32.):
        # Label weights apply in fitting only. Actual routes never use source.
        weights=1.+(up-1.)*controls[1]
        coeff=[fit_one(x,y,use&(fold!=i),weights).tolist() for i in range(5)]
        for b in (0.,.25,.5,.75,1.):
            policy=dict(coefficients=coeff,blend=b,shift=0.,weight=up)
            m=margin(policy,a,s,z,r,q,fold)
            # Independent prompt-response cut searched only over rows routed there.
            fixed=(q[:,1]>=0)|((r!=2)&(q[:,0]>=0))
            shifts=np.arange(-4.,6.01,.025)
            def counts(g):
                vals=np.sort(m[g&(r==2)&~fixed])
                return int((g&fixed).sum())+len(vals)-np.searchsorted(vals,shifts)
            fp=np.stack([counts(g) for g in controls],1)
            good=(fp<=caps).all(1)
            if not good.any():continue
            recall=np.stack([counts(g) for g in slices[:2]],1)
            for ix in [np.where(good)[0][0]]:
                benefit=recall[ix]@[.65/slices[0].sum(),.35/slices[1].sum()]
                utility=benefit+.01*min(1.,fp[ix,2]/(.035*controls[2].sum()))-.001*b
                candidates.append((utility,dict(policy,shift=float(shifts[ix])),fp[ix],recall[ix]))
    # The logistic pilot could not improve either generation slice inside the caps.
    # Compare bounded offsets for grammatical perspective, deixis and length.
    indices=[8,14,27,6]
    fixed=(q[:,1]>=0)|((r!=2)&(q[:,0]>=0))
    active=(r==2)&~fixed
    center=a[active][:,indices].mean(0)
    scale=a[active][:,indices].std(0).clip(.01)
    for w in itertools.product([0,-.5,-1,-1.5],[0,.5,1],[0,-.5,.5],[0,-.5,-1]):
        context=dict(indices=indices,center=center.tolist(),scale=scale.tolist(),weight=w)
        trial=dict(context=context,shift=0.,blend=None,weight=None)
        m=margin(trial,a,s,z,r,q)
        # Stay 0.10 log-odds above the first disallowed human order statistic.
        cut=max(np.sort(m[g&active])[-1-int(cap-(g&fixed).sum())] for g,cap in zip(controls,caps))+.1
        hit=fixed|(active&(m>=cut))
        cost=np.array([hit[g].sum() for g in controls])
        if (cost>caps).any():continue
        hits=np.array([hit[g].sum() for g in slices[:2]])
        utility=hits@[.65/slices[0].sum(),.35/slices[1].sum()]+.01*min(1.,cost[2]/(.035*controls[2].sum()))
        candidates.append((utility,dict(trial,shift=float(cut)),cost,hits))
    _,policy,fp,recall=max(candidates,key=lambda x:x[0])
    write(WORK/'prompt.json',policy)
    pins=[LAST/'b/model.json',PRE/'model.json',PRE/'development.jsonl',PRE/'cal.npz',
          ROOT/'scripts/sg34_prompt.py',REPORT/'v34-floor.json']
    result=dict(model=sha(WORK/'prompt.json'),prior=protected.tolist(),controls=fp.tolist(),
                eligible=[int(g.sum()) for g in controls],positives=recall.tolist(),
                response_ceiling=int(max(c[2][2] for c in candidates)),blend=policy['blend'],
                shift=policy['shift'],beemo_weight=policy['weight'],lineage={p.relative_to(ROOT).as_posix():sha(p) for p in pins})
    write(REPORT/'v34-prompt-fit.json',result)
    print({k:v for k,v in result.items() if k!='lineage'})


if __name__=='__main__':fit()
