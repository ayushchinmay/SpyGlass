"""Verify the real, optional Ettin worker and paired Balanced regression.
Use --model-dir with an existing Deckard618/textdet ettin-68m export.
Only static asset transport is intercepted. The installer checks every hash.
"""
import argparse
import hashlib
import json
from pathlib import Path
import qa_pages
from qa_pages import WEB, site, sync_playwright

ROOT = WEB.parent
PIN = "https://huggingface.co/Deckard618/textdet/resolve/8b677e1bd3bc6421ae710352cda13ca65502147b/ettin-68m/"
NAMES = {"model.onnx", "tokenizer.json", "tokenizer_config.json"}


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf8"))


def check(model_dir, output, pilot, reference):
    control = load("eval/results/ui-v2.3-quote-stability.json")
    if reference:
        qa_pages.SITE = reference.resolve()
    assert hashlib.sha256((qa_pages.SITE / "model/spyglass.bin").read_bytes()).hexdigest() == control["detector"]
    cases = load("data/sg22/fixtures.json")
    manifest = load("tests/fixtures/eval_corpus.json")
    assert len(cases) == len(control["cases"]) == 30
    for case, ref, entry in zip(cases, control["cases"], manifest):
        assert case["id"] == ref["id"] == entry["id"]
        assert hashlib.sha256(case["text"].encode()).hexdigest() == entry["sha256"]
    output.mkdir(exist_ok=True, parents=True)
    with site(False) as base, sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--disable-gpu", "--disable-background-networking"])
        ctx = browser.new_context(viewport={"width": 1440, "height": 955}, reduced_motion="reduce")
        page = ctx.new_page()
        problems, downloads, workers = [], [], []
        allow_assets = False
        reloading = False

        def route(request):
            r = request.request
            if r.method != "GET" or r.post_data or "?" in r.url:
                problems.append("Unexpected request")
            elif r.url.startswith(base):
                return request.continue_()
            elif allow_assets and r.url.startswith(PIN) and r.url[len(PIN):] in NAMES:
                name = r.url[len(PIN):]
                downloads.append(name)
                return request.fulfill(path=model_dir / name, headers={"Access-Control-Allow-Origin": "*"})
            else:
                problems.append("Unexpected external request")
            return request.abort()

        def dialog(d):
            if reloading and d.type == "beforeunload":
                d.accept()
            elif d.type == "confirm" and d.message.startswith("Replace this document?"):
                d.accept()
            else:
                problems.append("Unexpected dialog " + d.type)
                d.dismiss()

        page.on("dialog", dialog)
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.on("worker", lambda w: workers.append(w.url) if "neural.worker-" in w.url else None)
        ctx.route("**/*", route)
        page.set_default_timeout(20000)
        button = lambda name: page.get_by_role("button", name=name, exact=True).first
        page.goto(base)
        if not reference:
            button("Offline ready").wait_for(timeout=60000)
            page.wait_for_function("!!navigator.serviceWorker.controller")
        page.locator(".score-area").wait_for()
        assert not downloads and not workers
        editor = page.get_by_label("Document text", exact=True)

        def scan(text):
            button("New").click()
            editor.fill(text)
            assert editor.input_value() == text and not page.locator(".score-area").count()
            button("Analyze text").click()
            area = page.locator(".score-area")
            area.wait_for(timeout=60000)
            assert "SG-2.3" in area.locator(".detector-link").inner_text()
            assert area.get_attribute("data-mode") == "balanced" and editor.input_value() == text
            return [area.locator("h2").inner_text(), area.get_attribute("data-binary"),
                    area.get_attribute("data-extent"), area.locator(".confidence").inner_text(),
                    page.locator(".heat-strip button").evaluate_all("xs=>xs.map(x=>[x.className,x.ariaLabel])"),
                    page.locator(".mirror [data-line]").evaluate_all("xs=>xs.map(x=>x.className)")]

        baseline = output / "baseline.json"
        if reference:
            rows = {case["id"]:scan(case["text"]) for case in cases}
            assert not problems and not workers, problems
            print("Reference build",len(rows),"H01",rows["H01"][:4],flush=True)
            baseline.write_text(json.dumps(rows))
            browser.close()
            return
        frozen = json.loads(baseline.read_text())
        for ref in control["cases"]:
            previous = frozen[ref["id"]]
            assert previous[0] == ref["verdict"] and len(previous[4]) == ref["lines"]
            assert abs(float(previous[1])*100 - ref["anyAI"]) < .001

        # Verify the only permitted change against the previous reference:
        # a low-confidence light alert at the independently frozen boundary.
        expected = {}
        for case in cases[:1] if pilot else cases:
            key = case["id"]
            current = scan(case["text"])
            prior = frozen[key]
            evidence = page.get_by_test_id("balanced-evidence")
            combined = .8 * float(prior[1]) + .2 * float(evidence.get_attribute("data-span"))
            assert abs(combined - float(evidence.get_attribute("data-combined"))) < 1e-12
            if prior[0] in ("Inconclusive","Human Written") and combined > .707:
                prior = ["Lightly AI-Assisted", *prior[1:3], "Low confidence", *prior[4:]]
            assert current == prior, key
            if current[0] == "Human Written":
                button("Compare with original").click()
                earlier = page.get_by_role("textbox", name="Earlier draft", exact=True)
                assert earlier.evaluate("e=>e===document.activeElement") and not earlier.input_value()
            expected[key] = current
        first = expected[cases[0]["id"]]
        assert first[0] == "Inconclusive" and not workers
        button("Settings").click()
        allow_assets = True
        button("Download & enable Ettin").click()
        page.get_by_text("Verified for offline analysis · WASM", exact=True).wait_for(timeout=90000)
        allow_assets = False
        assert set(downloads) == NAMES and len(downloads) == 3
        button("Apply settings").click()
        ctx.set_offline(True)
        reloading = True
        page.reload()
        reloading = False
        page.locator(".score-area").wait_for()
        results = []
        for i, case in enumerate(cases):
            if pilot and i > 0:
                break
            count = len(workers)
            result = scan(case["text"])
            assert result == expected[case["id"]], (case["id"],result[:4],expected[case["id"]][:4])
            review = result[0] == "Inconclusive"
            assert len(workers) - count == int(review), (case["id"], len(workers), count)
            assert page.locator(".ettin-review").count() == int(review)
            if i == 0:
                assert first == result
                print("Opt-in, offline restart and unchanged inconclusive human scan passed.", flush=True)
            results.append({"id": case["id"], "verdict": result[0], "checked": review})
        if not pilot:
            count = len(workers)
            scan("The walk ended at the old mill.")
            assert len(workers) == count and not page.locator(".ettin-review").count()
            button("Settings").click()
            button("Remove Ettin").click()
            button("Download & enable Ettin").wait_for()
            assert not page.evaluate("caches.keys().then(keys=>keys.some(k=>k.includes(':ettin-')))")
            button("Apply settings").click()
            assert first == scan(cases[0]["text"]) and len(workers) == count
        assert not problems, problems
        print("Frozen verdict checks", len(results), "Ettin reviews", sum(r["checked"] for r in results))
        (output / ("pilot.json" if pilot else "parity.json")).write_text(json.dumps(results))
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--reference", type=Path, help="Capture the prior dist-pages build before checking the candidate")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    if not args.reference and not args.model_dir:
        parser.error("Supply --reference for the baseline or --model-dir for the candidate")
    check(args.model_dir, args.out, args.pilot, args.reference)
