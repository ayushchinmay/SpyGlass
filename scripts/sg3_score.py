"""Score every held-out document in source order, using unquantized FP32 inference."""
import json
import math
import time

from sg3_model import (DATA, EXPORT, REGISTERS, SOURCE, VERSION, Paired, encode, init_gpu, monitor, np,
                       rows, sha, tokenizer, torch, verify, window, write_json)
from backend.detection.stats import WORD, english_supported
from safetensors import safe_open
from safetensors.torch import load_file
from scipy.optimize import minimize_scalar
from scipy.special import expit, log_softmax, softmax


def windows(ids):
    """Split untruncated tokens and compensate for overlap by inverse multiplicity."""
    n = len(ids)
    if n <= 190:
        yield window(ids), 1.
        return
    starts = [*range(0, n-190, 128), n-190]
    counts = np.zeros(n)
    for start in starts:
        counts[start:start+190] += 1
    prefix = np.r_[0., np.cumsum(1/counts)]
    for start in starts:
        yield window(ids[start:start+190]), (prefix[start+190]-prefix[start])/n


def eligible(row):
    text = row["text"]
    return len(WORD.findall(text)) >= 80 and english_supported(text)


@torch.inference_mode()
def infer(model, tokenized, batch=64):
    inputs, indices, weights = [], [], []
    for index, ids in enumerate(tokenized):
        for token_window, mass in windows(ids):
            inputs.append(token_window)
            indices.append(index)
            weights.append(mass)
    x = torch.as_tensor(np.stack(inputs), device="cuda", dtype=torch.long)
    results = []
    for block in x.split(batch):
        # Only trailing right padding is masked. A literal [PAD] inside user text
        # is part of the encoded sequence, as it is in the browser worker.
        mask = (block != 0).flip(1).cumsum(1).flip(1) > 0
        results.append(model(block, mask.long()))
    raw = torch.cat(results).cpu().numpy()
    if not np.isfinite(raw).all() or raw.dtype != np.float32:
        raise ValueError("Invalid FP32 reference")
    documents = np.zeros((indices[-1]+1, 8))
    np.add.at(documents, indices, raw*np.asarray(weights)[:, None])
    return documents, len(indices)


def predict(model, tok, part, model_hash):
    data = rows(part)
    key = sha(SOURCE / f"{part}.jsonl") + "-" + model_hash
    cache = DATA / "fp32" / key
    cache.mkdir(parents=True, exist_ok=True)
    outputs, count = [], 0
    start = time.perf_counter()
    for i in range(0, len(data), 2048):
        chunk = data[i:i+2048]
        path = cache / f"{i}.npz"
        if path.exists():
            with np.load(path, allow_pickle=False) as result:
                logits, n = result["logits"], int(result["n"])
        else:
            logits, n = infer(model, encode(tok, chunk))
            tmp = path.with_suffix(".tmp.npz")
            np.savez(tmp, logits=logits, n=n)
            tmp.replace(path)
        if logits.shape != (len(chunk), 8):
            raise ValueError("Unaligned logit cache")
        outputs.append(logits)
        count += n
        print(part, i+len(chunk), "of", len(data), "documents", count, "windows",
              round(time.perf_counter()-start, 2), "s", monitor(), flush=True)
    raw = np.vstack(outputs)
    np.save(DATA / f"{part}.logits.npy", raw, allow_pickle=False)
    return raw, np.asarray([eligible(r) for r in data]), np.asarray([r["level"] for r in data])


def upper_statistic(scores, coverage):
    k = math.ceil((len(scores)+1)*coverage)
    return 1. if k > len(scores) else float(np.sort(scores)[k-1])


def subset(data, index):
    logits, ok, labels = data
    mask = (logits[:, 5:8].argmax(axis=1) == index) & ok
    return logits[mask, 1:5], labels[mask]


def calibrate(fit, cal):
    curves = {}
    for index, name in enumerate(REGISTERS):
        x, y = subset(fit, index)
        if not len(x):
            raise ValueError("Missing temperature fit register")
        def nll(t):
            return -log_softmax(x/t, axis=1)[np.arange(len(x)), y].mean()
        opt = minimize_scalar(nll, method="bounded", bounds=(.1, 10))
        if not opt.success:
            raise ValueError("Temperature optimization failed")
        temp = float(opt.x)
        x, y = subset(cal, index)
        probs = softmax(x/temp, axis=1)
        scores = 1-probs[y == 0, 0]
        error = 1-probs[np.arange(len(x)), y]
        curves[name] = dict(temperature=temp, alert=upper_statistic(scores, .975),
                            quantile=upper_statistic(error, .95), nHuman=len(scores), n=len(error))
        print(name, curves[name], flush=True)
    return curves


def classify(logits, ok, curves):
    name = REGISTERS[logits[5:8].argmax()]
    curve = curves[name]
    probs = softmax(logits[1:5] / curve["temperature"])
    score = 1 - probs[0]
    plausible = 1-probs <= curve["quantile"]
    ai = int(probs[1:].argmax()+1)
    band = -1
    if ok and curve["nHuman"] >= 39:
        if score > curve["alert"] and plausible[ai]:
            band = ai
        elif probs.argmax() == 0 and plausible[0]:
            band = 0
    return dict(logits=logits.tolist(), register=name, score=float(score), intensity=float(expit(logits[0])),
                eligible=bool(ok), band=band)


def run(development_only=False):
    manifest = verify()
    init_gpu()
    path = DATA / "final.safetensors"
    with safe_open(path, framework="pt") as f:
        if f.metadata()["manifest"] != manifest:
            raise ValueError("Checkpoint came from another data split")
    model = Paired()
    model.load_state_dict(load_file(path))
    model.cuda().eval()
    tok = tokenizer()
    model_hash = sha(path)
    fit = predict(model, tok, "fit", model_hash)
    cal = predict(model, tok, "cal", model_hash)
    curves = calibrate(fit, cal)
    write_json(EXPORT / "calibration.json", dict(version=VERSION, registers=curves))
    schedules = [("fit", fit), ("cal", cal)]
    if not development_only:
        schedules.append(("test", None))
    for part, dataset in schedules:
        raw, ok, _ = predict(model, tok, part, model_hash) if dataset is None else dataset
        path = DATA / ("predictions.jsonl" if part == "test" else f"{part}.predictions.jsonl")
        tmp = path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf8", newline="\n") as writer:
            for logits, supported in zip(raw, ok, strict=True):
                writer.write(json.dumps(classify(logits, supported, curves), allow_nan=False) + "\n")
        tmp.replace(path)
        print(part, sha(path), monitor(disk=True), flush=True)


if __name__ == "__main__":
    run()
