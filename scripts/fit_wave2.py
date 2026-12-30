"""Fit the noncommercial SG-2.2 preview. BEEMO test groups never enter training."""

import sys
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval.score import offline, inspect_splits, checksum
from backend.detection import stats as st
from backend.detection.features import WORD
from backend.detection.wave2 import combine, agreement
import numpy as np
from scipy.special import expit

D = ROOT / "data/sg22"
D.mkdir(exist_ok=True, parents=True)


def rows(key):
    if key not in ("cal", "fit", "audit"):
        raise ValueError(key)
    with (ROOT / "eval/rows" / (key + ".jsonl")).open(encoding="utf8") as f:
        return [
            r for line in f if (r := json.loads(line)) and (key != "audit" or r["source"] == "BEEMO")
        ]


def flatten(t):
    return " ".join(t.split())


def obtain(k):
    if k not in ("fit", "cal", "audit"):
        raise ValueError(k)
    f = D / (k + "-neutral.npz")
    if f.exists():
        return dict(np.load(f))
    R = rows(k)
    model = []
    for j in range(0, len(R), 384):
        model.append(st.raw_features([flatten(t["text"]) for t in R[j : j + 384]]))
    raw, feat = [np.concatenate(m) for m in zip(*model)]
    np.savez(
        f,
        raw=raw,
        feat=feat,
        n=[len(WORD.findall(t["text"])) for t in R],
        y=[t["level"] for t in R],
        s=[t["source"] for t in R],
        g=[int(t["group"][:8], 16) % 5 for t in R],
        d=[t["domain"] for t in R],
        a=[t["scenario"] for t in R],
    )
    return dict(np.load(f))


def getX(k):
    from scipy.sparse import save_npz, load_npz, hstack
    from sklearn.feature_extraction.text import HashingVectorizer

    file = D / (k + "-vectors.npz")
    if file.is_file():
        return load_npz(file)
    r = rows(k)
    texts = [flatten(t["text"]) for t in r]
    Z = []
    for name in ("words", "characters"):
        v = st.vectorizer(name).set_params(n_features=2**15)
        Z.append(v.transform(texts))
    z = hstack(Z, format="csr")
    save_npz(file, z, compressed=False)
    return z


from scipy.optimize import minimize
from sklearn.linear_model import SGDClassifier


def router(X, T):
    a = SGDClassifier(
        loss="log_loss",
        alpha=0.00003,
        max_iter=25,
        tol=None,
        average=True,
        random_state=712,
        class_weight="balanced",
    ).fit(X, T)
    scale = np.max(abs(a.coef_)) / 127
    return np.rint(a.coef_[0] / scale).astype("int8"), scale, a.intercept_[0]


def ft(X, router):
    coef, scale, bias = router
    return expit(np.asarray(X.astype("d") @ coef.astype("d")) * scale + bias)


def balanced(b):
    y, s, d = b["y"], b["s"], b["d"]
    w = np.zeros(len(y))
    for category in sorted(set(s)):
        for level, p in enumerate(
            [0.5, 0.075, 0.295, 0.13] if category == "GRADTEX" else [0.5, 0, 0, 0.5]
        ):
            mask = (s == category) & (y == level)
            if not mask.any():
                continue
            weight = {
                "Ghostbuster": 0.10,
                "SciDet": 0.11,
                "Books-2": 0.055,
                "GRADTEX": 0.68,
                "OASST": 0.055,
            }[category]
            wh = np.ones(mask.sum())
            if category == "GRADTEX":
                unique, ix, count = np.unique(d[mask], return_inverse=True, return_counts=True)
                wh = 1 / np.sqrt(count[ix])
            w[mask] = wh / wh.sum() * weight * p
    return w / w.sum()


def fit(b, task=False):
    x, y, n = b["raw"], b["y"], b["n"]
    w = balanced(b) if not task else np.where(y == 0, 0.55 / (y == 0).sum(), 0.45 / (y != 0).sum())
    r = (n / (n + 18))[:, None]
    params = []
    for j in range(3):
        # Per-head evidence, mild-vs-substantial contrasts, generation terms
        # centered near the reference logit and a hinge for larger edit gaps.
        features = np.column_stack(
            [
                np.ones(len(x)),
                x[:, j, :2],
                np.clip(x[:, j, 2], -1.5, 1.5),
                x[:, j, 3],
                x[:, 0, :2] - x[:, 1, :2],
                x[:, 2, :2] + 4,
                np.maximum(0, (x[:, 0, :2] - x[:, 1, :2]).mean(1) - 1.5),
            ]
        )
        features = features * r
        if j == 2:
            features[:, -3:] = 0

        def loss(theta):
            z = features @ theta
            target = y > j
            penalty = 0.001 if not task else 0.005
            return (
                (np.logaddexp(0, z) - target * z) @ w + penalty * np.sum(theta[1:] ** 2),
                features.T @ ((expit(z) - target) * w) + 2 * penalty * np.r_[0, theta[1:]],
            )

        opt = minimize(
            loss,
            [-0.1, 0.5, 0.5, 0.4, 0, 0, 0, 0, 0, 0],
            method="L-BFGS-B",
            jac=True,
            bounds=[
                (-8, 0 if j == 0 else 8),
                (0, 3),
                (0, 3),
                (0, 0.40),
                (-3, 0),
                (-1, 1),
                (-1, 1),
                (-1, 1),
                (-1, 1),
                (0, 5),
            ],
            options=dict(maxiter=400, ftol=1e-13),
        )
        if not opt.success:
            raise RuntimeError(opt.message)
        params.append(opt.x.tolist())
    return np.array(params)


