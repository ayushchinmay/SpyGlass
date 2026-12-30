"""Synthetic guardrails. No local weights or private prose needed."""
import sys
from pathlib import Path
import numpy as np
import pytest
from scipy.special import logit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from backend.detection.teacher33 import consensus,signals,decide
from backend.detection.teacher32 import MODES,TRACKS
from eval.v33_audit import branch
from sg33_fit import allocate


def fixture(n):
    policy=dict(offsets=[dict(center=[0.]*25,coefficients=[0.]*25,bound=4.)]*2,
                tail=dict(active=True,fake=7.,desklib=9.),cut=[[5.,2.]]*4,
                register=dict(coef=[0.]*23,bias=-1.))
    a=np.zeros((n,31))
    legacy={k:dict(bands={m:np.ones(n,dtype=int) for m in MODES}) for k in TRACKS}
    more=[np.arange(n)%3,np.full(n,.2),np.ones(n,bool),np.zeros(n,bool),legacy]
    return policy,a,more


def test_floor_needs_independent_families():
    p,a,args=fixture(5)
    a[:,:3]=[[10,10,0],[10,0,8],[0,9,7],[0,0,10],[8,8,8]]
    assert consensus(a,p['tail']).tolist()==[False,True,True,False,False]
    out=decide(p,np.full((5,2),-2.),a,*args)
    assert out['union']['bands']['strict'].tolist()==[0,5,5,0,0]
    p['tail']['active']=False
    assert not consensus(a,p['tail']).any()


def test_monotone_tail_and_distinct_review_thresholds():
    p,a,args=fixture(501)
    x=logit(np.linspace(.9,.999,501))
    s=signals(p,np.c_[x,x],a,args[0])
    assert np.all(np.diff(s,axis=0)>0)
    p,a,args=fixture(7)
    z=np.array([[logit(.9),-5],[-6,0],[-4,-1],[5,-9],[0,2],[5,2],[0,4]])
    args[1][-1]=.75
    out=decide(p,z,a,*args)
    assert out['union']['bands']['strict'].tolist()==[5,5,0,3,1,3,2]
    for mode in MODES:
        x,y,u=(np.isin(out[k]['bands'][mode],[1,2,3]) for k in TRACKS)
        assert np.array_equal(u,x|y)


def test_short_and_unusable():
    p,a,args=fixture(3)
    args[2][:]=False
    args[3][:2]=True
    out=decide(p,np.array([[-9,-9],[8,8],[8,8.]]),a,*args)
    assert out['union']['bands']['strict'].tolist()==[5,3,4]
    assert out['union']['bands']['conservative'].tolist()==[4,4,4]
    with pytest.raises(ValueError):decide(p,np.full((3,2),np.nan),a,*args)


def test_branch_protects_generation_and_floor_gate():
    checks={str(i):dict(status='pass') for i in range(17)}
    assert branch('a',checks,True)=='blocked'
    checks['Strict Light any_ai']=dict(status='pass')
    assert branch('a',checks,True)=='distill'
    assert branch('a',checks,False)=='blocked'
    checks['Strict Light any_ai']['status']='fail'
    assert branch('a',checks,False)=='track-b'
    assert branch('b',checks,True)=='blocked'


def test_locked_a_and_union_budget():
    rng=np.random.default_rng(33)
    idx=np.arange(800)
    z=rng.normal(size=(800,2))
    groups=[idx<200,(idx>=200)&(idx<400),idx<400]
    cut,stats=allocate(z,idx%4,groups,[(idx>=400)&(idx%5==k) for k in range(5)],locked=[[3.,0.]]*4)
    assert np.all(np.array(cut)[:,0]==3.)
    for row,cap in zip(stats['control'],[.031,.045,.043]):
        a,b,both,union,n=row
        assert union==a+b-both and union/n<=cap


def test_continuous_diff_and_deletion_alignment():
    pytest.importorskip('torch')
    from sg33_mil import changes,local_targets
    src=list(range(250))
    dst=src.copy()
    dst[199]=1000
    frac,targets=local_targets(dst,src)
    assert frac==1/250 and targets[0]==0 and targets[1]>0
    frac,counts=changes(src,src[:200])
    assert frac==.2 and counts[-1]==50


def test_private_readout_updates_without_touching_backbone():
    torch=pytest.importorskip('torch')
    from sg33_mil import Reader
    base=torch.nn.Module()
    base.pool=torch.nn.Sequential(torch.nn.LayerNorm(768),torch.nn.Linear(768,384),torch.nn.GELU())
    base.classes=torch.nn.Linear(384,4)
    base.extent=torch.nn.Linear(384,1)
    base.requires_grad_(False)
    head=Reader(base).requires_grad_(True)
    assert not any(p.requires_grad for p in base.parameters())
    x=torch.randn(2,3,768)
    mask=torch.tensor([[True,False,False],[True,True,True]])
    score,extent,window,edits=head(x,mask)
    assert torch.isclose(score[0],window[0,0]) and torch.isclose(extent[0],edits[0,0])
    top=window[1].topk(2).values
    assert torch.isclose(score[1],top[0]*.5+top[1]*.25+window[1].mean()*.25)
    assert torch.all((extent>0)&(extent<1))
    (score+extent).sum().backward()
    assert head.pool[1].weight.grad.abs().sum()>0
    assert all(p.grad is None for p in base.parameters())


def test_b_calibration_leaves_a_identical():
    from sg33_bfit import apply_b
    policy={'reader':{'fits':[[.1,.25,.75,.20,.05]]*5}}
    z=np.array([[1.,2.],[-1.,3.]])
    values=np.array([[.55,.09,.9],[1.,.57,1.4]])
    result,extent=apply_b(policy,z,values)
    assert np.array_equal(result[:,0],z[:,0])
    assert not np.array_equal(result[:,1],z[:,1])
    assert np.array_equal(extent,values[:,1])
    assert np.array_equal(z,[[1.,2.],[-1.,3.]])
