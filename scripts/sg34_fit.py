"""Calibrate only on existing development groups. Freeze before token benchmark scoring."""
from scipy.optimize import Bounds,LinearConstraint,milp,minimize,least_squares
from sklearn.linear_model import LogisticRegression
from scipy.special import expit
from sg34_prompt import data,margin
from sg34_data import WORK,PRE,ROOT,REPORT,read,write,digest,sha,np,tokenize,alignment
from backend.detection.teacher34 import binary_design,type_design


def load_scores(name,rows):
    path=WORK/(name+'.token.npz')
    if sha(path)!=read(WORK/(name+'.token.json'))['sha256']:raise ValueError('Score drift')
    with np.load(path,allow_pickle=False) as f:
        if str(f['weights'])!=sha(WORK/'token.safetensors') or not np.array_equal(
            f['order'],[digest(q['text']) for q in rows]):raise ValueError('Token order')
        return f['values']


def allocate(gen,b,tier,groups,positive):
    # Integer caps, with extra BEEMO reserve. A and its cutoffs are immutable.
    caps=np.floor(np.array([g.sum() for g in groups])*[.031,.035,.04]).astype(int)
    options=[]
    for j in range(4):
        route=tier==j
        for cut in np.arange(0.,15.01,.05):
            hit=route&((gen>=0)|(b>=cut))
            fp=[int((g&hit).sum()) for g in groups]
            if any(k>cap for k,cap in zip(fp,caps)):continue
            recall=sum(w*(g&hit).sum()/g.sum() for w,g in zip([.10,.15,.38,.27,.10],positive))
            options.append([j,cut,recall-.00002*cut**2,*fp])
    arr=np.array(options)
    design=np.c_[np.eye(4)[arr[:,0].astype(int)],arr[:,3:]].T
    solution=milp(-arr[:,2],integrality=np.ones(len(arr)),bounds=Bounds(0,1),
                  constraints=LinearConstraint(design,[1]*4+[0]*3,np.r_[np.ones(4),caps]))
    if not solution.success:raise ValueError(solution.message)
    cuts=arr[solution.x>.5,1]
    hit=(gen>=0)|(b>=cuts[tier])
    return cuts.tolist(),[[int((hit&g).sum()),int(g.sum())] for g in groups+positive]


def estimate_extent(rows,values,y):
    # No severity labels or extent estimates are used by the binary classifier.
    src={q['group']:q['text'] for q in rows if q['level']==0}
    mask=np.isin(y,[1,2])
    examples=[q for q in rows if q['level'] in (1,2)]
    def words(t):return [w.group() for w in tokenize(t)]
    truth=np.array([alignment(words(src[q['group']]),words(q['text']))[1] for q in examples])
    x=np.c_[np.ones(len(truth)),values[mask,1:]]
    fit=least_squares(lambda w:x@w-truth,[0,.5,.5],bounds=([-.25,.1,.1],[.25,1.5,1.5]),loss='huber',f_scale=.08)
    if not fit.success:raise ValueError('Extent calibration')
    estimate=np.clip(x@fit.x,0,1)
    # The source provides light / moderate supervision only. Reserve >=75% for heavy
    # and count it as an exact miss when the original label is moderate.
    heavy=.75
    def utility(cut):
        light=y[mask]==1
        return .5*(estimate[light]<cut).mean()+.5*((estimate[~light]>=cut)&(estimate[~light]<heavy)).mean()
    light=max(np.arange(.04,.401,.005),key=utility)
    return fit.x.tolist(),[float(light),heavy],float(np.mean(abs(truth-estimate)))


def verify_policy():
    f=read(WORK/'freeze.json')
    if f!=read(REPORT/'v34-fit.json') or any(sha(ROOT/p)!=h for p,h in f['lineage'].items()):
        raise RuntimeError('Calibration lineage')
    return read(WORK/'policy.json')


def fit():
    if (WORK/'freeze.json').exists():raise RuntimeError('Frozen')
    rows,y,fold,a,r,z,tier,q,controls,slices=data()
    values=load_scores('cal',rows)
    s=np.load(PRE/'cal.npz')['small']
    gen=margin(read(WORK/'prompt.json'),a,s,z,r,q)
    X=binary_design(values,r)
    # Platt regression over localized scores with shrunken register intercepts.
    g=y<3
    target=(y[g]>0).astype(float)
    def objective(v):
        m=X[g]@v
        return np.logaddexp(0,m).sum()-target@m+.5*(v@v),X[g].T@(expit(m)-target)+v
    fit=minimize(objective,[0,1,0,0,0],jac=True,method='L-BFGS-B',bounds=[(None,None),(.01,10)]+[(None,None)]*3)
    if not fit.success:raise ValueError(fit.message)
    cuts,stats=allocate(gen,X@fit.x,tier,controls,slices)
    coefs,limits,mae=estimate_extent(rows,values,y)
    x=type_design(a,s,z,values)[y>0]
    center=x.mean(0)
    scale=x.std(0).clip(.01)
    kind=LogisticRegression(C=.3,class_weight='balanced',max_iter=500).fit((x-center)/scale,y[y>0]==3)
    policy=dict(detector=fit.x.tolist(),cuts=cuts,extent=coefs,boundaries=limits,
                center=center.tolist(),type=(kind.coef_[0]/scale).tolist(),intercept=float(kind.intercept_[0]),floor=False)
    write(WORK/'policy.json',policy)
    files=[WORK/k for k in ['policy.json','prompt.json','token.safetensors','token-freeze.json','cal.token.npz']]+[
        ROOT/'backend/detection/teacher34.py',ROOT/'scripts/sg34_fit.py',ROOT/'scripts/sg34_prompt.py',
        REPORT/'v34-prompt-fit.json',REPORT/'v34-prompt-audit.json',REPORT/'v34-floor.json',PRE/'development.jsonl']
    f=dict(lineage={p.relative_to(ROOT).as_posix():sha(p) for p in files},counts=stats,mae=mae,boundaries=limits,cuts=cuts)
    write(WORK/'freeze.json',f)
    write(REPORT/'v34-fit.json',f)
    print(stats,mae,limits,cuts)


if __name__=='__main__':fit()