def split(b, i):
    return {k: v[i] for k, v in b.items()}


def cuts(b, ps, catalog):
    domain = np.where(np.isin(b["s"], ["ELLIPSE", "GRADTEX", "BEEMO"]), b["s"], "external")
    for source in sorted(set(domain)):
        human = np.sort(ps[(domain == source) & (b["y"] == 0) & (b["n"] >= 80), 0])
        report = catalog[str(source)] = {"n": len(human)}
        for alpha in [0.05, 0.02, 0.005]:
            risk = 0.04 if source == "BEEMO" and alpha == 0.05 else alpha
            idx = int(np.ceil((len(human) + 1) * (1 - risk))) - 1
            report[str(alpha)] = float(human[idx]) if idx < len(human) else 1.0


# No Robots human answers are CC BY-NC. Only use the listed MIT/Apache
# generators and their expert rewrites. Group by prompt before separating folds.
SOURCES = {
    "HuggingFaceH4/zephyr-7b-beta",
    "mistralai/Mistral-7B-Instruct-v0.1",
    "mistralai/Mixtral-8x7B-Instruct-v0.1",
}


def main():
    splits = inspect_splits()
    base = json.loads((ROOT / "eval/results/benchmark-v2.1.json").read_text(encoding="utf8"))
    if splits != base["run"]["splits"]:
        raise ValueError("Evaluation corpus has changed.")
    cfg_old = json.loads((st.ART / "calibration.json").read_text(encoding="utf8"))
    for key in ("characters.npz", "words.npz", "structure.npz"):
        if checksum(st.ART / key) != cfg_old["sha256"][key]:
            raise ValueError(key)
    from scipy.sparse import vstack

    a, c, b = map(obtain, ("fit", "cal", "audit"))
    x, xc, xb = map(getX, ("fit", "cal", "audit"))
    items = rows("audit")
    allowed = np.array([r["label"] == "human" or r["generator"] in SOURCES for r in items])
    assert np.array_equal([int(r["group"][:8], 16) % 5 for r in items], b["g"])
    assert np.array_equal([r["level"] for r in items], b["y"])
    train = (b["g"] < 3) & allowed
    reference = (b["g"] == 3) & (b["y"] == 0)
    gate = router(vstack([x, xb[train]]), np.r_[np.zeros(len(a["n"])), np.ones(train.sum())])
    directory = st.ART
    np.savez_compressed(directory / "register.npz", coef=gate[0])
    cfg = dict(
        version="SG-2.2",
        k=18,
        human_max=0.5,
        fit_rows=len(a["n"]),
        response_sources=sorted(SOURCES),
        beemo=dict(test_fold=4, cal_fold=3, fit_n=int(train.sum()), cal_n=int(reference.sum())),
        register_scale=float(gate[1]),
        register_bias=float(gate[2]),
        weights=fit(a).tolist(),
        response_weights=fit(split(b, train), True).tolist(),
        human_tails={},
    )
    # Constrained secondary evidence, estimated on the fit partition only.
    prior = combine(a["raw"], a["n"], cfg, ft(x, gate))[0]
    extra = agreement(a["raw"], prior, a["n"])
    offset = np.log(prior[:, 0] / (1 - prior[:, 0]))

    def loss(coef):
        z = offset + extra @ coef
        return np.sum(np.logaddexp(0, z) - (a["y"] > 0) * z) + 0.25 * (coef @ coef)

    result = minimize(loss, [0.0, 0.0], bounds=[(0, 2), (0, 2)], tol=1.0e-8)
    if not result.success:
        raise ValueError(result.message)
    cfg["evidence"] = result.x.tolist()
    p = combine(c["raw"], c["n"], cfg, ft(xc, gate))[0]
    cuts(c, p, cfg["human_tails"])
    ref = split(b, reference)
    cuts(ref, combine(ref["raw"], ref["n"], cfg, ft(xb[reference], gate))[0], cfg["human_tails"])
    cfg["thresholds"] = {
        str(q): max(part[str(q)] for part in cfg["human_tails"].values()) for q in [0.05, 0.02, 0.005]
    }
    cfg["sha256"] = {
        name: checksum((directory if name == "register.npz" else st.ART) / name)
        for name in ("register.npz", "words.npz", "characters.npz", "structure.npz")
    }
    (directory / "calibration.json").write_text(
        json.dumps(cfg, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    print(cfg["response_sources"], cfg["thresholds"], flush=True)


if __name__ == "__main__":
    with offline():
        main()
