"""Exercise the production Pages build in a fresh browser, then repeat without a network."""
from __future__ import annotations
import argparse
import functools
from hashlib import sha256
import io
import os
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
import zipfile
from playwright.sync_api import sync_playwright,expect

WEB=Path(__file__).resolve().parent
OUT=WEB/".playwright"/"pages"
SITE=WEB/"dist-pages"
EDGE=Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")

class Handler(SimpleHTTPRequestHandler):
    extensions_map={**SimpleHTTPRequestHandler.extensions_map,".mjs":"text/javascript",".js":"text/javascript"}
    def do_GET(self):
        if not self.path.startswith("/SpyGlass/"):
            return self.send_error(404)
        self.path=self.path.removeprefix("/SpyGlass")
        super().do_GET()
    def log_message(self,*args): pass

@contextmanager
def site(production):
    if production:
        yield "https://ayushchinmay.github.io/SpyGlass/"
        return
    with ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Handler,directory=str(SITE))) as http:
        thread=Thread(target=http.serve_forever,daemon=True)
        thread.start()
        try: yield f"http://127.0.0.1:{http.server_port}/SpyGlass/"
        finally:
            http.shutdown()
            thread.join()

def fixture_files():
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml",'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Private orchard</w:t></w:r></w:p></w:body></w:document>')
    stream=b"BT /F1 14 Tf 64 650 Td (Private orchard) Tj ET"
    pdf=bytearray(b"%PDF-1.4\n")
    refs=[]
    for i,obj in enumerate([
      b"<< /Type /Catalog /Pages 2 0 R >>",
      b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
      b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
      b"<< /Length %d >>\nstream\n"%len(stream)+stream+b"\nendstream",
      b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"],1):
        refs.append(len(pdf))
        pdf.extend(b"%d 0 obj\n"%i+obj+b"\nendobj\n")
    start=len(pdf)
    pdf.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for ref in refs: pdf.extend(b"%010d 00000 n \n"%ref)
    pdf.extend(b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF"%start)
    return [("txt", "Private orchard".encode("utf-16")),("md",b"Private orchard"),("docx",buf.getvalue()),("pdf",bytes(pdf))]

def check(base, use_chromium=False):
    OUT.mkdir(exist_ok=True,parents=True)
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(headless=True,executable_path=str(EDGE) if EDGE.exists() and not use_chromium else None,
            args=["--disable-background-networking","--disable-sync","--disable-gpu"])
        context=browser.new_context(viewport={"width":1440,"height":945},reduced_motion="reduce")
        page=context.new_page()
        page.set_default_timeout(12000)
        requests=[];errors=[];bad=[]
        paths={'/'+p.relative_to(SITE).as_posix() for p in SITE.rglob('*') if p.is_file()
               and not p.name.startswith(('webllm.worker-', 'webllm-', 'neural.worker-', 'ort-wasm-', 'maa.bin'))}
        def watch(req):
            url=urlsplit(req.url)
            if url.scheme in ('blob','data'): return
            requests.append(req.url)
            if req.method!="GET" or not req.url.startswith(base) or url.query or req.post_data or url.path.removeprefix('/SpyGlass') not in paths|{'/'}:
                # A browser extension or filtering service could include private details in a URL.
                bad.append((req.method,req.resource_type,url.hostname,len(url.path),bool(url.query)))
        context.on('request',watch)
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.on("dialog",lambda d:d.accept())
        page.on('console',lambda msg:print("console",ascii(msg.text)[:280]) if msg.type=="error" else None)
        btn=lambda name:page.get_by_role('button',name=name,exact=True)
        editor=page.get_by_label("Document text",exact=True)
        shot=lambda name:page.screenshot(path=OUT/(name+".png"),full_page=True)
        try:
            initial=page.goto(base,wait_until="domcontentloaded",timeout=60000)
            assert initial and initial.ok and initial.body()==(SITE/'index.html').read_bytes(), (
                "The browser received different HTML from the local Pages build. "
                "Check the deployed version and any browser or network filtering services.")
            btn("Offline ready").wait_for(timeout=90000)
            page.locator(".score-area").wait_for(timeout=45000)
            assert not bad,bad
            first=page.locator(".score-area").inner_text()
            page.evaluate("document.fonts.ready")
            # Inspect actual service-worker cache bytes before turning off network access.
            cached=page.evaluate("""async base=>{
                const name=(await caches.keys()).find(k=>k.startsWith('spyglass:'+base+':'))
                if(!name) throw Error('Missing scoped offline cache')
                const cache=await caches.open(name)
                const entries={}
                for(const req of await cache.keys()){
                    if(!req.url.startsWith(base)) throw Error('Unexpected cache origin or path')
                    const bytes=await (await cache.match(req)).arrayBuffer()
                    const digest=await crypto.subtle.digest('SHA-256',bytes)
                    entries[req.url.slice(base.length)]=Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,'0')).join('')
                }
                return entries
            }""",base)
            expected={p[1:]:sha256((SITE/p[1:]).read_bytes()).hexdigest() for p in paths-{'/.nojekyll','/sw.js'}}
            assert cached==expected, "Offline cache differs from local deployment files"
            print("First load",ascii(first),"verified cache entries",len(cached),flush=True)
            shot('dashboard')
            context.set_offline(True)
            page.reload(wait_until="domcontentloaded")
            page.locator(".score-area").wait_for()
            assert first==page.locator(".score-area").inner_text()
            print("Fresh offline reload, model and service worker passed",flush=True)
            page.locator('.heat-strip button').nth(2).click()
            page.locator('.line-panel').wait_for()
            page.get_by_text('All line scores',exact=True).click()
            shot("lines")
            assert page.locator(".line-scores button").count()==page.locator(".mirror [data-line]").count()
            btn('Overview').click()
            btn("Dark mode").click()
            shot("dark")
            btn("Light mode").click()
            for width,height in [(1366,768),(390,844),(320,680)]:
                page.set_viewport_size({"width":width,"height":height})
                page.wait_for_timeout(100)
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                if width==390: shot("mobile")
            page.set_viewport_size({"width":1440,"height":945})
            btn("New").click()
            sample=("An important study shows that a small garden can help a neighborhood. "
                    "Moreover, it is important to note that a large garden can help even more. "
                    "My neighbor planted roses near the fence, and the soil is good. ") * 3
            editor.fill(sample)
            btn("Analyze text").first.click()
            page.locator(".score-area").wait_for()
            editor.dblclick(position={"x":115,"y":47})
            page.locator(".synonyms button").first.wait_for()
            expect(page.locator(".thesaurus")).to_contain_text("WordNet")
            shot("thesaurus")
            page.locator(".synonyms button").first.click()
            assert editor.input_value().startswith("A key study")
            btn("Undo (Ctrl+Z)").click()
            expect(editor).to_have_value(sample)
            btn("Redo (Ctrl+Y)").click()
            btn("Humanize").click()
            page.get_by_test_id("edit-delta").first.wait_for()
            shot("humanize")
            old=editor.input_value()
            btn("Apply").first.click()
            assert old!=editor.input_value()
            btn("Paraphrase").click()
            for style in ("Creative","Concise","Technical","Academic","Conversational"):
                btn(style).click()
                btn("Paraphrase text").click()
                page.locator(".comparison").wait_for()
                page.get_by_test_id("rewrite-delta").wait_for()
                if style=="Technical": shot("rewrite")
            btn("Replace").click()
            page.get_by_title("Save to local history (Ctrl+S)").click()
            btn("History").click()
            page.locator(".history-item").first.wait_for()
            shot("history")
            page.locator(".history-item button").first.click()
            print("Offline editor, dictionary, advice, five rules styles, rescans and save passed",flush=True)
            editor.fill(sample+" Extra observation.")
            btn("Context profiles").click()
            page.get_by_label("Profile name",exact=True).fill("QA author")
            btn("Create profile").click()
            page.get_by_label("Reference sample",exact=True).fill(sample)
            btn("Add sample").click()
            page.get_by_text("Reference saved.",exact=False).wait_for()
            btn("Learning").click()
            shot("profiles")
            btn("Roll back").click()
            page.get_by_text("Last change reverted.").wait_for()
            btn("Done").click()
            btn("Scan context").click()
            page.get_by_label("Scan context text").fill(sample[:70])
            btn("Done").click()
            btn("Analyze text").first.click()
            page.locator(".score-area").wait_for()
            page.get_by_text("Verify this document").click()
            btn("Confirm human").click()
            page.get_by_text("Verification recorded",exact=False).wait_for()
            for ext,data in fixture_files():
                editor.fill("Placeholder text.")
                page.get_by_label("Upload document",exact=True).set_input_files({
                    "name":"qa."+ext,"mimeType":"application/octet-stream","buffer":data})
                expect(editor).to_have_value("Private orchard")
            print("Reference, rollback, feedback, TXT, MD, DOCX, and PDF offline passed",flush=True)
            page.reload()
            btn("History").click()
            page.locator(".history-item").first.wait_for()
            btn("Settings").click()
            shot("settings")
            btn("Clear saved history").click()
            page.get_by_text("Saved history cleared.").wait_for()
            btn("Apply settings").click()
            page.get_by_text("No saved documents").wait_for()
            assert not errors,errors
            assert not bad,bad
            print("PASS. Requests including cache reads",len(requests),"all same-site static GETs. No API, query, document body, offsite requests or page errors.")
        except Exception:
            shot("error")
            print("Unexpected requests",bad,"errors",errors)
            raise
        finally:browser.close()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument("--production",action="store_true")
    parser.add_argument("--chromium",action="store_true",help="Use Playwright Chromium instead of system Edge.")
    args=parser.parse_args()
    with site(args.production) as base: check(base,args.chromium)
