"""Offline UI checks with simulated model providers. No GPU or model server required."""
from __future__ import annotations

import http.server
from pathlib import Path
import sys
import threading

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parent
BUILD = WEB / (sys.argv[1] if len(sys.argv) > 1 else "dist-pages")
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
MOCK = r"""
window.calls = []
window.unsafe = false
const realFetch = window.fetch.bind(window)
window.fetch = (resource, init) => {
  const url = new URL(resource.url || resource, location.href)
  if (url.origin === location.origin) return realFetch(resource, init)
  if (!['http://localhost:11434','http://localhost:8080'].includes(url.origin) ||
      init.redirect !== 'error' || init.credentials !== 'omit' || init.mode !== 'cors') throw Error('Unexpected URL')
  calls.push({ path:url.pathname, body:init.body })
  const json = body => Promise.resolve(Response.json(body))
  switch (url.pathname) {
    case '/api/tags': return json({models:[
      {name:'fixture:1b'}, {name:'fixture:2b'}, {name:'hidden:cloud'}, {name:'external',remote_host:'remote'}]})
    case '/v1/models': return json({data:[{id:'model.gguf'}]})
    case '/api/show': return json({model_info:{family:'qwen'},details:{format:'gguf'},remote_host:window.unsafe?'remote':''})
    case '/props': return json({model_path:window.unsafe?'//remote/share/model':'model.gguf'})
    case '/api/chat': return Promise.resolve(new Response(
      '{"message":{"content":"We "}}\n{"message":{"content":"tested the camera."},"done":true}\n'))
    case '/v1/chat/completions': return Promise.resolve(new Response(
      'data: {"choices":[{"delta":{"content":"We checked "}}]}\n\ndata: {"choices":[{"delta":{"content":"the camera."}}]}\n\ndata: [DONE]\n\n'))
  }
  throw Error('Unexpected route')
}
Object.defineProperty(navigator, 'gpu', { value: {} })
const RealWorker = window.Worker
window.Worker = class {
  constructor(url, opts) {
    if (!String(url).includes('webllm.worker')) return new RealWorker(url, opts)
    window.mockLoads = (window.mockLoads || 0) + 1
  }
  postMessage(request) {
    const send = data => this.onmessage({data})
    if (request.op === 'load') {
      send({op:'progress',progress:.5})
      if (window.mockLoads > 1) send({op:'ready'})
    } else if (request.op === 'unload') send({op:'unloaded'})
    else if (request.op === 'rewrite') {
      window.lastRequest = request
      send({op:'token',token:'We inspected the camera.'})
      send({op:'complete'})
    }
  }
  terminate() { window.terminated = (window.terminated || 0) + 1 }
}
"""


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BUILD), **kwargs)


