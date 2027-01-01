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
      {name:'fixture:1b'}, {name:'fixture:2b'}, {name:'hidden:cloud'}, {name:'external',remote_host:'remote'},
      {name:'nomic-embed-text'}, {name:'embeddinggemma:latest'}]})
    case '/v1/models': return json({data:[{id:'model.gguf'}]})
    case '/api/show': return json({model_info:{family:'qwen'},details:{format:'gguf'},remote_host:window.unsafe?'remote':'',
      capabilities:window.embedding?['embedding']:['completion']})
    case '/props': return json({model_path:window.unsafe?'//remote/share/model':'model.gguf'})
    case '/api/chat':
      if (window.candidate) return Promise.resolve(new Response(
        JSON.stringify({message:{content:window.candidate},done:true}) + '\n'))
      return Promise.resolve(new Response(
      '{"message":{"content":"We "}}\n{"message":{"content":"tested the camera."},"done":true}\n'))
    case '/v1/chat/completions': return Promise.resolve(new Response(
      'data: {"choices":[{"delta":{"content":"We checked "}}]}\n\ndata: {"choices":[{"delta":{"content":"the camera."}}]}\n\ndata: [DONE]\n\n'))
  }
  throw Error('Unexpected route')
}
"""


def confirm_replace(dialog, errors):
    if dialog.type == "confirm" and dialog.message.startswith("Replace this document?"):
        dialog.accept()
    else:
        errors.append("Unexpected " + dialog.type)
        dialog.dismiss()


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BUILD), **kwargs)


def temporary_picker(browser, origin):
    with browser.new_context(service_workers="block", viewport={"width": 390, "height": 915},
                             reduced_motion="reduce") as context:
        page = context.new_page()
        errors = []
        page.set_default_timeout(10000)
        page.add_init_script(MOCK)
        page.on("pageerror", lambda error: errors.append(str(error)))
        context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(origin)
                      else (errors.append(r.request.url), r.abort()))

        page.on("dialog", lambda d: confirm_replace(d, errors))
        page.goto(origin)
        page.locator(".score-area").wait_for()
        assert "SG-2.3" in page.locator(".score-area .detector-link").inner_text()
        button = lambda name: page.get_by_role("button", name=name, exact=True).first
        button("New").click()
        editor = page.get_by_label("Document text", exact=True)
        draft = "The road closed for the night."
        editor.fill(draft)
        assert editor.input_value() == draft and not page.locator(".score-area").count()
        button("Paraphrase").click()
        assert page.evaluate("calls.length") == 0
        button("Find a local model for broader rewrites").click()
        picker = page.get_by_label("Rewrite engine for this tab")
        picker.select_option(label="Ollama · fixture:2b")
        assert picker.locator("option").count() == 4
        assert sorted(page.evaluate("calls.map(c => c.path)")) == ["/api/tags", "/v1/models"]
        assert page.evaluate("calls.every(c => !c.body) && document.documentElement.scrollWidth <= innerWidth")
        page.evaluate("window.candidate = 'The road closed permanently.'")
        assert editor.input_value() == draft and not page.locator(".comparison").count()
        button("Paraphrase text").click()
        page.get_by_test_id("rewrite-delta").wait_for()
        assert page.evaluate("JSON.parse(calls.at(-1).body).model") == "fixture:2b"
        assert page.evaluate("JSON.parse(JSON.parse(calls.at(-1).body).messages[1].content).manuscript") == draft
        assert "A time limit changed" in page.locator(".paraphrase").inner_text()
        assert button("Replace").is_disabled() and editor.input_value() == draft
        for echo in (draft, "  THE road closed for the night! "):
            page.evaluate("value=>window.candidate=value", echo)
            button("Re-roll" if echo == draft else "Paraphrase text").click()
            page.get_by_test_id("no-rewrite").wait_for()
            assert not page.locator(".paraphrase .comparison, .paraphrase .edit-delta").count()
            assert not page.locator(".paraphrase").get_by_role("button", name="Copy", exact=True).count()
            assert editor.input_value() == draft
        picker.select_option(value="-1")
        page.locator(".comparison").wait_for(state="detached")
        button("Settings").click()
        assert page.get_by_label("Local provider").input_value() == "rules"
        assert not errors, errors
        print("Temporary local model, metadata-only discovery and duration protection passed.")


def exercise(browser, origin):
    context = browser.new_context(service_workers="block", reduced_motion="reduce")
    page = context.new_page()
    page.set_default_timeout(6500)
    blocked, errors = [], []
    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin)
                  else (blocked.append(route.request.url), route.abort()))
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("dialog", lambda d: confirm_replace(d, errors))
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
    assert provider.locator("option").evaluate_all("xs => xs.map(x => x.value)") == ["rules", "ollama", "llamacpp"]
    assert provider.locator("option").first.inner_text() == "Fast Offline Rules (Basic)"
    page.get_by_text("Local network & CORS help").click()
    page.get_by_text("OLLAMA_ORIGINS="+origin.rstrip("/"), exact=True).wait_for()
    button("Detect local models").click()
    current.wait_for()
    assert current.locator("option").all_text_contents() == ["fixture:1b", "fixture:2b"]
    assert sorted(page.evaluate("calls.map(c=>c.path)")) == ["/api/tags", "/v1/models"]
    current.select_option("fixture:2b")
    page.evaluate("window.embedding=true")
    button("Test connection").click()
    page.get_by_text("Select a text generation model.", exact=False).wait_for()
    page.evaluate("window.embedding=false")
    button("Test connection").click()
    page.get_by_text("Ollama confirmed local model metadata.", exact=False).wait_for()
    assert page.evaluate("calls.every(c => !c.body || c.body === JSON.stringify({model:'fixture:2b'}))")
    button("Apply settings").click()
    button("New").click()
    selected = "Moreover, we tested the camera."
    source = "Prefix. " + selected + " Suffix."
    editor.fill(source)
    select()
    button("Humanize selection").click()
    page.get_by_text("Selection replaced and re-scanned").wait_for()
    assert editor.input_value() == "Prefix. We tested the camera. Suffix."
    page.get_by_test_id("rewrite-delta").wait_for()
    page.locator(".selection-edit .comparison del").first.wait_for()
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

    page.evaluate("window.candidate='We tested 29 cameras.'")
    button("Humanize selection").click()
    page.get_by_text("Numbers changed", exact=True).wait_for()
    page.get_by_test_id("rewrite-delta").wait_for()
    assert editor.input_value() == source
    button("Paraphrase").click()
    page.evaluate("text=>window.candidate=text", selected)
    assert page.locator(".paraphrase blockquote").text_content() == selected
    button("Paraphrase selection").click()
    page.get_by_test_id("no-rewrite").wait_for()
    assert not page.locator(".paraphrase .comparison, .paraphrase .edit-delta").count()
    assert editor.input_value() == source
    for style, candidate in [
        ("Creative", "We tested 99 cameras."),
        ("Technical", "We did not test the camera."),
        ("Conversational", "We might test the camera."),
        ("Academic", "We tested the Nikon camera."),
        ("Technical", "We must test the camera."),
        ("Concise", "We tested the camera."),
    ]:
        page.evaluate("value=>window.candidate=value", candidate)
        button(style).click()
        button("Paraphrase selection").click()
        page.get_by_test_id("rewrite-delta").wait_for()
        assert page.locator(".comparison > div").nth(3).text_content() == candidate
        assert button("Replace").is_enabled() == (style == "Concise"), style
        assert page.locator(".paraphrase").get_by_role("button", name="Copy", exact=True).is_enabled() == (style == "Concise")
        assert editor.input_value() == source
    page.evaluate("window.candidate=null")
    page.locator(".tabs button").filter(has_text="Humanize").click()
    print("Selected Humanize and all five Paraphrase styles rescored, unsafe edits blocked.")

    button("Settings").click()
    provider.select_option("llamacpp")
    button("Detect local models").click()
    current.wait_for()
    assert current.input_value() == "model.gguf"
    button("Test connection").click()
    page.get_by_text("llama.cpp confirmed local model metadata.", exact=False).wait_for()
    assert page.evaluate("calls.at(-1).path==='/props' && !calls.at(-1).body")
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
    assert not blocked and not errors, (blocked, errors)
    context.close()


def offline_rules(browser, origin):
    """Independent writing samples, no external model or benchmark material."""
    context = browser.new_context(reduced_motion="reduce")
    page = context.new_page()
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("dialog", lambda d: confirm_replace(d, errors))
    page.goto(origin)
    button = lambda name: page.get_by_role("button", name=name, exact=True)
    button("Offline ready").wait_for()
    context.set_offline(True)
    button("New").click()
    editor = page.get_by_label("Document text", exact=True)
    source = ("Moreover, we made a choice to use a high quality tool in order to examine the samples. "
              "We checked 12 pieces from each box. We did not remove the labels. "
              "A loose cap might explain why one batch took longer to cool than the others. "
              "The team recorded the time on a slip of paper and taped it to the edge of the tray. "
              "We then put the tray on the bench nearest the window. "
              "The next morning I took a photograph of each box before the courier arrived.")
    editor.fill(source)
    button("Analyze text").first.click()
    page.locator(".score-area").wait_for()
    initial = float(page.locator(".score-gauge").get_attribute("data-score"))
    page.locator(".tabs button").filter(has_text="Humanize").click()
    first = page.locator(".suggestion").filter(has=button("Apply")).first
    first.get_by_test_id("edit-delta").wait_for()
    assert first.get_by_role("button", name="Apply").is_enabled()
    button("Paraphrase").click()
    for style in ("Creative", "Concise", "Technical", "Academic", "Conversational"):
        button(style).click()
        button("Paraphrase text").click()
        delta = page.get_by_test_id("rewrite-delta")
        delta.wait_for()
        assert abs(float(delta.get_attribute("data-before")) - initial) < 1e-6
        revised = page.locator(".comparison > div").nth(3).text_content()
        assert revised != source and "12" in revised and "might" in revised
        assert ("not" in revised or "n’t" in revised or "n't" in revised)
        assert button("Replace").is_enabled(), style
        assert editor.input_value() == source
    for width in (320, 390, 768, 1440):
        page.set_viewport_size(dict(width=width, height=900))
        assert page.locator(".paraphrase").evaluate("el=>el.scrollWidth<=el.clientWidth+1"), width
    expected = float(delta.get_attribute("data-after"))
    button("Replace").click()
    assert editor.input_value() == revised
    button("Overview").click()
    page.locator(".score-area").wait_for()
    assert abs(float(page.locator(".score-gauge").get_attribute("data-score")) - expected) < 1e-6
    assert not errors, errors
    context.close()
    print("Offline full-document rules, five previews, score parity, preservation and four panel widths passed.")


if __name__ == "__main__":
    if not (BUILD / "index.html").exists():
        raise SystemExit("Build the standalone application first.")
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server, sync_playwright() as pw:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(headless=True, executable_path=str(EDGE) if EDGE.is_file() else None,
                                     args=["--disable-gpu", "--disable-sync", "--disable-background-networking"])
        try:
            temporary_picker(browser, f"http://127.0.0.1:{server.server_port}/")
            exercise(browser, f"http://127.0.0.1:{server.server_port}/")
            offline_rules(browser, f"http://127.0.0.1:{server.server_port}/")
        finally:
            browser.close()
            server.shutdown()
