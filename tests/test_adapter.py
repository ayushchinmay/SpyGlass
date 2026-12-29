"""Regression guards for the opt-in research adapter. No evaluation data needed."""
import numpy as np
import pytest
from backend import adapter, store
from eval.score import offline


def test_training_refuses_small_or_one_class_profile():
    with offline(), pytest.raises(ValueError, match="500"):
        adapter.train([])
    with offline(), pytest.raises(ValueError, match="human and machine"):
        adapter.train([dict(label="human", key=str(i)) for i in range(500)])


def test_gates_and_ordinal_ordering():
    baseline = dict(brier=.1, ece=.09, fpr=.002, any_fpr=.03)
    assert adapter.accepted(baseline, baseline)
    for field, value in dict(brier=.11, ece=.1, fpr=.006, any_fpr=.06).items():
        assert not adapter.accepted(baseline, {**baseline, field:value})
    rng = np.random.default_rng(56)
    raw = rng.normal(size=(80, 3, 4))
    prior = np.sort(rng.random((80, 3)), axis=1)[:, ::-1]
    for _ in range(10):
        updated = adapter.apply(prior, raw, rng.normal(size=7))
        assert (updated <= prior).all()
        assert (np.diff(updated, axis=1) <= 0).all()


def test_injected_candidate_requires_acceptance_and_exact_references(monkeypatch, sample):
    allowed = False
    def mock_fit(refs):
        metrics = dict(brier=.12, fpr=.01)
        return dict(identity=adapter.fingerprint(refs), accepted=allowed,
                    factors=[.2]*7, checks={"profile":[metrics, metrics]})
    monkeypatch.setattr(adapter, "train", mock_fit)
    with offline():
        pid = store.create(dict(name="Example", notes="", esl=False, whitelist=[]))["id"]
        store.learn_event(pid, "sample", sample, "human")
        other = "A new text. " + sample
        store.train_adapter(pid)
        assert not store.context(pid, other).get("adapter")
        allowed = True
        store.train_adapter(pid)
        assert store.context(pid, other)["tier"] == 3
        assert store.context(pid, other)["calibration"] is None
        assert not store.context(pid, sample).get("adapter")
        store.learn_event(pid, "sample", other, "ai")
        assert not store.context(pid, "test").get("adapter")
        store.learn_event(pid, "rollback")
        assert store.context(pid, "test")["tier"] == 3
        store.learn_event(pid, "rollback")
        assert not store.context(pid, "test").get("adapter")
