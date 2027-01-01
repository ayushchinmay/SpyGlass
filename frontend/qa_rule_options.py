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

        def begin(text, *, changed=True):
            button("New").click()
            editor.fill(text)
            assert editor.input_value() == text and not page.locator(".score-area").count()
            button("Paraphrase").click()
            expect(panel).to_contain_text("Fast Offline Rules (Basic)")
            button("Academic").click()
            assert not panel.locator(".comparison").count()
            button("Paraphrase text").click()
            page.get_by_test_id("rewrite-delta" if changed else "no-rewrite").wait_for()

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

        def no_preview():
            page.get_by_test_id("no-rewrite").wait_for()
            assert not panel.locator(".comparison, .edit-delta").count()
            for name in ("Replace", "Copy", "Re-roll"):
                assert not panel.get_by_role("button", name=name, exact=True).count()

        protected = 'She wrote “in order to” in the margin [2].'
        begin(protected, changed=False)
        no_preview()
        expect(editor).to_have_value(protected)
        expect(panel).to_contain_text("No safe change found")
        single = "The windows were open the next morning."
        begin(single)
        assert preview(single) == "The next morning, the windows were open."
        expect(button("Replace")).to_be_enabled()
        expect(button("Re-roll")).to_be_disabled()
        expect(panel).to_contain_text("One option available")

        popup = page.get_by_role("dialog", name="Thesaurus")

        def select(prefix, marked, suffix, scan=False):
            text = prefix + marked + suffix
            button("New").click()
            editor.fill(text)
            expect(editor).to_have_value(text)
            if scan:
                assert not page.locator(".score-area").count()
                button("Analyze text").click()
                expect(page.locator(".score-area .detector-link")).to_contain_text("SG-2.3")
                expect(page.locator(".mirror .highlight.paint").filter(has_text=marked)).to_have_count(1)
                expect(editor).to_have_value(text)
            editor.evaluate("""(el, [prefix, marked]) => {
                el.focus()
                el.setSelectionRange(prefix.length, prefix.length + marked.length)
            }""", [prefix, marked])
            editor.press("Alt+ArrowDown")
            popup.wait_for()
            return text

        def open_panel(marked):
            popup.get_by_role("button", name="Paraphrase selection").click()
            expect(panel.locator("blockquote")).to_have_text(marked)
            expect(panel).to_contain_text("Fast Offline Rules (Basic)")
            assert not panel.locator(".comparison").count()

        # Reject even a known substitution when only the inside of a quote is marked.
        text = select('The label reads “', 'in order to', '”.')
        popup.get_by_text("Suggest another phrase").click()
        expect(popup).to_contain_text("No safe alternative")
        assert not popup.locator("button.phrase").count()
        open_panel("in order to")
        button("Paraphrase selection").click()
        no_preview()
        expect(editor).to_have_value(text)

        # Concise must not rank a weaker term above a requirement by length.
        text = select("Eye protection is ", "essential", " during training.")
        open_panel("essential")
        button("Concise").click()
        button("Paraphrase selection").click()
        page.get_by_test_id("rewrite-delta").wait_for()
        expect(panel.locator(".comparison > div").nth(3)).to_have_text("necessary")
        expect(button("Re-roll")).to_be_disabled()
        button("Replace").click()
        expect(editor).to_have_value("Eye protection is necessary during training.")
        button("Undo (Ctrl+Z)").click()
        expect(editor).to_have_value(text)

        # A real selection with a non-BMP prefix. Borrow punctuation for parsing
        # without letting Replace swallow or double the period.
        for width in (390, 1440):
            page.set_viewport_size({"width": width, "height": 915})
            prefix, marked = "📋 Notes from the meeting. ", "The proposal was approved by the board"
            suffix = (". Our next meeting will be held at the library on Friday afternoon. "
                      "The agenda includes a review of the budget and an update from the volunteer committee. "
                      "Please bring a printed copy of the timetable and a list of any changes you want to discuss. "
                      "Anyone who cannot attend can leave a note with the staff at the front desk. "
                      "We will distribute a summary to all members once the final minutes are available.")
            text = select(prefix, marked, suffix, scan=True)
            popup.get_by_text("Suggest another phrase").click()
            expect(popup.locator("button.phrase")).to_have_text("The board approved the proposal")
            open_panel(marked)
            for style in ("Creative", "Concise", "Academic", "Technical", "Conversational"):
                button(style).click()
                expect(panel.locator(".comparison")).to_have_count(0)
                expect(editor).to_have_value(text)
                button("Paraphrase selection").click()
                page.get_by_test_id("rewrite-delta").wait_for()
                before, after = panel.locator(".comparison > div").all_text_contents()[2:]
                assert before == marked and after == "The board approved the proposal", (style, before, after)
                expect(button("Replace")).to_be_enabled()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            button("Replace").click()
            expect(editor).to_have_value(prefix + after + suffix)
            button("Undo (Ctrl+Z)").click()
            expect(editor).to_have_value(text)
        assert not problems, problems
        browser.close()
        print("Offline desktop and mobile selections, five styles, distinct re-roll, apply, undo and empty states passed")


if __name__ == "__main__":
    check()
