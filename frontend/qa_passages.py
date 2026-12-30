"""Offline Pages checks for passage navigation, style changes and memory-only draft comparison."""
from pathlib import Path
import argparse
from qa_pages import site, sync_playwright

INTRO = (
    "I walked past the shop and I saw my old bike in the window. "
    "I thought I had sold it to my cousin when I moved last summer. "
    "I had painted my name on the back so I knew it was mine. "
    "I rang my sister and I asked her if I should buy it back. "
    "I told her I could still see the tape on the left handlebar."
)
FORMAL = (
    "In the rapidly evolving landscape of urban mobility, it is essential to recognize the pivotal role of sustainable transportation in fostering a more inclusive, resilient, and environmentally conscious community. "
    "Furthermore, by leveraging innovative technologies and embracing a holistic approach to resource allocation, municipalities can effectively address complex environmental challenges while promoting equitable access to essential services for all residents. "
    "Moreover, the integration of sustainable infrastructure into comprehensive urban planning strategies underscores the importance of collaboration among diverse stakeholders to ensure a more sustainable and prosperous future for generations to come."
)
TEXT = INTRO + "\n\n" + FORMAL + "\n\n" + INTRO.replace("shop", "station")
EARLIER = TEXT.replace("old bike","red bicycle").replace("last summer","in May")


def test_review(output):
    output.mkdir(parents=True, exist_ok=True)
    with site(False) as base, sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--disable-gpu"])
        ctx = browser.new_context(viewport=dict(width=1440,height=960), reduced_motion="reduce")
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: errors.append("Unexpected request") if
                not r.url.startswith(base) or r.method != 'GET' or 'neural.worker' in r.url or '.wasm' in r.url else None)
        def dialog(d):
            if d.type == "confirm" and d.message.startswith("Replace this document?"):
                d.accept()
            else:
                errors.append(d.type)
                d.dismiss()
        page.on("dialog", dialog)
        btn = lambda n: page.get_by_role("button",name=n,exact=True).first
        page.set_default_timeout(12000)
        page.goto(base)
        btn("Offline ready").wait_for(timeout=45000)
        page.wait_for_function("!!navigator.serviceWorker.controller")
        ctx.set_offline(True)
        page.reload()
        area = page.locator(".score-area")
        area.wait_for()
        btn("New").click()
        editor = page.get_by_label("Document text",exact=True)
        editor.fill(TEXT)
        assert editor.input_value()==TEXT and not area.count()
        btn("Analyze text").click()
        area.wait_for()
        assert "SG-2.3" in area.locator(".detector-link").inner_text()
        assert area.get_attribute("data-mode")=="balanced"
        before = (area.inner_text(),area.get_attribute("data-binary"))
        def unchanged():
            area.wait_for()
            assert before == (area.inner_text(),area.get_attribute("data-binary"))
            assert editor.input_value()==TEXT
        summary = lambda name: page.locator(".disclosure > summary").filter(has_text=name)
        for selector in [".review-entry:has(.review-excerpt)",".review-entry:not(:has(.review-excerpt))"]:
            summary("Passage review").click()
            entry = page.locator(selector).first
            assert entry.count(), page.locator(".passage-review").inner_text()[:350]
            entry.scroll_into_view_if_needed()
            if "not" not in selector:
                page.locator(".passage-review").screenshot(path=output/"passages.png")
            entry.click()
            assert page.locator(".line-panel blockquote").text_content() in TEXT
            btn("Overview").click()
            unchanged()
        summary("Compare drafts").click()
        earlier = page.get_by_role("textbox",name="Earlier draft",exact=True)
        earlier.fill(TEXT)
        btn("Compare versions").click()
        page.get_by_text("The two versions are identical.").wait_for()
        earlier.fill(EARLIER)
        assert earlier.input_value()==EARLIER
        btn("Compare versions").click()
        diff=page.locator(".draft-diff")
        for ignore, expected in (("DEL",TEXT),("INS",EARLIER)):
            assert diff.evaluate("(el,k)=>Array.from(el.childNodes).filter(n=>n.nodeName!==k).map(n=>n.textContent).join('')",ignore)==expected
        for width in (1440,768,390,320):
            page.set_viewport_size(dict(width=width,height=900))
            diff.scroll_into_view_if_needed()
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
            for el in [diff, earlier, summary("Compare drafts"),summary("Passage review")]:
                rect=el.bounding_box()
                assert rect and rect['x']>=0 and rect['x']+rect['width']<=width+1, (width,rect)
            if width==390:
                page.screenshot(path=output/"comparison-mobile.png")
            unchanged()
        page.set_viewport_size(dict(width=1440,height=950))
        page.locator(".draft-links button").first.click()
        assert "old bike" in page.locator(".line-panel blockquote").inner_text()
        btn("Overview").click()
        unchanged()
        assert earlier.input_value()==EARLIER
        btn("Clear earlier draft").click()
        assert not earlier.input_value() and not diff.count()
        earlier.fill(EARLIER)
        btn("New").click()
        editor.fill(INTRO + " " + FORMAL)
        assert not area.count() and editor.input_value()==INTRO+" "+FORMAL
        btn("Analyze text").click()
        area.wait_for()
        summary("Compare drafts").click()
        assert not earlier.input_value()
        assert not errors,errors
        browser.close()
        print("Offline passage and style inspection, draft round trip, score stability and four widths passed.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    test_review(parser.parse_args().out)
