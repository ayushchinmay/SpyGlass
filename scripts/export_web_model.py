"""Pack SG-2.3 with the frozen SG-2.2 line and extent components."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "backend" / "detection" / "artifacts"
TARGET = ROOT / "frontend" / "public" / "model" / "spyglass.bin"


def pack():
    config = json.loads((ART / "calibration.json").read_text(encoding="utf-8"))
    lines = json.loads((ART / "lines.json").read_text(encoding="utf-8"))
    extent = json.loads((ART/"extent.json").read_text(encoding="utf8"))
    if {extent["version"],lines["version"]} != {"SG-2.2"} or config["version"] != "SG-2.3":
        raise ValueError("Check browser model compatibility before exporting a new calibration.")
    for name in ("words.npz", "characters.npz", "structure.npz","register.npz"):
        if hashlib.sha256((ART / name).read_bytes()).hexdigest() != config["sha256"][name]:
            raise ValueError(f"Calibration does not match {name}.")
    # Include only inference fields. Exclude audit cases and any training examples.
    manifest = {k: config[k] for k in ("k", "weights", "thresholds", "version","evidence","edit_contrast",
                  "response_weights","register_scale","register_bias","human_max")}
    manifest["extent"]=extent["coefficients"]
    manifest["line"] = {k: lines[k] for k in ("offset", "coef", "k", "thresholds")}
    with np.load(ART / "structure.npz", allow_pickle=False) as data:
        manifest.update({k: data[k].tolist() for k in ("center", "spread", "baseline")})
        manifest["initial"] = float(data["initial"][0])
        manifest["trees"] = [data[f"t{i}"].tolist() for i in range(sum(k.startswith("t") for k in data))]
    # JS property escapes cover decimal digits. Python also treats raised digits
    # and other nondecimal forms as digits. Keep the small difference explicit.
    manifest["extraDigits"] = "".join(c for c in map(chr, range(0x110000))
                                      if c.isdigit() and not c.isdecimal())
    manifest["fold"] = {c: c.casefold() for c in map(chr, range(0x110000)) if c.casefold() != c.lower()}
    metadata = json.dumps(manifest, separators=(",", ":"), allow_nan=False).encode("utf-8")
    body = bytearray(metadata)
    body.extend(b" " * (-len(metadata) % 4))
    metadata_size = len(body)
    for name in ("words", "characters"):
        with np.load(ART / f"{name}.npz", allow_pickle=False) as data:
            array = data["params"]
            if array.shape != (3, 2**18 + 1) or not np.isfinite(array).all():
                raise ValueError(f"Unexpected {name} coefficient layout.")
            body.extend(array.astype("<f4", copy=False).tobytes())
    with np.load(ART/"register.npz",allow_pickle=False) as gate:
        if gate["coef"].shape != (65536,) or gate["coef"].dtype != np.int8:
            raise ValueError("Invalid register weights")
        body.extend(gate["coef"].tobytes())
    return b"SG22" + struct.pack("<I", metadata_size) + hashlib.sha256(body).digest() + body


def verify():
    """Run both engines on matching inputs. No server, external assets or network required."""
    sys.path.insert(0, str(ROOT))
    from backend.detection import analyze
    from backend.detection.features import fingerprint
    from backend.learning import example

    node = """
    import fs from 'node:fs'
    import {build} from 'esbuild'
    const result = await build({entryPoints:['src/local/detector.ts'], bundle:true, format:'esm',
                                target:'es2022', write:false})
    const code = Buffer.from(result.outputFiles[0].contents).toString('base64')
    const {detect, example, matches, setBase} = await import('data:text/javascript;base64,' + code)
    globalThis.fetch = async url => {
      if (String(url) !== 'https://example.invalid/SpyGlass/model/spyglass.bin') throw Error('Unexpected URL')
      return new Response(fs.readFileSync('public/model/spyglass.bin'))
    }
    setBase('https://example.invalid/SpyGlass/')
    const results = []
    for (const {text, context, profile} of JSON.parse(fs.readFileSync(0, 'utf-8'))) {
      const d = await detect(text, context, profile)
      const ex = await example(text)
      const sim = await matches(ex.features, profile?.refs ?? [])
      results.push({d, ex, sim})
    }
    process.stdout.write(JSON.stringify(results))
    """
    paragraph = ('My watch stopped at 3.15 p.m. I walked home under streetlights, with dust on each shoe. '
                 'He said, "It was quite a day!" The buses never came, so we all walked together. ')
    cases = [
        ("This sentence is short.", ""), ("", ""), ("...!!", ""), ("无文字英语。 😊", ""),
        ("🌞. The sky has clouds!", ""),
        ("😀 Dr. Holmes copied down two arrows — and 👑. Does this work?\r\n"
         "This is an exact quote from notes.\n\n" + paragraph * 9, "This IS an exact quote from notes."),
        (paragraph * 7, 'He said, "It was quite a day!"'),
        ("ABC  def—'hello' ø😃 :⃣ \n ✍️\n\n....", ""),
        ("A second day before the concert.", "A second day before the concert."),
        ("aß ¹ hello 👩‍👧 words\t my own underlining_uses underscores.", ""),
        (paragraph * 4 + "Twilight flickered beneath a cypress tree. " * 15, ""),
    ]
    # When optional local evaluation rows are available, take a deterministic slice.
    for name in ("test", "audit"):
        path = ROOT / "eval" / "rows" / f"{name}.jsonl"
        if path.is_file():
            with path.open(encoding="utf-8") as stream:
                for index, row in enumerate(stream):
                    if index % 301 == 0:
                        cases.append((json.loads(row)["text"], ""))
                    if index >= 15000:
                        break
    samples = [paragraph, paragraph * 4,
               "Once on the subway a kitten climbed in an open bag. I wrote this on my commute."]
    profile = dict(refs=list(map(fingerprint, samples)), weights=[.15, -.12, -.07, .12, .14], discount=True,
                   calibration={"Human": [.03, .24, .31], "Assisted or generated": [.05, .13, .44]})
    inputs = [dict(text=t, context=c, profile=profile if i % 2 == 0 else None)
              for i, (t, c) in enumerate(cases)]
    result = subprocess.run(["node", "--input-type=module", "-e", node], cwd=ROOT / "frontend",
                            input=json.dumps(inputs).encode(), stdout=subprocess.PIPE, check=True)
    outputs = json.loads(result.stdout)
    worst = {}

    def compare(a, b, field):
        if isinstance(a, dict):
            for k, v in a.items():
                if k not in ("id", "elapsed_ms", "reasons"):
                    compare(v, b[k], field + "." + k)
        elif isinstance(a, list):
            for left, right in zip(a, b, strict=True):
                compare(left, right, field)
        elif isinstance(a, float):
            if not np.isclose(a, b, rtol=0., atol=5e-6):
                raise ValueError(f"{field} differs by more than 5e-6.")
            worst[field] = max(worst.get(field, 0), abs(a - b))
        elif a != b:
            raise ValueError(f"{field} differs.")

    lines = 0
    for case, output in zip(inputs, outputs, strict=True):
        text = case["text"]
        report = analyze(**case)
        lines += len(report["lines"])
        for line in report["lines"]:
            for side in ("start", "end"):
                line[side] = len(text[:line[side]].encode("utf-16-le")) // 2
        compare(report, output["d"], "report")
        compare(example(text), output["ex"], "example")
        if case["profile"] and not case["context"] and report["voice_match"] is not None:
            compare(report["voice_match"], output["sim"], "matches")
    times = [item["d"]["elapsed_ms"] for item in outputs]
    print(f"Parity verified for {len(cases)} documents and {lines} lines. "
          f"Maximum absolute deltas {worst['report.score']:.3g} (document), "
          f"{worst['report.lines.score']:.3g} (line).")
    print(f"Node scan time including first model load, median {np.median(times):.1f} ms, "
          f"p95 {np.percentile(times, 95):.1f} ms.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if browser weights are stale.")
    parser.add_argument("--verify", action="store_true", help="Compare Python with Node using the frontend dependencies.")
    args = parser.parse_args()
    blob = pack()
    if args.check:
        if not TARGET.is_file() or TARGET.read_bytes() != blob:
            parser.error("Browser weights differ. Run python scripts/export_web_model.py.")
    else:
        TARGET.parent.mkdir(exist_ok=True, parents=True)
        temp = TARGET.with_suffix(".tmp")
        temp.write_bytes(blob)
        temp.replace(TARGET)
    print(f"{TARGET.name}  {len(blob):,} bytes  sha256 {hashlib.sha256(blob).hexdigest()}")
    if args.verify:
        verify()


if __name__ == "__main__":
    main()
