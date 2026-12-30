"""Cheap preflight. Only synthetic material. No downloads or training checkpoints."""
import sys
from pathlib import Path
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from sg34_data import alignment,span_ends
from sg34_diagnose import upper
from backend.detection.teacher34 import score


def test_insertion_deletion_replacement():
    a='I took the long road'.split()
    y,d=alignment(a,'I took the short road home'.split())
    assert list(y)==[0,0,0,1,0,1] and d==pytest.approx(2/6)
    y,d=alignment(a,'I took the road'.split())
    assert not y.any() and d==.2
    assert not alignment(None,a)[0].any()


def test_windows_and_tail_bound():
    assert span_ends(['a']*16).tolist()==[[0,16]]
    assert span_ends(['a']*17).tolist()==[[0,16],[1,17]]
    assert span_ends(['a']*8+['!']+['b']*9).tolist()==[[0,17],[1,18]]
    assert upper(0,126)>.005 and upper(0,597)>.005 and upper(0,598)<.005


def test_severity_cannot_create_or_veto_alert():
    n=3
    a=np.zeros((n,31))
    args=[a,np.zeros(n,int),np.zeros((n,2)),np.zeros(n,int),np.zeros((n,12)),
          np.array([1.,-1.,-1.]),np.array([.8,.10,.10])]
    policy=dict(detector=[0,1,0,0,0],cuts=[1]*4,extent=[0,1,0],boundaries=[.3,.75],
                type=[0]*8,center=[0]*8,intercept=-5.)
    def predict(v):
        t=np.array([[-3,v,v],[2,v,v],[-3,v,v]])
        return score(policy,*args,t,np.ones(n,bool),np.zeros(n,bool),np.zeros((n,4),int))
    lo,hi=predict(.1),predict(.9)
    assert np.array_equal(lo['score'],hi['score'])
    assert lo['bands'][:,0].tolist()==[1,1,0] and hi['bands'][:,0].tolist()==[6,6,0]


def test_trainable_blocks_change_on_one_synthetic_batch():
    torch=pytest.importorskip('torch')
    from sg34_tokens import TokenReader
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(743)
        head=TokenReader()
        frozen=torch.randn(2,20,384)
        original=frozen.clone()
        before={name:p.detach().clone() for name,p in head.named_parameters()}
        optimizer=torch.optim.SGD(head.parameters(),lr=.02)
        token,det,mean,aux=head(frozen,torch.ones(2,20,dtype=torch.bool),
                               torch.tensor([[[0,16],[4,20]]]*2),torch.ones(2,2,dtype=torch.bool))
        loss=token.square().mean()+det.mean()+aux.mean()+mean.mean()
        loss.backward()
        for name,p in head.named_parameters():
            assert p.grad is not None and torch.isfinite(p.grad).all(),name
        optimizer.step()
        for prefix in ('project','context','token','distance','detector_scale','detector_bias'):
            assert any(not torch.equal(before[k],p) for k,p in head.named_parameters() if k.startswith(prefix)),prefix
        assert torch.equal(frozen,original) and frozen.grad is None
