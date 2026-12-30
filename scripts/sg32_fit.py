"""Family-held-out calibration, false-alert budget search and irreversible 3.2 freeze."""
from collections import Counter
import json,sys
from pathlib import Path
import numpy as np
from scipy.special import expit, logit
from scipy.optimize import minimize,minimize_scalar,milp,Bounds,LinearConstraint
from sklearn.metrics import roc_auc_score

from sg32_split import ROOT,WORK,REPORT,read,sha,digest,lines
from sg3_clean import clean
from backend.detection.teacher32 import A_NAMES,B_NAMES,REGISTERS,MODES,style,evidence,logits,disagreement,decide

# Order: GRADTEX, BEEMO, human responses. Use a margin below the release ceilings.
LIMITS={'strict':(.028,.040,.039),'balanced':(.016,.030,.028),'conservative':(.006,.018,.018)}
OLD=('specified_prompt','topical_prompt')
BOOST=.60


def write(path,value):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf8',newline='\n')
    tmp.replace(path)


def inputs(name,rows):
    meta=read(WORK/(name+'.meta.json'))
    file=WORK/(name+'.npz')
    if sha(file)!=meta['sha256']:raise ValueError('Feature hash mismatch')
    with np.load(file,allow_pickle=False) as data:
        if not np.array_equal(data['order'],[digest(r['text']) for r in rows]):raise ValueError('Feature order changed')
        styles=np.asarray([style(clean(r['text'])) for r in rows])
        s=data['small']
        a,b,reg=evidence(data['base'],data['adapt'],data['fake'],s,styles)
    return a,b,reg,s


def fit_track(x,reg,positive,weights,monotone):
    """Weighted likelihood with nonnegative specialist effects and shrunken register intercepts."""
    mean=x.mean(axis=0)
    scale=x.std(axis=0).clip(.08)
    design=np.column_stack([np.ones(len(x)),np.eye(3)[reg],(x-mean)/scale])
    mass=weights.copy()
    for value in (True,False):
        subset=positive==value
        if not subset.any():raise ValueError('Missing track label')
        mass[subset]*=.5/mass[subset].sum()
    penalty=np.r_[0.,np.full(3,.007),np.full(x.shape[1],.001)]
    def objective(v):
        score=design@v
        return (mass@(np.logaddexp(0,score)-positive*score)+.5*(penalty*v)@v,
                design.T@(mass*(expit(score)-positive))+penalty*v)
    bounds=[(None,None)]*4+[(0,None) if j<monotone else (None,None) for j in range(x.shape[1])]
    solution=minimize(objective,np.zeros(design.shape[1]),jac=True,method='L-BFGS-B',bounds=bounds,
                      options={'gtol':1e-8,'ftol':1e-12,'maxiter':300})
    if not solution.success:raise ValueError(solution.message)
    v=solution.x
    return dict(center=mean.tolist(),scale=scale.tolist(),intercept=v[0],routes=v[1:4].tolist(),coef=v[4:].tolist())


def project(d,y):
    """Fractional logistic regression onto paired extent targets, no neural gradient."""
    def loss(v):
        z=v[0]*d+v[1]
        return float(np.mean(np.logaddexp(0,z)-y*z)+.002*v[0]**2)
    fit=minimize(loss,[.25,-1.],bounds=[(0,4),(-10,10)],method='L-BFGS-B')
    if not fit.success:raise ValueError(fit.message)
    return fit.x.tolist()


def one_fit(rows,train,a,b,reg,y):
    gen=(y==3)
    edit=(y==1)|(y==2)
    human=(y==0)
    ga=train&(gen|human)
    eb=train&(edit|human)
    old=np.array([q['scenario'] in OLD for q in rows])
    w=np.ones(len(y))
    w[old]=.60
    w[y==1]=2.3
    # Human prompt controls are scarce. Upweight them on both tracks.
    w[human&np.array([r['source'] in ('BEEMO','OASST') for r in rows])]=2.
    proj=project(b[eb,3],np.asarray([r['intensity'] for r in rows])[eb])
    x=b[eb].copy()
    x[:,3]=expit(proj[0]*x[:,3]+proj[1])
    return dict(generation=fit_track(a[ga],reg[ga],gen[ga],w[ga],len(A_NAMES)),
                editing=fit_track(x,reg[eb],edit[eb],w[eb],8),projection=proj)


