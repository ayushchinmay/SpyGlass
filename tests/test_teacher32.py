"""Synthetic tests for 3.2 fusion. Deliberately independent of all benchmark documents."""
from pathlib import Path
import sys
import numpy as np
import pytest
from scipy.special import logit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from backend.detection.teacher32 import decide,disagreement,evidence,MODES
from sg32_fit import allocate,options,rates,project,one_fit


def trial(p,boost=0.):
    raw=np.asarray(p)
    n=len(raw)
    margins=np.column_stack((logit(raw),np.full(n,.25)))
    model=dict(boost=boost,cutoffs={mode:np.full((3,2),logit(.55)+i*.4).tolist()
                                 for i,mode in enumerate(MODES)})
    small=np.zeros((n,12))
    small[:,0]=-3.
    return [model,margins,np.arange(n)%3,small,np.ones(n,bool),np.zeros(n,bool)]


def test_3_2_specialist_cannot_be_vetoed():
    args=trial([[.99,.01],[.01,.99],[.90,.90],[.29,.29],[.3,.15],[.1,.549999],[.55,.1]])
    out,_=decide(*args)
    assert out['union']['bands']['strict'].tolist()==[3,1,3,0,5,5,3]
    assert np.allclose(out['union']['raw'],[.99,.99,.9,.29,.30,.549999,.55])
    args[3][1,0]=2.
    assert decide(*args)[0]['union']['bands']['strict'][1]==2


def test_3_2_exact_or_and_nested_modes():
    rng=np.random.default_rng(5)
    args=trial(rng.uniform(.001,.999,(1000,2)),.6)
    out,_=decide(*args)
    previous=np.ones(1000,bool)
    for mode in MODES:
        a,b,u=(np.isin(out[k]['bands'][mode],[1,2,3]) for k in ('generation','editing','union'))
        assert np.array_equal(u,a|b)
        assert np.all(previous|~u)
        previous=u


def test_3_2_short_and_unsupported():
    args=trial([[.10,.20],[.92,.02],[.80,.80]])
    args[-2][:]=False
    args[-1][:2]=True
    out,_=decide(*args)
    assert out['union']['bands']['strict'].tolist()==[5,3,4]
    assert out['union']['bands']['balanced'].tolist()==[4,4,4]


def test_3_2_one_sided_boost():
    z=logit([[.81,.07],[.51,.48],[.12,.91],[.8,.81]])
    diff=disagreement(z,.5)-z
    assert np.array_equal(diff>0,[[True,False],[False,False],[False,True],[False,False]])
    assert np.min(diff)==0.
    with pytest.raises(ValueError):disagreement(z,-1.)


def test_3_2_peak_contract():
    s=np.array([[.7,2.,1.,1.,2.,-3.,1.,-2.,.8,.72,.65,4.]])
    a,b,r=evidence([5.],[2.],[4.],s,[[0.]*5])
    assert a[0,3]==4. and a[0,4]==2.
    assert np.allclose(b[0,4:7],[.8,.72,.65])
    assert b[0,8]==pytest.approx(.15)
    assert r[0]==1
    s[0,8]=np.inf
    with pytest.raises(ValueError):evidence([5.],[2.],[4.],s,[[0.]*5])


def test_3_2_grid_ties_and_overlaps():
    rng=np.random.default_rng(321)
    z=rng.integers(-3,4,size=(400,2))
    select=np.ones(len(z),bool)
    controls=[np.arange(400)<200,np.arange(400)%2==0,np.arange(400)%5==1]
    results=options(z,select,[-1.,0.],[200,200,80],controls,[select]*5)
    assert len(results)>10
    for _,a,b,*expected in results:
        u=(z[:,0]>=a)|(z[:,1]>=b)
        assert [int((g&u).sum()) for g in controls]==expected


def test_3_2_budget_allocation():
    rng=np.random.default_rng(222)
    z=rng.normal(size=(500,2))
    z[300:,0]+=4.
    z[300:,1]+=2.
    reg=np.arange(len(z))%3
    all_rows=np.ones(len(z),bool)
    controls=[np.arange(len(z))<300,np.arange(len(z))<150,np.arange(len(z))<100]
    positives=[np.arange(len(z))>=300]*5
    limits=[.035,.05,.05]
    cuts=allocate(z,reg,all_rows,controls,positives,limits,np.full((3,2),-1.))
    stats=rates(z,cuts,reg,all_rows,controls,positives)
    for vals,limit in zip(stats['control'],limits,strict=True):
        a,b,both,union,n=vals
        assert union==a+b-both
        assert union/n<=limit
    assert stats['recall'][0][3]>150


def test_3_2_projection_respects_direction():
    d=np.linspace(-4,4,20)
    assert project(d,np.linspace(0,.8,20))[0]>0
    assert project(d,np.linspace(.8,0,20))[0]==pytest.approx(0)



def test_3_2_gate_branches_do_not_confuse_missing_with_pass():
    from eval.v32_audit import branch
    checks={str(i):dict(status='pass') for i in range(16)}
    for name in ('Light','Assisted'):checks['Strict '+name+' any_ai']=dict(status='pass')
    assert branch(checks)=='distill'
    checks['Strict Light any_ai']['status']='fail'
    assert branch(checks)=='track-b'
    checks['Strict Assisted any_ai']['status']='fail'
    assert branch(checks)=='track-b'
    checks['0']['status']='fail'
    assert branch(checks)=='blocked'
    checks['0']['status']='missing'
    assert branch(checks)=='blocked'
    checks.pop('0')
    assert branch(checks)=='blocked'


def test_3_2_tracks_cannot_fit_on_each_others_positives():
    rng=np.random.default_rng(32)
    n=400
    train=np.arange(n)<360
    y=np.arange(n)%4
    reg=np.arange(n)%3
    a,b=rng.uniform(size=(n,6)),rng.uniform(size=(n,14))
    rows=[dict(scenario='draft',source='sample',intensity=[0,.2,.62,1][v]) for v in y]
    original=one_fit(rows,train,a,b,reg,y)
    a[(y==1)|(y==2)|~train]=1e3
    b[(y==3)|~train]=1e3
    assert original==one_fit(rows,train,a,b,reg,y)
    assert min(original['generation']['coef'])>=0


def test_3_2_frozen_prediction_feature_order():
    from backend.detection.teacher32 import logits
    with pytest.raises(ValueError,match='Feature order'):
        logits({'features':[]},None,None,None)



def test_register_features_independent_of_batch_and_case_order():
    from backend.detection.register32 import conditioned
    texts=['Do you need to leave today? If you do, check the gate.','There was an old house.','']
    small=np.arange(36,dtype=float).reshape(3,12)
    a=np.ones((3,6))
    b=np.ones((3,14))
    x,y=conditioned(a,b,small,texts)
    assert np.isfinite(x).all() and np.isfinite(y).all()
    assert np.array_equal(x[:,:6],a)
    assert np.array_equal(y[:,:14],b)
    for i in range(3):
        u,v=conditioned(a[i:i+1],b[i:i+1],small[i:i+1],texts[i:i+1])
        assert np.array_equal(x[i],u[0]) and np.array_equal(y[i],v[0])


def test_register_conditioning_has_no_cross_track_veto():
    from backend.detection.register32 import conditioned
    s=np.zeros((1,12))
    a=np.ones((1,6))
    b=np.ones((1,14))
    t=['A short reply.']
    x,y=conditioned(a,b,s,t)
    assert np.array_equal(x,conditioned(a,100*b,s,t)[0])
    assert np.array_equal(y,conditioned(100*a,b,s,t)[1])
