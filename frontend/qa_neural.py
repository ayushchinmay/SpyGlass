"""Run the actual quantized WASM worker on the UI corpus with local, pinned assets."""

import json
import sys
from qa_pages import WEB, Handler, SITE, site, sync_playwright

DATA = WEB.parent / "data/sg22"
RUN = """async ({root,runtime,url,text})=>new Promise((resolve,reject)=>{
  const w=new Worker(url,{type:'module'})
  w.onerror=()=>reject(Error('Worker load failed'))
  w.onmessage=({data})=>{
    if (data.type==='progress') return
    w.terminate()
    if(data.type==='result') resolve(data)
    else reject(Error(data.message))
  }
  w.postMessage({action:'scan',root,runtime,text})
})"""


def main():
    screens = "--screens" in sys.argv
    path = DATA.parent / "sg30/screens.json" if screens else DATA / "fixtures.json"
    samples = json.loads(path.read_text(encoding="utf8"))
    assert len(samples) == (5 if screens else 30)
    results = []
    # Stream from a local test-only path instead of passing 532 MB through
    # the Playwright protocol. The installer still verifies every SHA-256.
    names = ("tokenizer_config.json", "tokenizer.json", "model.onnx.part1", "model.onnx.part2")
    serve = Handler.do_GET

    def files(self):
        name = self.path.removeprefix("/SpyGlass/test-assets/")
        if name not in names:
            return serve(self)
        self.path = "/" + name
        self.directory = str(WEB.parent / "data/sg23/desklib")
        return super(Handler, self).do_GET()

    Handler.do_GET = files
    with site(False) as base, sync_playwright() as driver:
        browser = driver.chromium.launch(args=["--disable-gpu", "--disable-background-networking"])
        ctx = browser.new_context()
        ctx.route("https://**", lambda route: route.abort())
        page = ctx.new_page()
        page.goto(base)
        btn = lambda name: page.get_by_role("button", name=name, exact=True)
        btn("Offline ready").wait_for()
        page.wait_for_function("!!navigator.serviceWorker.controller")
        page.evaluate(
            """async names=>{
          const root=new URL('.',document.baseURI).href
          const dest=await caches.open('spyglass-neural:'+root+':desklib-405494a4-ort-1311')
          for (const name of names) {
            const asset=await fetch(root+'test-assets/'+name)
            if(!asset.ok)throw Error('Missing asset')
            await dest.put('https://huggingface.co/anusreevjn/ai-detector-onnx/resolve/405494a4c3b9fdb6ceb49ddffcaa9850ad39190d/'+name,asset)
          }
        }""",
            names,
        )
        btn("Settings").click()
        btn("Download & enable").click()
        page.get_by_text("Verified for offline analysis", exact=False).or_(
            page.get_by_role("alert")
        ).first.wait_for(timeout=120000)
        if page.get_by_role("alert").count():
            raise RuntimeError(page.get_by_role("alert").first.inner_text())
        ctx.set_offline(True)
        page.reload()
        runtime = base + "assets/" + next((SITE / "assets").glob("ort-wasm-*.wasm")).name
        worker = base + "assets/" + next((SITE / "assets").glob("neural.worker-*.js")).name
        for row in samples:
            result = page.evaluate(RUN, dict(root=base, runtime=runtime, url=worker, text=row["text"]))
            results.append(dict(id=row["id"], **result))
            print(row["id"], round(result["score"], 4), result["device"], flush=True)
        browser.close()
    (WEB.parent / "eval/results" / ("v3-desklib-screens.json" if screens else "neural-v2.3.json")).write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
