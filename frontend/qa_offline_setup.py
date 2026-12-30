"""Playwright check for the ZIP-only tour. No network, installation or real model pull."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
from urllib.parse import urlsplit

import qa_pages
from qa_pages import WEB, expect, sync_playwright


def check(base, output, pilot):
    output.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--disable-gpu", "--disable-background-networking"])
        ctx = browser.new_context(viewport={"width": 1180, "height": 850}, reduced_motion="reduce")
        page = ctx.new_page()
        page.set_default_timeout(12000)
        errors, requests, installed = [], [], []
        state = "missing"
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("dialog", lambda d: (errors.append("Unexpected dialog"), d.dismiss()))

        def route(r):
            req = r.request
            if req.url.startswith(base) and req.method == "GET" and not req.post_data:
                return r.continue_()
            url = urlsplit(req.url)
            if url.netloc not in ("localhost:11434", "localhost:8080") or url.query:
                errors.append("external request")
                return r.abort()
            requests.append((req.method, url.path, req.post_data))
            if state == "missing":
                return r.abort()
            headers = {"Access-Control-Allow-Origin": req.headers.get("origin", "*"),
                       "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Allow-Methods": "GET, POST"}
            if req.method == "OPTIONS":
                return r.fulfill(status=204, headers=headers)
            def send(data):
                return r.fulfill(headers=headers, json=data)
            if url.port == 8080:
                if url.path == "/v1/models":
                    return send({"data": [{"id": "personal-writer"}] if state == "cpp" else []})
                if url.path == "/props" and state == "cpp":
                    return send({"model_path": "writer.gguf","default_generation_settings":{"n_ctx":4096}})
            if url.path == "/api/tags":
                return send({"models":[{"name":m} for m in installed]})
            if url.path == "/api/show":
                assert req.post_data_json["model"] in installed
                return send({"details":{"format":"gguf"},"model_info":{"n_ctx":4096},"capabilities":["completion"]})
            if url.path == "/api/pull" and req.method == "POST":
                assert req.post_data_json == {"model":"qwen2.5:1.5b","stream":True}
                if state == "fail":
                    return send({"error":"out of space"})
                assert state == "download"
                installed.append("qwen2.5:1.5b")
                return r.fulfill(headers=headers, content_type="application/x-ndjson",
                    body='{"status":"pulling","completed":115,"total":152}\n{"status":"success"}')
            errors.append(url.path)
            return r.abort()

        ctx.route("**/*", route)
        page.goto(base)
        btn=lambda n: page.get_by_role("button",name=n,exact=True).first
        dialog=page.get_by_role("dialog", name="How would you like to write?")
        dialog.wait_for()
        btn("Offline ready").wait_for(timeout=45000)
        page.wait_for_function("!!navigator.serviceWorker.controller")
        assert not requests and not errors
        dialog.screenshot(path=output/"welcome.png")
        page.get_by_text("Use built-in tools", exact=True).click()
        page.locator(".score-area").wait_for()
        ctx.set_offline(True)
        page.reload()
        page.locator(".score-area").wait_for()
        assert not dialog.count() and not requests
        print("No automatic requests. Skip, offline reload and tour dismissal passed.",flush=True)
        if pilot:
            browser.close()
            return
        ctx.set_offline(False)
        def reopen():
            btn("Settings").click()
            btn("Open setup tour").click()
            page.get_by_text("Set up a writing model",exact=True).click()
        reopen()
        expect(page.get_by_role("link",name="Get Ollama")).to_have_attribute("href","https://ollama.com/download")
        assert requests and all(x[0]=="GET" for x in requests)
        state="fail"
        btn("Check again").click()
        btn("Download 4.7 GB").wait_for()
        for width in (320,390,768,1440):
            page.set_viewport_size({"width":width,"height":810})
            tour=page.locator(".download-tour")
            assert tour.evaluate("(el)=>el.scrollWidth<=el.clientWidth && el.getBoundingClientRect().width<=innerWidth")
            if width in (390,1440):
                tour.screenshot(path=output/("choices-%d.png"%width))
        assert not any(x[1]=="/api/pull" for x in requests)
        page.get_by_text("Small · 986 MB",exact=True).click()
        btn("Download 986 MB").click()
        page.locator(".download-tour [role=alert]").wait_for()
        # Never make a real request. Hold a pull open and check user cancellation.
        page.evaluate("""() => {
          const actual = window.fetch;
          window.fetch = (url,opts) => {
            if (!String(url).endsWith('/api/pull')) return actual(url,opts);
            window.fetch = actual;
            return new Promise((_, reject) => opts.signal.addEventListener('abort',()=>{
              window.stoppedPull=true; reject(opts.signal.reason)
            }))
          }
        }""")
        btn("Download 986 MB").click()
        btn("Cancel setup").click()
        assert page.evaluate("window.stoppedPull") and not installed
        state="download"
        btn("Download 986 MB").click()
        btn("Use this model").click()
        btn("Settings").click()
        expect(page.get_by_label("Installed model",exact=True)).to_have_value("qwen2.5:1.5b")
        state="cpp"
        btn("Open setup tour").click()
        page.get_by_text("Set up a writing model",exact=True).click()
        page.get_by_text("personal-writer",exact=True).click()
        btn("Use this model").click()
        btn("Settings").click()
        expect(page.get_by_label("Installed model",exact=True)).to_have_value("personal-writer")
        assert len([r for r in requests if r[:2]==("POST","/api/pull")])==2
        assert not errors,errors
        print("Missing Ollama, explicit size selection, failed download, retry, verified Ollama and llama.cpp, four widths passed.")
        browser.close()


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--pilot",action="store_true")
    p.add_argument("--out",type=Path,default=WEB/".playwright"/"offline-setup")
    p.add_argument("--launcher",action="store_true",help="Check a running SpyGlass Windows launcher instead")
    args=p.parse_args()
    qa_pages.SITE=WEB/".qa-offline-setup"
    with (nullcontext("http://127.0.0.1:8790/") if args.launcher else qa_pages.site(False)) as base:
        check(base,args.out,args.pilot)
