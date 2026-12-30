"""Exercise the hover dictionary offline on a fresh Pages build in Chromium."""
from __future__ import annotations

import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

import qa_pages


def check(browser, url: str, touch=False):
    size = dict(width=320, height=680) if touch else dict(width=1440, height=945)
    context = browser.new_context(viewport=size, has_touch=touch, reduced_motion="reduce")
    page = context.new_page()
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(url)
    page.get_by_text("Offline ready", exact=True).first.wait_for(state="attached")
    context.set_offline(True)
    page.reload()
    button = lambda name: page.get_by_role("button", name=name, exact=True)
    editor = page.get_by_label("Document text", exact=True)
    popup = page.get_by_role("dialog", name="Thesaurus")
    options = popup.locator(".synonyms button")
    button("New").click()
    page.evaluate("document.fonts.ready")

    def positioned():
        box = popup.bounding_box()
        assert box and box["x"] >= 0 and box["y"] >= 0
        assert box["x"] + box["width"] <= size["width"]
        assert box["y"] + box["height"] <= size["height"]
        assert popup.evaluate("el => el.scrollWidth <= el.clientWidth")

    if touch:
        editor.fill("My choice is “important,” today.")
        # Exercise touchend and range updates without relying on the OS selection menu.
        editor.evaluate("""el => {
          el.focus()
          el.dispatchEvent(new PointerEvent('pointerdown', {pointerType:'touch', bubbles:true}))
          el.setSelectionRange(13, 25)
          el.dispatchEvent(new TouchEvent('touchend', {bubbles:true}))
        }""")
        expect(options.first).to_have_text("“key,”")
        positioned()
        options.first.tap()
        expect(editor).to_have_value("My choice is “key,” today.")
        expect(popup).to_be_hidden()
        assert not errors, errors
        context.close()
        print("Narrow touch layout, punctuation and replacement passed.")
        return

    original = "An important study shows what changed. " * 4
    editor.fill(original)
    button("Analyze text").first.click()
    page.locator(".score-area").wait_for()
    editor.click(position=dict(x=115, y=47))
    expect(button("Lines")).to_have_attribute("aria-pressed", "true")
    button("Overview").click()
    editor.dblclick(position=dict(x=115, y=47))
    expect(options.first).to_have_text("A key")
    assert 1 <= options.count() <= 4
    positioned()
    button("More").click()
    assert options.count() > 4
    expect(button("Overview")).to_have_attribute("aria-pressed", "true")
    button("Fewer").click()
    options.first.click()
    expect(editor).to_have_value(original.replace("An important", "A key", 1))
    expect(popup).to_be_hidden()
    button("Undo (Ctrl+Z)").click()
    expect(editor).to_have_value(original)
    button("Redo (Ctrl+Y)").click()
    expect(editor).to_have_value(original.replace("An important", "A key", 1))

    prefix = "A sentence before the target.\n" * 10 + "🚲 We felt "
    editor.fill(prefix + "Happy")
    editor.press("Control+End")
    editor.press("Control+Shift+ArrowLeft")
    expect(options.first).to_have_text("Glad")
    positioned()
    # The keyboard shortcut must anchor near the word, even well below the first line.
    box = popup.bounding_box()
    word_y = editor.evaluate("""el => {
      const style = getComputedStyle(el)
      return el.getBoundingClientRect().top + parseFloat(style.paddingTop)
        + 10.5 * parseFloat(style.lineHeight) - el.scrollTop
    }""")
    assert min(abs(box["y"] - word_y), abs(box["y"] + box["height"] - word_y)) < 32
    editor.press("Tab")
    expect(options.first).to_be_focused()
    page.keyboard.press("Escape")
    expect(editor).to_be_focused()
    expect(popup).to_be_hidden()
    editor.press("Alt+ArrowDown")
    expect(options.first).to_be_visible()
    editor.press("Tab")
    page.keyboard.press("Enter")
    expect(editor).to_have_value(prefix + "Glad")

    editor.fill("Try xyzzzyqwerty")
    editor.press("Control+End")
    editor.press("Control+Shift+ArrowLeft")
    expect(popup).to_contain_text("No exact entry")
    page.get_by_label("Document title").click()
    expect(popup).to_be_hidden()
    expect(editor).to_have_value("Try xyzzzyqwerty")

    editor.fill("very important")
    editor.press("Control+a")
    expect(options.first).to_be_visible()
    button("Open Humanize").click()
    expect(page.get_by_test_id("humanize-scope")).to_contain_text("very important")
    assert not errors, errors
    context.close()
    print("Offline word and phrase lookup, article, undo, keyboard, focus and click-away passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", type=Path, default=qa_pages.SITE)
    qa_pages.SITE = parser.parse_args().site.resolve()
    with qa_pages.site(False) as url, sync_playwright() as p:
        browser = p.chromium.launch(args=["--disable-background-networking", "--disable-gpu"])
        check(browser, url)
        check(browser, url, touch=True)
        browser.close()
