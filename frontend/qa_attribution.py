"""Opt-in, download, offline reuse, deletion and file-import checks on an isolated site."""

import argparse
import json
from qa_pages import OUT, WEB, site, sync_playwright, expect

DEMO = """Urban green spaces play a pivotal role in fostering a sense of community, enhancing environmental sustainability, and promoting overall well-being. As cities continue to expand at an unprecedented pace, the integration of natural environments into the urban landscape has become increasingly important. Parks, community gardens, and green corridors offer residents a welcome respite from the demands of everyday life.

One of the most significant benefits of urban green spaces is their ability to mitigate the effects of climate change. Trees and vegetation absorb carbon dioxide, reduce surface temperatures, and improve air quality. Furthermore, green infrastructure can help manage stormwater runoff, thereby reducing the risk of flooding in densely populated areas.

In addition to their environmental benefits, urban green spaces provide opportunities for physical activity and social interaction. By creating accessible public spaces that cater to a diverse range of needs, cities can promote inclusivity and strengthen the social fabric of their communities.

In conclusion, the development of urban green spaces is an essential component of sustainable urban planning. By prioritizing the preservation and expansion of these vital resources, policymakers can ensure a healthier, more resilient future for generations to come."""


def check(base):
    with sync_playwright() as driver:
        browser = driver.chromium.launch(args=["--disable-gpu", "--disable-background-networking"])
        context = browser.new_context(viewport={"width": 1440, "height": 945}, reduced_motion="reduce")
        requests = []
        errors = []
        context.on("request", lambda req: requests.append((req.method, req.url)))
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        reloading = False

        def handle_dialog(dialog):
            if (dialog.type == "beforeunload" and reloading) or (
                dialog.type == "confirm" and dialog.message.startswith("Replace this document?")
            ):
                dialog.accept()
            else:
                errors.append("Unexpected dialog " + dialog.type)
                dialog.dismiss()

        page.on("dialog", handle_dialog)
        page.set_default_timeout(20000)
        page.goto(base, wait_until="domcontentloaded", timeout=60000)
        btn = lambda name: page.get_by_role("button", name=name, exact=True)
        btn("Offline ready").wait_for(timeout=90000)
        page.wait_for_function("!!navigator.serviceWorker.controller")
        panel = page.get_by_role("region", name="Model family comparison")
        editor = page.get_by_label("Document text", exact=True)
        enable = btn("Enable & show scores")
        fixtures = json.loads((WEB.parent / "data/sg22/fixtures.json").read_text(encoding="utf-8"))

        def open_panel(text=DEMO):
            btn("New").click()
            editor.fill(text)
            assert editor.input_value() == text and not page.locator(".score-area").count()
            btn("Analyze text").first.click()
            page.locator(".score-area").wait_for()
            assert editor.input_value() == text
            assert "SG-2.3" in page.locator(".score-area .detector-link").inner_text()
            assert page.locator(".score-area").get_attribute("data-mode") == "balanced"
            verdict = page.locator(".score-area").inner_text()
            btn("Fingerprint").click()
            panel.wait_for()
            return verdict

        def comparison():
            block = panel.get_by_role("status", name="AI family style scores")
            block.wait_for()
            rows = block.locator(".rank")
            assert sorted(rows.locator("span").all_text_contents()) == [
                "Claude", "Gemini", "Llama", "Mistral", "OpenAI (GPT)"
            ]
            values = rows.locator("i").evaluate_all("els=>els.map(e=>parseFloat(e.style.width))")
            assert values == sorted(values, reverse=True) and abs(sum(values) - 100) < 0.01
            for label, v in zip(rows.locator("b").all_text_contents(), values):
                assert label.endswith("%") and abs(float(label.strip("<>%")) - v) <= .101
            return block.inner_text()

        OUT.mkdir(exist_ok=True, parents=True)
        before = open_panel()
        expect(enable).to_be_enabled()
        expect(panel).to_contain_text("Non-Commercial Research")
        expect(panel).to_contain_text("2.63 MB")
        assert not any(url.endswith("/maa.bin") for _, url in requests)
        panel.screenshot(path=OUT / "fingerprint-enable.png")
        enable.click()
        initial = comparison()
        assert "Closest style" in initial
        btn("Remove family model").wait_for()
        page.screenshot(path=OUT / "attribution.png")
        btn("Overview").click()
        assert before == page.locator(".score-area").inner_text()
        assert sum(url.endswith("/maa.bin") for _, url in requests) == 1
        context.set_offline(True)
        reloading = True
        page.reload()
        reloading = False
        open_panel()
        assert comparison() == initial

        def fixture(name):
            return next(r["text"].strip() for r in fixtures if r["id"] == name)

        open_panel(fixture("H10"))
        expect(panel).to_contain_text("No comparison for this verdict")
        assert not panel.locator(".rank").count() and not enable.count()
        open_panel(fixture("G01"))
        uncertain = comparison()
        assert "No clear family match" in uncertain and uncertain != initial
        panel.get_by_text("Compare passage halves and model versions").click()
        table = panel.get_by_role("table", name="Style scores by passage half")
        expect(table.locator("tbody tr")).to_have_count(5)
        expect(table).to_contain_text("Gemini 2.5 Flash")
        for col in (2, 3):
            scores = table.locator(f"tbody td:nth-child({col})").all_text_contents()
            assert len(scores) == 5 and abs(sum(float(v.strip("<>%")) for v in scores) - 100) < .51
        for width in [320, 390, 768, 1440]:
            page.set_viewport_size({"width": width, "height": 945})
            assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
                [...document.querySelectorAll('.inspector,.family,.rank')].every(e => e.scrollWidth <= e.clientWidth+1)""")
            if width in (390, 1440):
                panel.screenshot(path=OUT / f"fingerprint-uncertain-{width}.png")
        btn("Remove family model").click()
        expect(enable).to_be_enabled()
        assert not panel.locator(".rank").count()
        panel.get_by_text("Already have the offline file?").click()
        picker = panel.locator("input[type=file]")
        picker.set_input_files(
            dict(name="maa.bin", mimeType="application/octet-stream", buffer=b"bad file")
        )
        panel.get_by_role("alert").wait_for()
        picker.set_input_files(WEB.parent / "data/sg22/maa/maa.bin")
        assert comparison() == uncertain
        btn("Remove family model").click()
        expect(enable).to_be_enabled()
        assert sum(url.endswith("/maa.bin") for _, url in requests) == 1
        assert not page.evaluate(
            "caches.keys().then(names=>names.some(k=>k.startsWith('spyglass-attribution:')))"
        )
        assert not errors, errors
        assert all(
            method == "GET" and url.startswith(base) and "?" not in url for method, url in requests
        )
        print("MAA consent, offline reuse, removal, bad-file rejection and import passed")
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--production", action="store_true")
    with site(parser.parse_args().production) as base:
        check(base)
