"""Exercise browser-only Paraphrase options on a freshly cached local Pages build."""
from qa_pages import site, sync_playwright, expect


def check():
    with site(False) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--disable-gpu", "--disable-background-networking"])
        ctx = browser.new_context(viewport={"width": 390, "height": 915}, reduced_motion="reduce")
        page = ctx.new_page()
        page.set_default_timeout(10000)
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        ctx.on("request", lambda r: problems.append("unexpected network request")
               if not r.url.startswith(url) or r.method != "GET" or r.post_data or "?" in r.url else None)

        def dialog(d):
            if d.type == "confirm" and d.message.startswith("Replace this document?"):
                d.accept()
            else:
                problems.append(d.type)
                d.dismiss()

        page.on("dialog", dialog)

        def button(name):
            return page.get_by_role("button", name=name, exact=True).first

        page.goto(url)
        button("Offline ready").wait_for(timeout=60000)
        page.wait_for_function("!!navigator.serviceWorker.controller")
        ctx.set_offline(True)
        page.reload()
        expect(page.locator(".score-area .detector-link")).to_contain_text("SG-2.3")
        editor = page.get_by_label("Document text", exact=True)
        panel = page.locator(".paraphrase")

        def begin(text):
            button("New").click()
            editor.fill(text)
            assert editor.input_value() == text and not page.locator(".score-area").count()
            button("Paraphrase").click()
            expect(panel).to_contain_text("Fast Offline Rules (Basic)")
            button("Academic").click()
            assert not panel.locator(".comparison").count()
            button("Paraphrase text").click()
            page.get_by_test_id("rewrite-delta").wait_for()

        def preview(text):
            assert editor.input_value() == text
            before, after = panel.locator(".comparison > div").all_text_contents()[2:]
            assert before == text
            return after

        draft = "We tested two samples, but the result did not explain the discrepancy."
        begin(draft)
        first = preview(draft)
        assert first != draft
        expect(button("Re-roll")).to_be_enabled()
        button("Re-roll").click()
        page.get_by_test_id("rewrite-delta").wait_for()
        second = preview(draft)
        assert first != second != draft
        assert all("did not explain" in x for x in (first, second))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        button("Replace").click()
        expect(editor).to_have_value(second)
        button("Undo (Ctrl+Z)").click()
        expect(editor).to_have_value(draft)

        only = "The next morning, the windows were open."
        begin(only)
        expect(button("Re-roll")).to_be_disabled()
        assert preview(only) == only
        expect(button("Replace")).to_be_disabled()
        expect(panel).to_contain_text("No safe change found")
        single = "The windows were open the next morning."
        begin(single)
        assert preview(single) == only
        expect(button("Replace")).to_be_enabled()
        expect(button("Re-roll")).to_be_disabled()
        expect(panel).to_contain_text("One option available")
        assert not problems, problems
        browser.close()
        print("Offline mobile option selection, distinct re-roll, apply, undo, single and empty states passed")


if __name__ == "__main__":
    check()
