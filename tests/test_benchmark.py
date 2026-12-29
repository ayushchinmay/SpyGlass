import json
import numpy as np
import pytest
from eval.metrics import rate,ece,summary
from eval.score import inspect_splits,SPLITS
from eval.overlap import signatures
from scripts.guard_splits import guard,hashes,terms


def test_heldout_groups_and_duplicate_detection(tmp_path):
    for i,name in enumerate(SPLITS):
        (tmp_path/(name+".jsonl")).write_text(json.dumps({"text":f"Entry {i}","group":str(i)}),encoding="utf8")
    assert inspect_splits(tmp_path)["test"]["rows"]==1
    path=tmp_path/"test.jsonl"
    path.write_text(json.dumps({"text":"new text","group":"0"}),encoding="utf8")
    with pytest.raises(ValueError,match="overlap"):
        inspect_splits(tmp_path)
    path.write_text(json.dumps({"text":"  Entry   0  ","group":"x"}),encoding="utf8")
    with pytest.raises(ValueError,match="duplicate"):
        inspect_splits(tmp_path)


def test_metrics_with_abstentions():
    rows=[dict(predicted=b,level=l,label=label,score=score,words=n,eligible=n>=80,intensity=score)
          for b,l,label,score,n in [(0,0,"human",.1,100),(4,0,"human",.97,20),
                                    (1,1,"assisted",.93,120),(3,3,"ai",1,200)]]
    r=summary(rows,{"0.05":.9,"0.02":.95,"0.005":.99})
    assert r["coverage"]==.75
    assert r["macro_f1_decided"]==1 and r["macro_f1"]==pytest.approx(8/9)
    assert r["fpr_any"]["n"]==2 and r["operating_points"]["0.05"]["fpr"]["n"]==1
    assert r["short_decisions"]==0
    assert ece(np.array([0,1]),np.array([0.,1.]))==0.
    assert rate(0,10)["ci95"][1]>0 and rate(0,0)["rate"] is None


def test_guard_detects_partial_reuse_at_all_offsets():
    phrase=" ".join(f"term{i}" for i in range(39))
    probe=set(hashes(terms("different start here "+phrase.upper()+" ending"),1))
    for offset in range(20):
        earlier=set(hashes(terms("start "*offset+phrase+" end"),20))
        assert earlier & probe
    assert signatures(phrase)==set()
    assert signatures(phrase+" foo")==signatures(phrase.upper()+"    foo")


def test_guard_removes_related_documents(tmp_path):
    source=tmp_path/"source"
    destination=tmp_path/"filtered"
    source.mkdir()
    phrase=" ".join(f"token{i}" for i in range(40))
    for split in SPLITS:
        records=[dict(text="unique "+split,source="demo",group=split)]
        if split=="train":
            records.append(dict(text=phrase,source="demo",group="original"))
        if split=="cal":
            records.append(dict(text="new title "+phrase,source="demo",group="revision"))
            records.append(dict(text="a related text",source="demo",group="revision"))
        (source/(split+".jsonl")).write_text("".join(json.dumps(r)+"\n" for r in records),encoding="utf8")
    guard(source,destination)
    report=json.loads((destination/"filter.json").read_text(encoding="utf8"))
    assert report["cal"]==dict(kept=1,excluded={"demo":2},excluded_groups=1)
    assert inspect_splits(destination)["cal"]["rows"]==1