def probability_fit(rows,a,b,reg,s,fold,y):
    model=dict(features=[list(A_NAMES),list(B_NAMES)],temperatures=np.ones((3,2)).tolist(),fits=[])
    margin=np.zeros((len(y),3))
    for k in range(1,5):
        train=(fold!=k)&(fold!=0)
        fit=one_fit(rows,train,a,b,reg,y)
        model['fits'].append(fit)
        h=fold==k
        margin[h]=logits(dict(model,fits=[fit]),a[h],b[h],reg[h])
    temp=np.ones((3,2))
    for k in range(3):
        for j,task in enumerate(((y==0)|(y==3),y<3)):
            use=(reg==k)&(fold!=0)&task
            z=margin[use,j]
            truth=(y[use]>0)
            if len(np.unique(truth))<2:raise ValueError('Missing calibration stratum')
            res=minimize_scalar(lambda t:np.mean(np.logaddexp(0,z/t)-truth*z/t)+.01*(t-1)**2,
                                bounds=(.40,3.),method='bounded')
            if not res.success:raise ValueError('Invalid calibration')
            temp[k,j]=res.x
    model['temperatures']=temp.tolist()
    margin[:,:2]/=temp[reg]
    hold=fold==0
    margin[hold]=logits(model,a[hold],b[hold],reg[hold])
    return model,margin


def cohorts(rows,y):
    human=y==0
    names=np.array([r['source'] for r in rows])
    prompt=np.array([r['register']=='prompt_response' for r in rows])
    scenario=np.array([r['scenario'] for r in rows])
    controls=[human&(names=='GRADTEX'),human&(names=='BEEMO'),human&prompt]
    slices=[(y==3)&np.isin(scenario,OLD),(y==3)&~np.isin(scenario,OLD),
            y==1,(y==2)&(scenario!='rewrite_style_informal'),scenario=='rewrite_style_informal']
    return controls,slices


def rates(z,cut,reg,mask,controls,slices):
    fired=z>=cut[reg]
    union=fired.any(axis=1)
    def counts(g):
        group=mask&g
        a,b=fired[group].sum(axis=0)
        return [int(a),int(b),int(fired[group].all(axis=1).sum()),int(union[group].sum()),int(group.sum())]
    return dict(control=[counts(g) for g in controls],recall=[counts(g) for g in slices])


def options(z,route,low,caps,controls,slices):
    """Candidate operating pairs. Track overlap counts once in the union budget."""
    grid=[]
    for j in range(2):
        vals=z[route,j]
        # A predeclared grid, augmented by calibration-human order statistics.
        candidates=np.unique(np.r_[low[j],np.arange(-2,9.05,.15),np.ceil(vals.max()+1),
                                  np.round(np.quantile(vals,[.6,.7,.8,.9,.95,.99]),3)])
        grid.append(candidates[candidates>=low[j]])
    a,b=grid
    i,j=np.indices((len(a),len(b)))
    hits=[]
    def union(g):
        u=z[g&route]
        # Two-dimensional empirical CDF of both tracks below their cutoffs.
        h=np.zeros((len(a)+1,len(b)+1),dtype=np.int32)
        np.add.at(h,(a.searchsorted(u[:,0],'right'),b.searchsorted(u[:,1],'right')),1)
        return len(u)-h.cumsum(axis=0).cumsum(axis=1)[:-1,:-1]
    for g in controls:hits.append(union(g))
    total=np.stack(hits,axis=2)
    feasible=(total<=caps).all(axis=2)
    gain=np.zeros_like(i,dtype=float)
    # Reward union recall and the correct specialist for each task.
    for k,(weight,g) in enumerate(zip((.17,.15,.30,.25,.13),slices,strict=True)):
        if not g.any():raise ValueError('Empty positive stratum')
        vals=z[g&route,0 if k<2 else 1]
        correct=(vals[:,None]>=(a if k<2 else b)[None,:]).sum(axis=0)
        gain+=weight*(.78*union(g)+.22*(correct[:,None] if k<2 else correct[None,:]))/g.sum()
    # Prefer less extreme changes to log odds if utility is comparable.
    gain-=.00013*(a[:,None]**2+b[None,:]**2)
    # Within one route, only the best option for any identical FP vector matters.
    keep={}
    for ix,jx in zip(i[feasible],j[feasible]):
        cost=tuple(total[ix,jx])
        value=(float(gain[ix,jx]),float(a[ix]),float(b[jx]))
        if cost not in keep or value>keep[cost]:keep[cost]=value
    return [(v[0],v[1],v[2],*k) for k,v in keep.items()]


