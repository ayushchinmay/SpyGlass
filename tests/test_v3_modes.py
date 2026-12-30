"""Small synthetic checks for the SG-3 decision policy and reporting denominators."""
import numpy as np
import pytest
from scipy.special import logit

from eval.v3_modes import (LIMITS, REGISTERS, choose_shifts, classify, gates, joint_margin,
                           markdown, sensitivity, summarize)


def evidence(signal, generated=True):
    shares = np.asarray([.1,.2,.7] if generated else [.6,.3,.1])
    return np.log(np.r_[1-signal, signal*shares])


def test_policy_shifts_both_heads_without_reordering_the_subtypes():
    z = np.asarray([evidence(.34), evidence(.36), evidence(.66), evidence(.24),
                    evidence(.70), evidence(.90,False), evidence(.92)])
    intensity = logit([.13,.13,.13,.50,.51,.9,.91])
    ok = np.array([True]*6+[False])
    short = np.zeros(len(ok),dtype=bool)
    b,s,x = classify(z,intensity,np.zeros(len(ok)),ok,short,True)
    assert b.tolist()==[0,1,2,2,3,2,4]
    assert s==pytest.approx([.34,.36,.66,.24,.70,.90,.92])
    assert x[3]==.50
    shift = np.full(len(ok),.85)
    b,s1,x1 = classify(z,intensity,shift,ok,short,False)
    assert np.all(s1<s) and np.all(x1<x)
    assert np.array_equal((b>0)&(b<4),ok&(joint_margin(z,intensity)>=shift))


def test_strict_short_controls_have_no_human_verdict_and_no_other_mode_can_flag_them():
    z = np.asarray([evidence(.95), evidence(.10), evidence(.95), evidence(.10)])
    ok = np.array([False]*4)
    short = np.array([True,True,False,False])
    for mode in LIMITS:
        b,_,_ = classify(z,np.zeros(4)-2,np.zeros(4),ok,short,mode=='strict')
        assert b.tolist()==([2,4,4,4] if mode=='strict' else [4,4,4,4])


def test_calibration_caps_and_monotone_offsets():
    auto = np.repeat(REGISTERS,150)
    margin = np.tile(np.arange(150)/100,3)
    human = np.tile(np.arange(150)<90,3)
    controls = [(human & (auto==name)) for name in REGISTERS]+[human]*3
    positive = [(~human & (auto==name)) for name in REGISTERS]
    previous = {}
    for limits in LIMITS.values():
        shifts,details = choose_shifts(margin,auto,controls,positive,limits,previous)
        for name,value in shifts.items():
            assert value >= previous.get(name,0)
        for group in details['controls'].values():
            assert group['alerts'] <= group['maxAlerts']
        previous = shifts
    with pytest.raises(ValueError,match='calibration humans'):
        choose_shifts(margin,auto,[~(auto==auto)]*6,positive,LIMITS['strict'],{})


def test_overall_rates_count_provisional_flags_and_do_not_hide_abstentions():
    rows = [dict(level=y, main=main, short=short, eligible=main or short, original_ok=original,
                 strict=(b,s),raw_signal=s) for y,main,short,original,b,s in
            [(0,True,False,True,0,.1),(0,False,True,True,1,.41),(1,True,False,True,2,.72),
             (3,False,False,False,4,.91),(3,False,True,False,3,.90)]]
    m = summarize(rows,'strict')
    assert m['eligible_fpr']['rate']==0 and m['overall_fpr']['rate']==.5
    assert m['original_eligibility']['fpr']['rate']==.5
    assert m['eligible_any_ai_recall']['rate']==1
    assert m['any_ai_recall']['rate']==pytest.approx(2/3)
    assert m['eligible_exact_class_recall']['rate']==.5
    assert m['exact_class_recall']['rate']==.4
    assert m['abstention']['rate']==.2 and m['eligible_abstention']['rate']==0
    assert m['provisional_alerts']==2
    assert m['raw_auc']==pytest.approx(m['auc'])
    short = summarize(rows[1:2],'strict')
    assert short['eligible_fpr']['rate'] is None
    assert short['overall_fpr']['rate']==1


def test_absent_style_set_cannot_pass_or_drop_a_column():
    checks = gates({},'strict')
    assert checks['Style imitation']['status']=='missing'
    assert checks['GRADTEX generated']['target']==.92
    assert checks['Older GPT']['target']==.80
    assert gates({},'conservative')['BEEMO human']['target']==.025
    result = markdown(dict(candidate='3c',notes=[],modes={'strict':dict(matrix={},checks=checks)}))
    lines = [line for line in result.splitlines() if line.startswith('|')]
    assert 'MISSING' in lines[-1]
    assert len({line.count('|') for line in lines})==1


def test_zero_shift_diagnostic_keeps_mode_denominators():
    rows = [dict(level=0, main=True, short=False, eligible=True,original_ok=True,
                 strict=(0,.2),unshifted=(2,.75),raw_signal=.75),
            dict(level=0, main=False, short=True, eligible=True,original_ok=False,
                 strict=(4,.1),unshifted=(1,.40),raw_signal=.4)]
    before = summarize(rows,'strict')
    pair = sensitivity({'control':rows},{'control':before})['control']
    assert pair['extra_human_alerts_eligible']==1 and pair['extra_human_alerts_all']==2
    assert pair['unshifted']['abstention']['rate']==0
    assert pair['strict']['abstention']['rate']==.5
    assert pair['strict']['overall_fpr']['k']==0
