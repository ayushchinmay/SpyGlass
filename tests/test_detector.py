import json
import math
import numpy as np
import pytest
from backend.detection import analyze
from backend.detection.features import WORD, fingerprint
from backend.detection.scan import windows, weights, events
from backend.detection.stats import batch_predict, config, band, BANDS
from eval.score import offline


def test_deterministic_pipeline_and_engine_arithmetic(sample):
    with offline():
        result=analyze(sample)
        events_list=list(events(sample))
    assert events_list[-1]["type"]=="result"
    assert events_list[-1]["result"]["score"]==result["score"]
    assert [e["engine"] for e in events_list if e["type"]=="engine"]==result["engines"]
    total=result["intercept"]+sum(engine["contribution"] for engine in result["engines"])
    assert 1/(1+math.exp(-total))==pytest.approx(result["score"],abs=1e-8)
    assert len(fingerprint(sample))==54
    assert sum(result["histogram"])==pytest.approx(1)
    assert result["words"]==len(WORD.findall(sample))
    json.dumps(result,allow_nan=False)


def test_prediction_matches_batch(sample):
    strings=[sample,sample*5,sample.replace("farm","boat")]
    p=batch_predict(strings)[0]
    assert np.all(np.diff(p,axis=1)<=0)
    for i,s in enumerate(strings):
        out=analyze(s)
        assert out["score"]==pytest.approx(p[i,0],abs=1e-6)
        assert out["intensity"]==pytest.approx(p[i].mean(),abs=1e-6)
        assert out["band"]==band(p[i,0],p[i].mean(),len(WORD.findall(s)))


def test_context_masks_before_scoring(sample):
    with offline():
        full=analyze(sample, context=sample)
        partial=analyze(sample, context=sample.split(".")[0]+".")
    assert full["score"]==.5 and full["band"]==BANDS[4]
    assert all(line["excluded"] and line["score"]==.5 for line in full["lines"])
    assert partial["lines"][0]["excluded"]
    assert not any(r["excluded"] for r in partial["lines"][1:])
    assert partial["warnings"]


@pytest.mark.parametrize("text",["tiny.", "🤔", "漢字"*120, "A word. "*39])
def test_uncertain_on_short_or_unsupported(text):
    out=analyze(text)
    assert out["confidence"]=="Low" and out["band"]==BANDS[4]
    assert not out["calibrated"] and out["warnings"]
    assert 0<=out["score"]<=1


def test_line_coverage_and_windows(sample):
    text=("  🧭 Dr. Bell opened the box at 7.15.\r\n\n"+sample+"\n")*4
    result=analyze(text)
    win=windows(text)
    assert len(win)>=3
    assert win[0][0]==0 and win[-1][1]==len(text)
    assert all(a<c<b<d for (a,b),(c,d) in zip(win,win[1:]))
    offset=0
    for i,line in enumerate(result["lines"]):
        a,b=line["start"],line["end"]
        assert not text[offset:a].strip()
        assert text[a:b]==line["text"] and line["index"]==i
        assert weights(a,b,win).sum()==pytest.approx(1.)
        assert line["reasons"] and 0<=line["drift"]<=1
        if line["short"]: assert line["confidence"]=="Low"
        offset=b
    assert not text[offset:].strip()


def test_model_absence_is_explicit_and_does_not_move_score(sample):
    with offline():
        prior=analyze(sample)
        out=analyze(sample,engines=["desklib","fastdetect","editlens","style"])
    assert out["warnings"]
    assert out["score"]==prior["score"]
    assert out["engines"]==prior["engines"] and out["ranks"] is None


def test_operating_points_order_and_shrinkage():
    cfg=config()
    assert 0<cfg["k"]
    assert np.all(np.array(cfg["weights"])[:,1:4]>=0)
    t=cfg["thresholds"]
    assert 0<t["0.05"]<=t["0.02"]<=t["0.005"]<=1
    assert band(1.,1.,79)==BANDS[4]
    assert band(1.,1.,180,unsupported=True)==BANDS[4]
