"""Smoke test the production bundle against an isolated loopback server and temporary SQLite DB.

Run with Python + playwright installed, after building dist and installing the backend.
By default launch an installed Edge on Windows, or a Playwright Chromium elsewhere.
"""
from __future__ import annotations

import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
SHOTS = WEB / ".playwright"
BACKEND = ROOT / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


def exercise(base):
    SHOTS.mkdir(exist_ok=True)
    errors, external = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True, executable_path=str(EDGE) if EDGE.is_file() else None,
            args=["--disable-background-networking", "--disable-sync", "--disable-gpu"],
        )
        page = browser.new_page(viewport={"width": 1440, "height": 945}, reduced_motion="reduce")
        page.set_default_timeout(6000)

        def local_only(route):
            url = urlsplit(route.request.url)
            if url.netloc == urlsplit(base).netloc:
                return route.continue_()
            external.append(route.request.url)
            return route.abort()

        page.route("**/*", local_only)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: print("console", m.text[:180]) if m.type == "error" else None)
        page.on("dialog", lambda d: d.accept())
        page.goto(base)
        button = lambda name: page.get_by_role("button", name=name, exact=True)
        shot = lambda name: page.screenshot(path=SHOTS / (name + ".png"), full_page=True)
        try:
            page.locator(".score-area").wait_for(timeout=15000)
            page.evaluate("document.fonts.ready")
            print("Example", page.locator(".overview").inner_text()[:550].encode("ascii", "replace"))
            for w, h in [(1440, 945), (1366, 768), (980, 690), (390, 860), (320, 680)]:
                page.set_viewport_size({"width": w, "height": h})
                page.wait_for_timeout(120)
                shot("light-" + str(w))
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.set_viewport_size({"width": 1440, "height": 945})
            button("Dark mode").click()
            shot("dark")
            button("Light mode").click()
            page.locator(".heat-strip button").nth(2).click()
            page.locator(".line-panel").wait_for()
            shot("line")
            page.get_by_text("All line scores", exact=True).click()
            assert page.locator(".line-scores button").count() == page.locator(".mirror [data-line]").count()
            page.locator(".line-scores button").last.click()
            expect(page.locator(".line-scores button").last).to_have_attribute("aria-pressed", "true")
            print("Viewports, theme and heatmap passed.")
            button("New").click()
            editor = page.get_by_label("Document text", exact=True)
            sample = ("An important study shows that a small garden can help a neighborhood. "
                      "Moreover, it is important to note that a large garden can help even more. "
                      "My neighbor planted roses near the fence, and the soil is good. ") * 3
            editor.fill(sample)
            button("Analyze text").first.click()
            page.locator(".score-area").wait_for()
            editor.dblclick(position={"x": 115, "y": 47})
            page.locator(".synonyms").first.wait_for()
            shot("synonyms")
            page.locator(".synonyms button").first.click()
            assert editor.input_value().startswith("A key study")
            button("Undo (Ctrl+Z)").click()
            expect(editor).to_have_value(sample)
            button("Redo (Ctrl+Y)").click()
            assert editor.input_value() != sample
            print("Analysis, thesaurus, undo and redo passed.")
            button("Humanize").click()
            button("Apply").first.wait_for()
            page.get_by_test_id("edit-delta").first.wait_for()
            shot("humanize")
            old = editor.input_value()
            button("Apply").first.click()
            assert old != editor.input_value()
            button("Settings").click()
            page.get_by_text("Dashboard licenses and font notices").wait_for()
            page.get_by_role("button", name="Setup", exact=True).first.click()
            page.locator(".model .notice").first.wait_for()
            shot("models")
            page.get_by_label("Local provider").select_option("rules")
            button("Apply settings").click()
            button("Paraphrase").click()
            for style in ("Creative", "Concise", "Technical", "Academic", "Conversational"):
                button(style).click()
                button("Paraphrase text").click()
                page.locator(".comparison").wait_for()
                page.get_by_test_id("rewrite-delta").wait_for()
                if style == "Academic":
                    shot("rewrite")
            button("Replace").click()
            page.get_by_title("Save to local history (Ctrl+S)").click()
            button("History").click()
            page.locator(".history-item").first.wait_for()
            page.locator(".history-item button").first.click()
            page.locator(".history-item").first.wait_for(state="hidden")
            print("Humanize, five limited rule styles, rescans, replace and draft history passed.")
            # Simulate a dropped number in one local-provider response to test the pre-replacement warning.
            editor.fill("The 3 gardens served 2,480 visitors in 2024.")
            def changed_number(route):
                route.fulfill(content_type="text/event-stream", body=(
                    'data: {"type":"token","text":"The gardens served 2,480 visitors in 2025."}\n\n'
                    'data: {"type":"done","provider":"rules"}\n\n'
                ))
            page.route("**/api/paraphrase/stream", changed_number, times=1)
            button("Paraphrase").click()
            button("Paraphrase text").click()
            page.get_by_text("Numbers changed", exact=True).wait_for()
            assert "2024" in page.locator(".number-warning").inner_text()
            assert "2025" in page.locator(".number-warning").inner_text()
            print("Controlled rewrite with mismatching numbers correctly warned before acceptance.")
            editor.fill(sample + " I made an extra note today.")
            button("Context profiles").click()
            page.get_by_label("Profile name", exact=True).fill("QA reference")
            button("Create profile").click()
            page.get_by_label("Reference sample", exact=True).fill(sample)
            button("Add sample").click()
            page.get_by_text("Reference saved.", exact=False).wait_for()
            button("Learning").click()
            shot("learning")
            button("Roll back").click()
            page.get_by_text("Last change reverted.").wait_for()
            button("Done").click()
            button("Scan context").click()
            page.get_by_label("Scan context text").fill(sample[:50])
            button("Done").click()
            button("Analyze text").first.click()
            page.locator(".score-area").wait_for()
            page.get_by_text("Verify this document").click()
            button("Confirm human").click()
            page.get_by_text("Verification recorded", exact=False).wait_for()
            print("Reference, rollback, scan context and feedback passed.")
            page.get_by_label("Upload document", exact=True).set_input_files({
                "name": "isolated.md", "mimeType": "text/markdown", "buffer": b"Some **local** writing.",
            })
            expect(editor).to_have_value("Some **local** writing.")
            print("File import passed.")
            assert not external, external
            assert not errors, errors
            print("PASS. No external page requests or client errors.")
        except Exception:
            shot("error")
            print("Errors", errors, external)
            print(page.locator("body").inner_text()[:1100].encode("ascii", "replace"))
            raise
        finally:
            browser.close()


def main():
    assert (WEB / "dist/index.html").is_file(), "Run npm run build first."
    with tempfile.TemporaryDirectory(dir=WEB, prefix=".qa-") as isolated:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        server = subprocess.Popen(
            [str(BACKEND if BACKEND.is_file() else sys.executable), "-m", "uvicorn",
             "backend.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
            cwd=ROOT, env={**os.environ, "SPYGLASS_DATA": isolated, "HF_HUB_OFFLINE": "1"},
        )
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("Isolated server failed to start.")
                with socket.socket() as probe:
                    probe.settimeout(.1)
                    if not probe.connect_ex(("127.0.0.1", port)):
                        break
                time.sleep(.1)
            else:
                raise RuntimeError("Server startup timed out.")
            exercise("http://127.0.0.1:" + str(port))
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
