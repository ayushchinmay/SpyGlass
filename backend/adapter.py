"""Optional rank-one adaptation of the three frozen ordinal heads, local edition only.

No transformer is fine-tuned. Global coefficients never change. The active profile
and its operator must pass independent checks before any low-rank updates apply.
"""
import hashlib
import json
import math
import numpy as np
from scipy.special import expit
from scipy.optimize import minimize
from . import ROOT, learning
from .detection.stats import ART, batch_predict, config

def fingerprint(examples):
    data=sorted((r["key"],r["label"]) for r in examples)
    return hashlib.sha256(json.dumps([config()["version"],data]).encode()).hexdigest()

def factor_changes(raw,factors):
    left,right=np.array(factors[:3]),np.array(factors[3:])
    # The adapter may only temper an existing alert, never strengthen one.
    return np.clip((raw@right)*left,-.60,0.)

def apply(ps,raw,factors):
    change=factor_changes(raw,factors)
    return np.minimum.accumulate(np.minimum(ps,expit(learning.log_odds(ps)+change)),axis=1)

def inputs(records,base):
    texts=[r["text"] for r in records]
    prior,features,raw,*_=batch_predict(texts)
    _,delta=learning.adjustment(base,raw,features)
    prior=np.minimum(prior,expit(learning.log_odds(prior)+delta[:,None]))
    types=np.array([r["label"] for r in records])
    return prior,raw,types

def estimate(ps,raw,types):
    """Fit A B with rank one using masked ordinal cross-entropy and L2 regularization."""
    known=np.ones_like(ps)
    known[:,1]=types!="assisted" # user feedback does not specify exact edit depth
    target=np.column_stack([types!="human",types=="ai",types=="ai"]).astype(float)
    frozen=learning.log_odds(ps)
    def objective(params):
        z=frozen+(raw@params[3:])*params[:3]
        return (np.sum((np.logaddexp(0,z)-z*target)*known)/len(ps)
                +.025*np.dot(params,params))
    opt=minimize(objective,[.15,.15,.15,0.,0.,0.,0.],method="L-BFGS-B",bounds=[(-1.,1.)]*7)
    if not opt.success or not np.isfinite(opt.x).all():
        raise ValueError("Adapter fit failed. Existing weights are unchanged.")
    return opt.x.tolist()

def metrics(ps,types):
    actual=types!="human"
    scores=ps[:,0]
    human=scores[~actual]
    cuts=config()["thresholds"]
    bins=np.minimum((scores*10).astype(int),9)
    return dict(ece=float(np.abs(np.bincount(bins,scores-actual)).sum()/len(scores)),
                brier=float(np.mean((scores-actual)**2)),
                fpr=float(np.mean(human>cuts["0.005"])),
                any_fpr=float(np.mean(human>cuts["0.05"])),n=len(types),human_n=len(human))

def accepted(before,after):
    return (after["ece"]<=before["ece"] and after["brier"]<=before["brier"]
            and after["fpr"]<=.005 and after["any_fpr"]<=.05)

def controls():
    root=ROOT/"eval"
    path=root/"rows/audit.jsonl"
    report=json.loads((root/"results/benchmark-v2.1.json").read_text(encoding="utf8"))
    expected=report["run"]["splits"]["audit"]["sha256"]
    if not path.is_file() or hashlib.sha256((ART/"calibration.json").read_bytes()).hexdigest()!=report["run"]["environment"]["calibration_sha256"]:
        raise ValueError("Locked SG-2.1 audit data required. See the evaluation guide.")
    with path.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=expected:
            raise ValueError("Audit file does not match the locked SG-2.1 reference.")
    with path.open(encoding="utf8") as f:
        selected=[r for line in f if (r:=json.loads(line))["source"] in ("Gutenberg","RAID")]
    if {r["source"] for r in selected}!={"Gutenberg","RAID"}: raise ValueError("Missing controls.")
    return selected

def train(examples):
    if len(examples)<500: raise ValueError("At least 500 distinct verified documents are required.")
    if min(sum((r["label"]=="human")==k for r in examples) for k in (False,True))<10:
        raise ValueError("The adapter needs verified human and machine examples for the holdout.")
    frozen=controls()
    if {r["key"] for r in examples}&{learning.key(r["text"]) for r in frozen}:
        raise ValueError("A control passage appears in this profile. Adapter training refused.")
    ordered=sorted(examples,key=lambda r:r["key"])
    k=math.ceil(len(ordered)/5)
    train_rows,held=ordered[k:],ordered[:k]
    if any(len({r["label"]=="human" for r in rows})<2 for rows in (train_rows,held)):
        raise ValueError("The frozen holdout and training partition must both contain human and machine examples.")
    base=learning.learn(train_rows)
    def gather(rows):
        batches=[inputs(rows[i:i+96],base) for i in range(0,len(rows),96)]
        return tuple(np.concatenate(column) for column in zip(*batches))
    factors=estimate(*gather(train_rows))
    checks={}
    for name,cohort in [("profile",held),("external",frozen)]:
        old,raw,types=gather(cohort)
        new=apply(old,raw,factors)
        checks[name]=[metrics(old,types),metrics(new,types)]
    ok=all(accepted(*pair) for pair in checks.values()) and checks["profile"][1]["brier"]<checks["profile"][0]["brier"]
    return dict(accepted=ok,checks=checks,identity=fingerprint(examples),factors=factors if ok else [])