def exercise(browser, origin):
    context = browser.new_context(service_workers="block", reduced_motion="reduce")
    page = context.new_page()
    page.set_default_timeout(6500)
    blocked, errors = [], []
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin)
                  else (blocked.append(route.request.url), route.abort()))
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("dialog", lambda dialog: dialog.accept())
    page.add_init_script(MOCK)
    page.goto(origin)
    page.locator(".score-area").wait_for()
    button = lambda name: page.get_by_role("button", name=name, exact=True)
    provider = page.get_by_label("Local provider")
    current = page.get_by_label("Installed model")
    editor = page.get_by_label("Document text", exact=True)

    def select():
        editor.evaluate("""el=>{
          el.focus()
          el.setSelectionRange(el.value.indexOf('Moreover'),el.value.indexOf(' Suffix.'))
          el.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:350,clientY:300}))
        }""")
        button("Open Humanize").click()

    button("Settings").click()
    assert provider.input_value() == "rules" and page.evaluate("calls.length") == 0
    button("Detect local models").click()
    current.wait_for()
    assert current.locator("option").all_text_contents() == ["fixture:1b", "fixture:2b"]
    assert sorted(page.evaluate("calls.map(c=>c.path)")) == ["/api/tags", "/v1/models"]
    current.select_option("fixture:2b")
    button("Apply settings").click()
    button("New").click()
    selected = "Moreover, we tested the camera."
    source = "Prefix. " + selected + " Suffix."
    editor.fill(source)
    select()
    button("Humanize selection").click()
    page.get_by_text("Selection replaced and re-scanned").wait_for()
    assert editor.input_value() == "Prefix. We tested the camera. Suffix."
    assert editor.evaluate("el=>el.value.slice(el.selectionStart,el.selectionEnd)") == "We tested the camera."
    assert page.evaluate("JSON.parse(JSON.parse(calls.at(-1).body).messages[1].content).manuscript") == selected
    assert page.evaluate("JSON.parse(calls.at(-1).body).model") == "fixture:2b"
    button("Undo edit").click()
    assert editor.input_value() == source
    page.evaluate("window.unsafe = true")
    button("Humanize selection").click()
    page.get_by_text("Ollama did not confirm local weights.", exact=False).wait_for()
    assert editor.input_value() == source
    assert page.evaluate("calls.at(-1).path") == "/api/show"
    page.evaluate("window.unsafe = false")
    print("Discovery, Ollama stream, selection retention, undo and remote-weight rejection passed.")

    button("Settings").click()
    provider.select_option("llamacpp")
    button("Detect local models").click()
    current.wait_for()
    assert current.input_value() == "model.gguf"
    button("Apply settings").click()
    button("Humanize selection").click()
    page.get_by_text("Selection replaced and re-scanned").wait_for()
    assert editor.input_value() == "Prefix. We checked the camera. Suffix."
    assert page.evaluate("calls.at(-1).path") == "/v1/chat/completions"
    button("Undo edit").click()
    page.evaluate("window.unsafe = true")
    button("Humanize selection").click()
    page.get_by_text("llama.cpp must serve a local file", exact=False).wait_for()
    assert page.evaluate("calls.at(-1).path") == "/props"
    assert editor.input_value() == source
    print("llama.cpp SSE and non-local file rejection passed.")

    button("Settings").click()
    provider.select_option("webllm")
    assert not page.evaluate("window.mockLoads")
    button("Load or download WebGPU model").click()
    page.get_by_text("Preparing WebGPU model", exact=False).wait_for()
    # Keep the production CSP. Some browser builds refuse wait_for_function's
    # internal string evaluation in the page's main world.
    for _ in range(100):
        if page.evaluate("window.mockLoads") == 1:break
        page.wait_for_timeout(50)
    assert page.evaluate("window.mockLoads") == 1
    button("Cancel setup").click()
    assert page.evaluate("window.terminated") == 1
    button("Load or download WebGPU model").click()
    button("Unload model").wait_for()
    button("Apply settings").click()
    button("Humanize selection").click()
    page.get_by_text("Selection replaced and re-scanned").wait_for()
    assert editor.input_value() == "Prefix. We inspected the camera. Suffix."
    assert page.evaluate("JSON.parse(window.lastRequest.messages[1].content).manuscript") == selected
    button("Settings").click()
    button("Unload model").click()
    assert page.evaluate("window.terminated") == 2
    assert button("Apply settings").is_disabled()
    assert not blocked and not errors, (blocked, errors)
    print("WebGPU setup, cancellation, rewrite and unload passed with a simulated worker.")


if __name__ == "__main__":
    if not (BUILD / "index.html").exists():
        raise SystemExit("Build the standalone application first.")
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server, sync_playwright() as pw:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(headless=True, executable_path=str(EDGE) if EDGE.is_file() else None,
                                     args=["--disable-gpu", "--disable-sync", "--disable-background-networking"])
        try:
            exercise(browser, f"http://127.0.0.1:{server.server_port}/")
        finally:
            browser.close()
            server.shutdown()
