"""Check exact labels vs alerts, not a particular score for a particular writer."""
import json
from pathlib import Path
import numpy as np
from scipy.special import logit
from backend.detection import stats
from backend.detection.wave2 import combine
from eval.metrics import summary
from scripts.upgrade_wave23 import upgrade


def test_alerts_include_wrong_bucket_and_ineligible_abstention():
    rows=[dict(label=label,level=level,words=n,predicted=b,eligible=n>=80,score=.8,intensity=.6)
        for label,level,n,b in [('ai',3,90,2),('ai',3,50,4),('assisted',1,95,3),('human',0,90,0)]]
    data=summary(rows,stats.config()["thresholds"])
    assert data["any_ai_recall"]["rate"]==2/3
    assert data["ai_flag_rate"]["rate"]==.5
    assert data["eligible_ai_flag_rate"]["rate"]==1
    assert data["ai_generated_recall"]["k"]==data["assisted_exact_recall"]["k"]==0


def test_corroboration_is_bounded_and_accounted_for():
    cfg=stats.config()
    old={k:v for k,v in cfg.items() if k!="edit_contrast"}
    random=np.random.default_rng(2026)
    x=random.uniform(-9,9,(4000,3,4))
    x[:,:,3]=random.uniform(0,.25,x.shape[:2])
    n=random.integers(1,520,len(x))
    g=random.random(len(x))
    before=combine(x,n,old,g)[0]
    after,parts,bias=combine(x,n,cfg,g)
    assert np.array_equal(before[:,1:],after[:,1:])
    assert np.array_equal(before[n<80],after[n<80])
    diff=logit(after[:,0])-logit(before[:,0])
    assert 0 < diff.max() <= 1.35000001 and diff.min()>=-1e-12
    assert np.all(after[diff>0,0] <= cfg["thresholds"]["0.02"]+1e-12)
    assert np.allclose(logit(after[:,0]),bias[:,0]+parts[:,0].sum(1))
    assert np.all(np.diff(after,axis=1)<=0)


def test_upgrade_of_frozen_reference():
    text=(stats.ART/"calibration.json").read_text(encoding="utf8")
    old=json.loads(text)
    del old["edit_contrast"]
    old["version"]="SG-2.2"
    assert upgrade(json.dumps(old,indent=2)+"\n")==text==upgrade(text)
