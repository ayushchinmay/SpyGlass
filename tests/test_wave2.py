"""Regression boundaries shared by the browser export and research inference."""

from hashlib import sha256
import numpy as np
from backend.detection import analyze, stats
from backend.detection.wave2 import combine, segment_stats, involvement


def test_structure_cannot_override_lexical_consensus():
    rng = np.random.default_rng(2026)
    raw = rng.uniform(-9, 9, size=(1024, 3, 4))
    raw[:, :, 3] = rng.uniform(0, 0.25, size=(1024, 3))
    raw[:, 0, :2] = -np.abs(raw[:, 0, :2])
    raw[:, :, 2] = 9
    p, parts, intercept = combine(raw, np.full(len(raw), 200), stats.config(), rng.random(len(raw)))
    assert np.all(p[:, 0] <= 0.5)
    assert abs(parts[:, :, 2]).max() <= 0.6
    assert np.all(np.diff(p, axis=1) <= 0)
    assert np.allclose(np.log(p[:, 0] / (1 - p[:, 0])), parts[:, 0].sum(1) + intercept[:, 0])


def test_line_endings_do_not_change_document_engines():
    sentences = [
        "The last bus left the depot just after I finished my shift.",
        "I walked the last two miles and stopped at the corner shop.",
    ] * 6
    text = [" ".join(sentences), "\r\n\r\n".join(sentences), "\n".join(sentences)]
    scores, features, raw, parts, _ = stats.batch_predict(text)
    for block in [scores, features, raw, parts]:
        assert np.allclose(block, block[0])


def test_span_boundaries_and_majority_guardrail():
    count = [20] * 14
    values = [0.14] * 12 + [0.99] * 2
    lines = [dict(excluded=False, words=w, score=s) for s, w in zip(values, count)]
    path = stats.ART / "extent.json"
    score, support = involvement(path, lines, 0.94, 0.85, True)
    assert score <= 0.40 and support < 0.30
    assert involvement(path, lines, 0.94, 0.85, False) == (None, None)
    assert segment_stats([0.1] * 3 + [0.9] * 3, [20] * 6, 0.7)[2] == 0.5
    assert segment_stats([0.1] * 3 + [0.9] * 2, [20] * 5, 0.7)[1] == 0
    assert segment_stats([0.1] * 3 + [0.9] * 3, [10] * 6, 0.7)[1] == 0


def test_release_artifacts_and_source_boundaries():
    cfg = stats.config()
    assert cfg["version"] == "SG-2.2"
    assert "MAABench" not in cfg["human_tails"] and cfg["beemo"]["test_fold"] == 4
    assert set(cfg["response_sources"]) == {
        "HuggingFaceH4/zephyr-7b-beta",
        "mistralai/Mistral-7B-Instruct-v0.1",
        "mistralai/Mixtral-8x7B-Instruct-v0.1",
    }
    for file, digest in cfg["sha256"].items():
        assert sha256((stats.ART / file).read_bytes()).hexdigest() == digest
    report = analyze("I checked the meter once before lunch.")
    assert report["involvement"] is None and report["band"] == "Inconclusive"
