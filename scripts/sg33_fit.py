"""Fit 3.3a only on family-held-out 3.2 development evidence. No GPU or benchmark."""
import numpy as np
from scipy.optimize import minimize, milp, Bounds, LinearConstraint
from scipy.special import expit, logit
from sg32_fit import inputs,cohorts,rates,write,ROOT,WORK as PRE,REPORT,sha,read,lines,clean,logits
from backend.detection.register32 import conditioned
from backend.detection.teacher33 import design,adjusted,consensus,signals,routing
from sg32_split import BASE
from sklearn.linear_model import LogisticRegression

WORK=ROOT/'data/sg33'
LIMITS=(.031,.045,.043)


def development():
    path=PRE/'development.jsonl'
    frozen=read(REPORT/'v32-fit.json')
    if (sha(path)!=read(REPORT/'v32-development.json')['sha256'] or
        sha(PRE/'model.json')!=frozen['model_sha256'] or sha(path)!=read(PRE/'cal.meta.json')['source']
        or sha(PRE/'cal.npz')!=frozen['lineage']['data/sg32/cal.npz']):raise ValueError('Development drift')
    model=read(PRE/'model.json')
    rows=list(lines(path))
    a,b,r,s=inputs('cal',rows)
    a,b=conditioned(a,b,s,[clean(q['text']) for q in rows])
    y=np.array([q['level'] for q in rows])
    fold=np.array([q['fold'] for q in rows])
    z=logits(model,a,b,r)
    for k in range(1,5):
        h=fold==k
        z[h]=logits(dict(model,fits=[model['fits'][k-1]]),a[h],b[h],r[h])
    return rows,y,fold,a,r,z[:,:2],*cohorts(rows,y)


def register():
    # Only human training rows and their register labels. No source codes in the features.
    train=BASE/'strict/train.jsonl'
    if sha(train)!=read(REPORT/'v32-development.json')['tracked_sources']['data/sg30/strict/train.jsonl']:
        raise ValueError('Training source mismatch')
    rows=[q for q in lines(train) if q['level']==0]
    empty=np.zeros((len(rows),8))
    x,_=conditioned(empty[:,:6],empty,empty,[clean(q['text']) for q in rows])
    lr=LogisticRegression(C=1.,class_weight='balanced',max_iter=300).fit(
        design(x)[:,:23],[q['register']=='prompt_response' for q in rows])
    return dict(coef=lr.coef_[0].tolist(),bias=lr.intercept_[0])


def floor(a,r,y,fold,prompt):
    # Pooled development upper envelope after the pilot failed. The benchmark is
    # the independent verification now. No fold here is an independent check.
    d=np.maximum(a[:,0],a[:,1])
    f=a[:,2]
    controls=[prompt,(y==0)&(r==2)]
    human=controls[0]|controls[1]
    pure=y==3
    options=[]
    for cut in np.arange(5.5,9.81,.05):
        t=max(5.5,d[human&(f>=cut-.025)].max(initial=-np.inf)+.15)
        options.append((int((pure&(f>=cut)&(d>=t)).sum()),cut,t))
    n,fc,dc=max(options)
    rule=dict(active=True,fake=float(fc),desklib=float(dc))
    hits=consensus(a,rule)
    checks=[[[int((hits&g&m).sum()),int((g&m).sum())] for g in controls+[y==3]]
            for m in (fold!=0,fold==0)]
    rule['active']=bool(n and all(n0 and k/n0<.005 for k,n0 in checks[1][:2]))
    return rule,checks


def pilot(a,r,y,fold,prompt):
    # Reproduce the rejected folds 1–4 pilot, for the audit trail only.
    f=a[:,2]
    d=np.maximum(a[:,0],a[:,1])
    controls=[prompt,(y==0)&(r==2)]
    human=(controls[0]|controls[1])&(fold!=0)
    options=[]
    for cut in np.unique(np.r_[logit(.995),np.nextafter(f[human&(f>logit(.995))],np.inf)]):
        t=max(logit(.995),np.nextafter(d[human&(f>=cut)].max(initial=-np.inf),np.inf))
        options.append((int(((y==3)&(fold!=0)&(f>=cut)&(d>=t)).sum()),cut,t))
    _,fc,dc=max(options)
    hits=(f>=fc)&(d>=dc)
    return dict(tail=[[[int((hits&g&m).sum()),int((g&m).sum())] for g in controls+[y==3]]
                      for m in (fold!=0,fold==0)])


def offset(a,z,r,y,controls,j):
    # Fit bounded conditional intercepts in logit units, slope fixed at one.
    # Equal human register mass keeps the small human-response controls represented.
    use=(r==2)&(((y==3)|(y==0)) if j==0 else (y<3))
    x=design(a)[use]
    center=x.mean(0)
    x=np.column_stack([np.ones(len(x)),x-center])
    t=(y[use]>0).astype(float)
    weight=t*.5/t.sum()
    for share,g in zip((.15,.2,.15),controls):
        q=g[use]
        weight+=share*q/q.sum()
    def loss(v):
        u=z[use,j]+x@v
        penalty=.0015*np.r_[0,v[1:]]
        return weight@(np.logaddexp(0,u)-t*u)+.5*v@penalty,x.T@(weight*(expit(u)-t))+penalty
    fit=minimize(loss,np.zeros(x.shape[1]),jac=True,method='L-BFGS-B')
    if not fit.success:raise ValueError(fit.message)
    return dict(center=center.tolist(),coefficients=fit.x[1:].tolist(),bound=4.)


