from pathlib import Path
import sys

import numpy as np
import pytest
from scipy.special import logit

from backend.detection.teacher31 import REGISTERS,FEATURES,design,structural,decisions
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from sg31_stack import partitions,logistic,thresholds,coverage


def case(scores):
    model=dict(features=list(FEATURES),weights=[1.,0,0,0,0,0],intercept=0,
               curves={r:dict(temperature=1.,bias=0.,balanced=.7,conservative=.85) for r in REGISTERS})
    x=np.zeros((len(scores),6))
    x[:,0]=logit(scores)
    paired=np.zeros((len(scores),8))
    paired[:,0]=-1
    return [model,x,np.zeros(len(x),int),paired,np.ones(len(x),bool),np.zeros(len(x),bool)]


def test_exact_review_boundaries_and_severity():
    inputs=case([.2999,.30,.54999,.55,.65,.701,.90])
    inputs[3][-2,3]=1
    inputs[3][-1,[0,4]]=1
    raw,s,b=decisions(*inputs)
    assert np.allclose(s,raw)
    assert b['strict'].tolist()==[0,5,5,1,1,2,3]
    assert b['balanced'].tolist()==[0,5,5,5,5,2,3]
    assert b['conservative'].tolist()==[0,5,5,5,5,5,3]


def test_short_and_unsupported():
    inputs=case([.01,.01,.99,.99])
    inputs[4][:]=False
    inputs[5][1:3]=True
    _,_,b=decisions(*inputs)
    assert b['strict'].tolist()==[4,5,1,4]
    assert b['balanced'].tolist()==[4]*4


@pytest.mark.parametrize('fault',['negative','out_of_order','nonfinite','temperature','register','length'])
def test_invalid_ensemble(fault):
    args=case([.9])
    curve=args[0]['curves'][REGISTERS[0]]
    if fault=='negative':args[0]['weights'][1]=-.1
    if fault=='out_of_order':curve['conservative']=.65
    if fault=='nonfinite':args[1][0,1]=float('nan')
    if fault=='temperature':curve['temperature']=0.
    if fault=='register':args[2][0]=-1
    if fault=='length':args[5]=np.zeros(2)
    with pytest.raises(ValueError):decisions(*args)


def test_features_are_capped_and_aligned():
    a=np.array([[.7,2,1,1,2,-3,1,-2]])
    x,register=design([28],a,[-40],[1.5])
    assert np.allclose(x[0],[14,np.log(1+2/np.e),.7,0,-14,1.5])
    assert register.tolist()==[1]
    with pytest.raises(ValueError):design([np.nan],a,[1],[0])


def test_group_joins_are_transitive():
    rows=[dict(group=str(i),text=f'An example of numbered prose {i}',authors=[],prompt='') for i in range(120)]
    rows[0]['authors']=rows[1]['authors']=['same person']
    rows[1]['prompt']=rows[2]['prompt']='question'
    rows[2]['tree']=rows[3]['tree']='conversation'
    rows[3]['cluster']=rows[4]['cluster']='cluster'
    rows[4]['text']=rows[5]['text']
    a=partitions(rows)
    assert len(set(a[:6]))==1
    assert set(a)=={'stack','temperature','threshold'}
    assert np.array_equal(a,partitions(rows))


def test_monotone_meta_fit_ignores_inverted_teacher():
    x=np.tile([[1.,-1.],[-1.,1.]],(30,1))
    b=logistic(x,x[:,0]>0,.002)
    assert b[1]>0 and b[2]==0


def test_threshold_ties_and_misrouting():
    reg=np.arange(300)%3
    scores=np.round(np.linspace(-1,1,300),1)
    groups=[np.ones(300,bool),np.arange(300)<130,np.arange(300)>=130]
    op=thresholds(scores,reg,groups[0],groups,[.08,.05,.04],np.zeros(3))
    assert np.all(op>=0)
    for group,cap in zip(groups,[.08,.05,.04],strict=True):
        assert (scores[group]>=op[reg[group]]).mean()<=cap


def test_coverage_and_structure(sample):
    assert structural('An em dash — and the word maths.')==0
    assert structural('Certainly! Here are the details.\nI hope this helps.')==2
    structure,ok,short=coverage([sample,sample+'\n\nhttps://example.com','https://example.com'])
    assert ok.tolist()==[True,True,False]
    assert not short.any()
    assert structure[0]==structure[1]



def test_joint_cut_protects_unrelated_registers():
    from sg31_stack import joint_cut
    # One extreme control should not veto a whole register while the pooled budget holds.
    y=np.repeat([0,1,2,3],[300,60,60,60])
    reg=np.arange(len(y))%3
    z=np.where(y==0,-3.,1.)
    z[0]=4.
    z[[2,5,8,11,14,17,20,23,26,29]]=1.5
    all_rows=np.ones(len(y),bool)
    groups=[all_rows,np.arange(len(y))<150,reg==2]
    cuts=joint_cut(z,reg,all_rows,y,groups,[.05,.04,.04],np.zeros(3))
    assert cuts[0]==0 and cuts[1]==0 and cuts[2]>1.5
    assert np.mean(z[y>0]>=cuts[reg[y>0]])==pytest.approx(2/3)
    assert np.mean(z[y==0]>=cuts[reg[y==0]])<=.05



def test_reliability_calibration_closed_endpoint():
    from eval.v31_diagnostics import calibration
    out=calibration([0,0,1,1],[0,.25,.75,1])
    assert out['bins'][-1]['index']==9
    assert out['ece']==pytest.approx(.125)
    assert out['brier']==pytest.approx(.03125)
    with pytest.raises(ValueError):calibration([0],[np.nan])


def test_paired_deltas_bootstrap_groups():
    from eval.v31_diagnostics import difference
    rows=[('A',False,True),('A',False,True),('B',True,False)]
    result=difference(rows)
    assert result['n']==3 and result['families']==2
    assert result['delta']==pytest.approx(1/3)
    assert result['interval95']==[-1.,1.]
    assert result==difference(rows)
