import pytest
import numpy as np
from backend import learning, store
from backend.detection import analyze
from backend.detection.stats import ART
from eval.score import checksum, offline


def create():
    return store.create(dict(name="Methods",notes="Record observations",esl=True,whitelist=["estimator"]))["id"]


def test_no_self_confirmation_or_duplicate_learning(sample):
    with offline():
        pid=create()
        state=store.learn_event(pid,"sample",sample,"human")
        again=store.learn_event(pid,"sample","  "+sample.upper()+"\n","human")
        assert again["count"]==1 and again["version"]==state["version"]
        assert store.context(pid,sample)["refs"]==[]
        assert store.learn_event(pid,"feedback","a phrase","ai",scope="line")["count"]==1
        assert store.learn_event(pid,"feedback","a note","skip")["count"]==1
        state=store.learn_event(pid,"feedback",sample,"assisted")
        assert (state["human"],state["assisted"],state["count"])==(0,1,1)
        state=store.learn_event(pid,"rollback")
        assert (state["human"],state["assisted"],state["count"])==(1,0,1)
        assert len(store.context(pid,sample+" New information.")["refs"])==1


def test_noise_rollback_and_reset_are_local(sample):
    def hashes():
        return {p.name:checksum(p) for p in ART.glob("*") if p.is_file()}
    before_hashes=hashes()
    with offline():
        a,b=create(),create()
        original=analyze(sample)
        for i in range(20):
            source=f"I wrote entry {i} in the lab. "+sample.replace("gate","door")
            state=store.learn_event(a,"feedback",source,"human" if i%2 else "ai")
        assert state["count"]==20
        audit=state["audit"][0]
        assert audit["brier_before"] is not None and audit["brier_after"] is not None
        if state["tier"]==2:
            assert audit["brier_after"]<=audit["brier_before"]
            assert audit["fpr_after"]<=audit["fpr_before"]
        updated=analyze(sample,profile=store.context(a,sample))
        assert updated["score"]<=original["score"]
        assert analyze(sample,profile=store.context(b,sample))["score"]==original["score"]
        store.learn_event(a,"feedback","I wrote a separate document. "+sample,"human")
        store.learn_event(a,"rollback")
        restored=analyze(sample,profile=store.context(a,sample))
        assert restored["score"]==updated["score"]
        assert restored["lines"]==updated["lines"]
        assert restored["conformal"]==updated["conformal"]
        zero=store.learn_event(a,"reset")
        assert zero["count"]==0 and zero["whitelist"]==["estimator"] and zero["esl"]
        assert analyze(sample,profile=store.context(a,sample))["score"]==original["score"]
    assert hashes()==before_hashes


def test_conformal_rank_finite_sample_boundaries():
    assert learning.sets(None,.8) is None
    little={"Human":[.1]*18,"Assisted or generated":[.1]*18}
    assert set(learning.sets(little,.5)["labels"])==set(little)
    cutoff={"Human":[.1]*19,"Assisted or generated":[.1]*19}
    assert learning.sets(cutoff,.5)["labels"]==[]
    assert learning.sets(cutoff,.1)["labels"]==["Human"]
    assert learning.sets(cutoff,.99)["labels"]==["Assisted or generated"]


def test_profile_adjustment_is_one_sided():
    rng=np.random.default_rng(2026)
    x=rng.normal(size=(300,5))
    for _ in range(25):
        delta=learning.delta(x,rng.normal(size=5))
        assert np.all((-0.85<=delta)&(delta<=0))