def allocate(v,r,controls,slices,locked=None):
    """Exact union counts at each grid point. Stage b can move B only."""
    caps=np.array([int(limit*g.sum()) for g,limit in zip(controls,LIMITS)])
    all_options=[]
    for k in range(4):
        subset=r==k
        def grid(j):
            if j==0 and locked is not None:return np.array([locked[k][0]])
            return np.arange(0.,10.01,.05)
        a,b=grid(0),grid(1)
        def count(g):
            vals=v[g&subset]
            h=np.zeros((len(a)+1,len(b)+1),dtype=np.int32)
            np.add.at(h,(a.searchsorted(vals[:,0],'right'),b.searchsorted(vals[:,1],'right')),1)
            return len(vals)-h.cumsum(0).cumsum(1)[:-1,:-1]
        costs=np.stack([count(g) for g in controls],axis=2)
        utility=np.zeros(costs.shape[:2])
        for i,(w,g) in enumerate(zip((.22,.14,.32,.22,.10),slices)):
            j=int(i>=2)
            correct=(v[g&subset,j,None]>=(a if j==0 else b)).sum(0)
            utility+=w*(.8*count(g)+.2*(correct[:,None] if j==0 else correct[None,:]))/g.sum()
        utility-=.00016*(a[:,None]**2+b[None,:]**2)
        keep={}
        for u,w in zip(*np.where((costs<=caps).all(2))):
            key=tuple(costs[u,w])
            val=(utility[u,w],a[u],b[w])
            if key not in keep or val>keep[key]:keep[key]=val
        all_options.extend((k,*val,*key) for key,val in keep.items())
    arr=np.array(all_options)
    route=np.eye(4)[arr[:,0].astype(int)]
    constraints=np.column_stack([route,arr[:,4:]]).T
    # Small preference for filling available budgets, never exceed any cap.
    gain=arr[:,1]+(arr[:,4:]/caps)@np.array([.005,.005,.035])
    def solve(target):
        return milp(-target,integrality=np.ones(len(arr)),bounds=Bounds(0,1),
                    constraints=LinearConstraint(constraints,[1,1,1,1,0,0,0],np.r_[1,1,1,1,caps]),
                    options={'time_limit':40,'mip_rel_gap':1e-8})
    ceiling=solve(arr[:,-1])
    if not ceiling.success:raise ValueError(ceiling.message)
    res=solve(gain)
    if not res.success:raise ValueError(res.message)
    cut=arr[res.x>.5,2:4]
    stats=rates(v,cut,r,np.ones(len(v),bool),controls,slices)
    stats['prompt_grid_ceiling']=round(-ceiling.fun)
    if cut.shape!=(4,2) or any(i[3]>m for i,m in zip(stats['control'],caps)):raise ValueError('Budget violation')
    return cut.tolist(),stats


def freeze(stage,policy,stats,extra,paths=()):
    dest=WORK/stage
    dest.mkdir(parents=True,exist_ok=True)
    if (dest/'freeze.json').exists():raise ValueError('Stage already frozen')
    write(dest/'model.json',policy)
    files=[PRE/'model.json',PRE/'freeze.json',PRE/'cal.npz',PRE/'development.jsonl',
           ROOT/'backend/detection/teacher33.py',ROOT/'scripts/sg33_fit.py',*paths]
    manifest=dict(model_sha256=sha(dest/'model.json'),lineage={p.relative_to(ROOT).as_posix():sha(p) for p in files},
                  limits=LIMITS,counts=stats,details=extra)
    write(dest/'freeze.json',manifest)
    write(REPORT/f'v33{stage}-fit.json',manifest)


def fit():
    rows,y,fold,a,r,z,controls,slices=development()
    rule,checks=floor(a,r,y,fold,controls[2])
    policy=dict(version='SG-3.3a Local',license='CC BY-NC 4.0',tail=rule,register=register(),
                offsets=[offset(a,z,r,y,controls,j) for j in range(2)])
    v=adjusted(policy,z,a,r)
    tier=routing(policy,a,r)
    policy['cut'],counts=allocate(v,tier,controls,slices)
    assert np.array_equal(signals(policy,z,a,r)>=.55,v>=np.array(policy['cut'])[tier])
    print('Tail',rule,checks,'cut',policy['cut'],counts,flush=True)
    freeze('a',policy,counts,dict(tail=checks,pilot=pilot(a,r,y,fold,controls[2])),
           [BASE/'strict/train.jsonl'])


if __name__=='__main__':fit()
