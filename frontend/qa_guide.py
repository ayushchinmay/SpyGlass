"""Guide navigation, retained edits and keyboard access with an offline browser."""
import argparse
from playwright.sync_api import expect, sync_playwright
from qa_pages import OUT, site


def verify(browser, base):
    for width in (320, 390, 768, 1440):
        ctx = browser.new_context(viewport=dict(width=width, height=900), reduced_motion="reduce")
        page = ctx.new_page()
        errors = []
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.set_default_timeout(12000)
        page.goto(base)
        btn = lambda n: page.get_by_role("button",name=n,exact=True)
        btn("Offline ready").wait_for()
        page.wait_for_function("!!navigator.serviceWorker.controller")
        ctx.set_offline(True)
        if width==390:
            btn("Dark mode").click()
        btn("New").click()
        editor=page.get_by_label("Document text",exact=True)
        text="First line. We made a choice to use a high quality tool to measure color. Final line."
        editor.fill(text)
        btn("Guide and FAQ").click()
        guide=page.get_by_role("dialog",name="Guide & FAQ")
        expect(guide).to_be_visible()
        assert page.url.endswith("#guide")
        page.get_by_text("What does Inconclusive mean?",exact=False).first.click()
        page.evaluate("document.fonts.ready")
        assert guide.evaluate("e=>e.scrollWidth <= e.clientWidth"),width
        if width in (390,1440):
            OUT.mkdir(parents=True,exist_ok=True)
            page.screenshot(path=OUT/("guide-"+str(width)+".png"))
        search=page.get_by_label("Search the guide")
        search.fill("thesaurus")
        btn("Privacy").click()
        btn("Clear filters").click()
        search.fill("synonyms")
        expect(guide.locator("details")).to_have_count(1)
        for href in guide.locator("footer a").evaluate_all("a=>a.map(e=>e.href)"):
            assert page.evaluate("async u=>(await fetch(u)).ok",href)
        page.keyboard.press("Escape")
        expect(guide).to_have_count(0)
        expect(editor).to_have_value(text)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),width
        if width==1440:
            editor.evaluate("e=>{e.focus();e.setSelectionRange(e.value.indexOf('We made'),e.value.indexOf(' Final'))}")
            editor.press("Alt+ArrowDown")
            btn("Open Humanize").click()
            page.get_by_text("Editing preferences").click()
            page.get_by_label("Spelling",exact=True).select_option("UK")
            btn("Humanize selection").click()
            expect(editor).to_have_value("First line. We chose to use a high-quality tool to measure colour. Final line.")
            btn("Undo (Ctrl+Z)").click()
            expect(editor).to_have_value(text)
        btn("Guide and FAQ").click()
        btn("Back to editor").click()
        expect(guide).to_have_count(0)
        direct=ctx.new_page()
        direct.goto(base+"#guide")
        direct.get_by_role("button",name="Back to editor").click()
        expect(direct.get_by_role("dialog")).to_have_count(0)
        assert not errors,errors
        ctx.close()
        print("Offline guide, notices, editing and draft retention",width,flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--production",action="store_true")
    with site(parser.parse_args().production) as base,sync_playwright() as p:
        browser=p.chromium.launch(args=["--disable-background-networking","--disable-gpu"])
        verify(browser,base)
        browser.close()
