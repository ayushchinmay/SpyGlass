"""Metrics for a four-band classifier that can abstain."""
from collections import defaultdict
from math import sqrt

import numpy as np
from sklearn.metrics import roc_auc_score, f1_score

LABELS = ["human", "assisted", "ai"]
THREE = [0,1,1,2,3]
ALPHAS = ("0.05","0.02","0.005")


def rate(k,n):
    """Descriptive per-document 95% Wilson interval. No independence claim for related rows."""
    k, n = int(k), int(n)
    if n==0:
        return dict(k=0,n=0,rate=None,ci95=None)
    if not 0<=k<=n:
        raise ValueError("invalid proportion")
    z=1.959963984540054
    p=k/n
    denom=1+z*z/n
    mu=(p+z*z/(2*n))/denom
    delta=z*sqrt(p*(1-p)/n+z*z/(4*n*n))/denom
    return dict(k=k,n=n,rate=p,ci95=[max(0.,mu-delta),min(1.,mu+delta)])


def ece(y,s,bins=10):
    """Equal-width ECE, retaining both edges including exactly one."""
    if not len(y): return None
    groups = np.minimum((s*bins).astype(int),bins-1)
    return float(sum(abs(np.sum((s-y)[groups==i])) for i in range(bins))/len(y))


def group(rows,key):
    d = defaultdict(list)
    for row in rows: d[str(row[key] or "unspecified")].append(row)
    return dict(sorted(d.items()))


def operating_points(y,eligible,s,thresholds):
    h, m = eligible&(y==0),eligible&(y!=0)
    points={}
    for a in ALPHAS:
        predicted = s>thresholds[a]
        points[a]=dict(threshold=thresholds[a], fpr=rate((h&predicted).sum(),h.sum()),
                       tpr=rate((m&predicted).sum(),m.sum()))
    return points


def summary(rows,thresholds,detailed=True):
    """Include all samples in coverage, Brier, ECE, AUC and strict macro F1."""
    if not rows: return {"n":0}
    y=np.array([LABELS.index(r["label"]) for r in rows])
    s=np.array([r["score"] for r in rows])
    bands=np.array([r["predicted"] for r in rows])
    prediction=np.array(THREE)[bands]
    eligible=np.array([r["eligible"] for r in rows])
    positive=(prediction==1)|(prediction==2)
    human=(y==0)
    ai=(y==2)
    assisted=(y==1)
    decisions=(prediction!=3)
    binary=(y!=0).astype(int)
    out=dict(n=len(rows),eligible=int(eligible.sum()),coverage=float(decisions.mean()),
             mean_score=float(s.mean()),median_score=float(np.median(s)),
             mean_intensity=float(np.mean([r["intensity"] for r in rows])),
             fpr_any=rate((positive&human).sum(),human.sum()),
             fpr_generated=rate(((prediction==2)&human).sum(),human.sum()),
             assisted_flag_rate=rate((positive&assisted).sum(),assisted.sum()),
             assisted_exact_recall=rate(((prediction==1)&assisted).sum(),assisted.sum()),
             any_ai_recall=rate((positive&~human).sum(),(~human).sum()),
             eligible_assisted_flag_rate=rate((positive&assisted&eligible).sum(),(assisted&eligible).sum()),
             eligible_ai_flag_rate=rate((positive&ai&eligible).sum(),(ai&eligible).sum()),
             ai_flag_rate=rate((positive&ai).sum(),ai.sum()),
             ai_generated_recall=rate(((prediction==2)&ai).sum(),ai.sum()))
    if not detailed: return out
    def macro(mask):
        if len(set(y[mask]))<3: return None
        return float(f1_score(y[mask],prediction[mask],labels=[0,1,2],average="macro",zero_division=0))
    def auc(mask):
        if len(set(binary[mask]))<2: return None
        return float(roc_auc_score(binary[mask],s[mask]))
    matrix=np.zeros((3,4),int)
    np.add.at(matrix,(y,prediction),1)
    by_level=np.zeros((4,5),int)
    np.add.at(by_level,([r["level"] for r in rows],bands),1)
    full=np.ones(len(y),bool)
    out.update(
        confusion=matrix.tolist(),proxy_level_confusion=by_level.tolist(),
        auc_any=auc(full),auc_human_vs_ai=auc(human|ai),auc_human_vs_assisted=auc(human|assisted),
        ece_10=ece(binary,s),brier=float(np.mean((binary-s)**2)),
        macro_f1=macro(full),macro_f1_decided=macro(decisions),
        operating_points=operating_points(y,eligible,s,thresholds),
        short_n=int(sum(r["words"]<80 for r in rows)),
        short_decisions=int(sum(r["words"]<80 and r["predicted"]!=4 for r in rows)),
    )
    return out


def difference(learner,reference):
    """Absolute difference with a Newcombe-Wilson unpaired interval."""
    a,b=learner["rate"],reference["rate"]
    if a is None or b is None: return None
    d=a-b
    la,ua=learner["ci95"]
    lb,ub=reference["ci95"]
    return dict(gap=d,ci95=[d-sqrt((a-la)**2+(ub-b)**2),d+sqrt((ua-a)**2+(b-lb)**2)])


def fairness(rows,thresholds):
    h=[r for r in rows if r["label"]=="human" and r["source"]=="Liang"]
    a=summary([r for r in h if r["esl"] is True],thresholds)
    b=summary([r for r in h if r["esl"] is False],thresholds)
    if not a["n"] or not b["n"]: return None
    return dict(TOEFL=a,US_Grade8=b,
                any_gap=difference(a["fpr_any"],b["fpr_any"]),
                generated_gap=difference(a["fpr_generated"],b["fpr_generated"]),
                eligible_gaps={k:difference(a["operating_points"][k]["fpr"],b["operating_points"][k]["fpr"]) for k in ALPHAS})
