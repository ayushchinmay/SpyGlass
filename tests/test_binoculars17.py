"""Exercise the optional 1.7B adapter without requiring model downloads in CI."""
import pytest
from backend.detection import neural
from backend.detection.neural.catalog import ENGINES, SNAPSHOTS


def test_pair_manifest_and_missing_install():
    engine = ENGINES['binoculars17']
    assert engine.license == 'Apache-2.0'
    assert len(engine.files) == 2
    for name in engine.files:
        model = SNAPSHOTS[name]
        assert len(model.sha256) == 64 and len(model.revision) == 40
        assert model.repo.startswith('HuggingFaceTB/SmolLM2-1.7B')
    item, = neural.evaluate(['A sample without a model.'],['binoculars17'])
    assert item['values'] == [] and item['error']


def test_ratio_and_curvature_are_independent(monkeypatch):
    def fake(texts, pair, *, large):
        assert pair and large and len(texts)==2
        return [-1., 0.5], [0.8, 1.1], [[], []]
    monkeypatch.setattr(neural,'metrics',fake)
    item, = neural.evaluate(['First document.', 'Another one.'],['binoculars17'])
    assert item['values'] == pytest.approx([1/1.8,1/2.1])
    assert item['raw'] == [0.8,1.1]
    assert item['curvatures'] == [-1.,0.5]
