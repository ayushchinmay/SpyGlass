"""Clean SG3C scoring. Keep raw eligibility and a separate cleaned-text audit."""
import json
from pathlib import Path
import time

from sg3_model import (DATA, EXPORT, SOURCE as BASE, VERSION, Paired, encode, init_gpu, monitor,
                       np, rows, sha, torch, verify, write_json)
from sg3_score import calibrate, classify, eligible, infer
from sg3_clean import clean
from backend.detection.stats import WORD, english_supported
from safetensors.torch import load_file
from tokenizers import Tokenizer

PROBES = ("style", "shortcal", "blind", "screens")
CHECKPOINTS = {"3A":BASE, "3B":BASE / "refined", "3C":DATA}
if DATA != BASE / "strict":
    raise RuntimeError("Invoke via sg3_strict.py")


def samples(part):
    if part in ("style", "shortcal"):
        with (DATA / (part + ".jsonl")).open(encoding="utf8") as f:
            return list(map(json.loads, f))
    if part in ("blind", "screens"):
        return json.loads((BASE / (part + ".json")).read_text(encoding="utf8"))
    return rows(part)


def fields(r):
    masked = clean(r["text"])
    n = len(WORD.findall(masked))
    english = english_supported(masked)
    fields = dict(clean_words=n, clean_english=english, clean_eligible=bool(english and n >= 80))
    if "id" in r:
        fields["id"] = r["id"]
    return fields


def stem(part, version):
    return part if version == "3C" else part + "." + version


def filenames(part, version):
    key = stem(part, version)
    return (DATA / (key + ".logits.npy"), DATA / ("predictions.jsonl" if key == "test" else key + ".predictions.jsonl"))


def reference(model, tokenizer, version, model_hash, part):
    data = samples(part)
    batch_name = stem(part, version)
    source = (BASE / f"{part}.json") if part in ("blind","screens") else (
        (DATA if part in ("style","shortcal") else BASE) / f"{part}.jsonl")
    signature = sha(source) + model_hash + (sha(Path(__file__).with_name("sg3_clean.py")) if version == "3C" else "raw")
    import hashlib
    cache = DATA / "fp32" / hashlib.sha256(signature.encode()).hexdigest()
    cache.mkdir(parents=True, exist_ok=True)
    results, count = [], 0
    t0 = time.monotonic()
    for i in range(0, len(data), 2048):
        chunk = data[i:i+2048]
        path = cache / f"{i}.npz"
        if path.exists():
            with np.load(path, allow_pickle=False) as obj:
                raw, n = obj["logits"], int(obj["n"])
        else:
            texts = [{"text":clean(r["text"])} for r in chunk] if version == "3C" else chunk
            raw, n = infer(model, encode(tokenizer, texts))
            tmp = path.with_suffix(".tmp.npz")
            np.savez(tmp, logits=raw, n=n)
            tmp.replace(path)
        if raw.shape != (len(chunk), 8) or not np.isfinite(raw).all():
            raise ValueError("Invalid checkpoint chunk")
        results.append(raw)
        count += n
        print(batch_name, i+len(chunk), "/",len(data), count,"windows",round(time.monotonic()-t0,1),"s",monitor(),flush=True)
    logits = np.vstack(results)
    np.save(filenames(part, version)[0], logits, allow_pickle=False)
    return logits, np.asarray([eligible(r) for r in data]), np.asarray([r.get("level",-1) for r in data])


def serialize(version, part, result, curves):
    dest = filenames(part, version)[1]
    raw, ok, _ = result
    tmp = dest.with_suffix(".tmp")
    changed = 0
    with tmp.open("w", encoding="utf8", newline="\n") as f:
        for row, logits, support in zip(samples(part), raw, ok, strict=True):
            output = classify(logits, support, curves)
            output.update(fields(row))
            changed += int(output["clean_eligible"] != output["eligible"])
            f.write(json.dumps(output, allow_nan=False) + "\n")
    tmp.replace(dest)
    print(dest.name, sha(dest), "eligibility changes", changed, flush=True)


def curves_for(version):
    return json.loads((CHECKPOINTS[version] / "export/calibration.json").read_text())["registers"]


def paragraph_reference(model, tokenizer, model_hash):
    """Word-weighted FP32 extent for the same cleaned paragraph windows as the browser."""
    from sg3_paragraphs import paragraphs
    from sg3_cases import cases
    from collections import defaultdict
    from scipy.special import expit
    blocks = [(case["id"], block) for case in cases(BASE) for block in paragraphs(clean(case["text"]))]
    numer, denom = defaultdict(float), defaultdict(int)
    if blocks:
        logits, _ = infer(model, encode(tokenizer, [{"text":text} for _, text in blocks]))
        for (key, text), row in zip(blocks, logits, strict=True):
            length = len(text.split())
            numer[key] += length * float(expit(row[0]))
            denom[key] += length
    write_json(DATA / "paragraphs.json", dict(checkpoint=model_hash, test=sha(BASE / "test.jsonl"),
               blocks=len(blocks), intensity={k:v/denom[k] for k,v in numer.items()}, preprocessing="clean-v1"))
    print("Cleaned paragraph-v1 reference", len(blocks), "blocks", len(numer), "documents", flush=True)


def run():
    verify()
    init_gpu()
    model = Paired().eval().cuda()
    for version in ("3A","3B","3C"):
        directory = CHECKPOINTS[version]
        weights = directory / "final.safetensors"
        model.load_state_dict(load_file(weights))
        tokenizer = Tokenizer.from_file(str(directory / "export/tokenizer.json"))
        model_hash = sha(weights)
        def get(part):
            return reference(model, tokenizer, version, model_hash, part)
        if version == "3C":
            fit, cal = get("fit"), get("cal")
            curves = calibrate(fit, cal)
            write_json(EXPORT / "calibration.json", dict(version=VERSION, registers=curves))
            if (EXPORT / "model.onnx").is_file():
                from sg3_export import finalize
                finalize()
            paragraph_reference(model, tokenizer, model_hash)
            serialize(version, "fit", fit, curves)
            serialize(version, "cal", cal, curves)
        else:
            curves = curves_for(version)
        for part in PROBES:
            serialize(version, part, get(part), curves)
        if version == "3C":
            serialize(version, "test", get("test"), curves)
        print(version, "complete", monitor(disk=True), flush=True)


def audit():
    verify()
    manifest = json.loads((EXPORT / "manifest.json").read_text())
    if (manifest.get("localization") != "paragraph-v1" or manifest.get("version") != VERSION
            or manifest.get("preprocessing") != "clean-v1"):
        raise ValueError("Unexpected strict manifest")
    for name, fingerprint in manifest["files"].items():
        path = EXPORT / name
        if sha(path) != fingerprint["sha256"] or path.stat().st_size != fingerprint["size"]:
            raise ValueError("Fingerprint mismatch")
    for version in CHECKPOINTS:
        for part in (*PROBES, "fit","cal","test") if version == "3C" else PROBES:
            reference_path, predictions = filenames(part, version)
            raw = np.load(reference_path, allow_pickle=False)
            curves = curves_for(version)
            with predictions.open(encoding="utf8") as f:
                for row, logits, y in zip(samples(part), raw, map(json.loads,f), strict=True):
                    wanted = classify(logits, eligible(row), curves)
                    wanted.update(fields(row))
                    if wanted != y:
                        raise ValueError("Prediction drift")
            print(version, part, len(raw), "aligned scores", flush=True)