def allocate(z,reg,mask,controls,slices,limits,minimum):
    """Multiple-choice integer program over operating points for the three registers."""
    con=[g&mask for g in controls]
    pos=[g&mask for g in slices]
    caps=np.array([int(limit*g.sum()) for g,limit in zip(con,limits,strict=True)])
    if min(g.sum() for g in con)<30:raise ValueError('Insufficient human controls')
    opts=[]
    for k in range(3):
        opts.extend((k,*r) for r in options(z,mask&(reg==k),minimum[k],caps,con,pos))
    arr=np.array(opts)
    routes=np.eye(3)[arr[:,0].astype(int)]
    A=np.column_stack([routes,arr[:,4:]]).T
    res=milp(-arr[:,1],integrality=np.ones(len(arr)),bounds=Bounds(0,1),
             constraints=LinearConstraint(A,[1,1,1,0,0,0],np.r_[1,1,1,caps]),
             options={'time_limit':30,'mip_rel_gap':1e-8})
    if not res.success:raise ValueError(res.message)
    selected=arr[res.x>.5]
    if list(selected[:,0])!=[0,1,2]:raise ValueError('Invalid allocation')
    cuts=selected[:,2:4]
    measured=rates(z,cuts,reg,mask,controls,slices)
    if any(q[3]>cap for q,cap in zip(measured['control'],caps,strict=True)):raise ValueError('Budget exceeded')
    return cuts


def frozen_fit():
    if (WORK/'freeze.json').exists() or (WORK/'test.npz').exists():raise RuntimeError('Already frozen')
    rows=list(lines(WORK/'development.jsonl'))
    meta=read(WORK/'cal.meta.json')
    if sha(WORK/'development.jsonl')!=read(REPORT/'v32-development.json')['sha256'] or meta['source']!=sha(WORK/'development.jsonl'):
        raise ValueError('Calibration changed')
    a,b,reg,s=inputs('cal',rows)
    y=np.array([r['level'] for r in rows])
    fold=np.array([r['fold'] for r in rows])
    controls,slices=cohorts(rows,y)
    model,margins=probability_fit(rows,a,b,reg,s,fold,y)
    mask=fold!=0
    z=margins[:,:2]
    cuts={}
    low=np.full((3,2),-1.2)
    for mode in MODES:
        low=allocate(z,reg,mask,controls,slices,LIMITS[mode],low)
        cuts[mode]=low.tolist()
    # A pre-specified one-sided boost must increase held-out detections, with no
    # new held-out human flags or budget breaches at any mode.
    records={}
    accept=True
    for mode in MODES:
        c=np.array(cuts[mode])
        comparison={}
        for strength in (0.,BOOST):
            adj=disagreement(z,strength)
            dev=rates(adj,c,reg,mask,controls,slices)
            val=rates(adj,c,reg,~mask,controls,slices)
            fp=((adj>=c[reg]).any(axis=1)&~mask&(y==0)).sum()
            hits=((adj>=c[reg]).any(axis=1)&~mask&(y>0)).sum()
            comparison[str(strength)]=dict(oof=dev,check=val,check_fp=int(fp),check_hits=int(hits))
        before,after=comparison.values()
        if mode=='strict':accept &= after['check_hits']>before['check_hits']
        accept &= after['check_fp']==before['check_fp']
        accept &= all(q[3]<=q[4]*cap for q,cap in zip(after['oof']['control'],LIMITS[mode],strict=True))
        records[mode]=comparison
    model.update(cutoffs=cuts,boost=BOOST if accept else 0.,version='SG-3.2 Local',license='CC BY-NC 4.0')
    decide(model,margins,reg,s,np.ones(len(y),bool),np.zeros(len(y),bool))
    write(WORK/'model.json',model)
    lineage=dict(meta['versions'])
    for name in ('scripts/sg32_split.py','scripts/sg32_fit.py','backend/detection/teacher32.py',
                 'eval/results/v32-development.json','data/sg32/cal.npz','data/sg32/development.jsonl'):
        lineage[name]=sha(ROOT/name)
    report=dict(model_sha256=sha(WORK/'model.json'),lineage=lineage,boost_accepted=bool(accept),
                limits=LIMITS,counts=records,roles=Counter(map(str,fold)),calibration_windows=meta['windows'],
                layout=['A','B','overlap','union','support'],controls=['GRADTEX','BEEMO','responses'],
                positive=['older','other generated','light','moderate excluding informal','informal style'],
                oof_auc=roc_auc_score(y[mask]>0,z[mask].max(axis=1)),
                check_auc=roc_auc_score(y[~mask]>0,z[~mask].max(axis=1)))
    write(WORK/'freeze.json',report)
    write(REPORT/'v32-fit.json',report)
    print('Frozen',report['model_sha256'],'OOF',report['oof_auc'],'held out',report['check_auc'],
          'boost',accept,records['strict'],flush=True)


if __name__=='__main__':frozen_fit()
