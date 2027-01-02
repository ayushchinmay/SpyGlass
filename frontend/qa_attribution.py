"""Opt-in, download, offline reuse, deletion and file-import checks on an isolated site."""

import argparse
import json
import re
from qa_pages import EDGE, OUT, WEB, site, sync_playwright, expect

DEMO = """Urban green spaces play a pivotal role in fostering a sense of community, enhancing environmental sustainability, and promoting overall well-being. As cities continue to expand at an unprecedented pace, the integration of natural environments into the urban landscape has become increasingly important. Parks, community gardens, and green corridors offer residents a welcome respite from the demands of everyday life.

One of the most significant benefits of urban green spaces is their ability to mitigate the effects of climate change. Trees and vegetation absorb carbon dioxide, reduce surface temperatures, and improve air quality. Furthermore, green infrastructure can help manage stormwater runoff, thereby reducing the risk of flooding in densely populated areas.

In addition to their environmental benefits, urban green spaces provide opportunities for physical activity and social interaction. By creating accessible public spaces that cater to a diverse range of needs, cities can promote inclusivity and strengthen the social fabric of their communities.

In conclusion, the development of urban green spaces is an essential component of sustainable urban planning. By prioritizing the preservation and expansion of these vital resources, policymakers can ensure a healthier, more resilient future for generations to come."""


# Synthetic prose only. Combine it with the public demo to exercise light alerts.
BENCH = """We put the bench in the wrong spot. I noticed it on Tuesday, when I sat down with my lunch and had to hold my hand over my eyes to see the road. I asked Vera who had picked the spot. She said I had, back in March, when the tree still had no leaves. She dug the little plan out of her desk and there was my name in blue ink. I took the plan home. By Friday I'd drawn a new spot on the back of it, in pencil this time."""


def excerpt(count, text=DEMO):
    # Match contractions and split hyphenated words as Quick scan does.
    words = list(re.finditer(r"[a-zA-Z]+(?:'[a-zA-Z]+)*", text))
    return text[:words[count].start()].strip()


def light_sample(mode):
    prose = (BENCH + "\n\n") * 7
    if mode == "strict":
        return excerpt(622, prose)
    return excerpt(431, prose) + "\n\n" + DEMO


def check(base, use_edge=False):
    with sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=str(EDGE) if use_edge else None,
                                         args=["--disable-gpu", "--disable-background-networking"])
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

        def open_panel(text=DEMO, exclude="", mode="balanced"):
            btn("New").click()
            page.get_by_label("Sensitivity mode", exact=True).select_option(mode)
            editor.fill(text)
            if exclude:
                btn("Scan context").click()
                page.get_by_label("Scan context text").fill(exclude)
                btn("Done").click()
            assert editor.input_value() == text and not page.locator(".score-area").count()
            btn("Analyze text").first.click()
            page.locator(".score-area").wait_for()
            assert editor.input_value() == text
            assert "SG-2.3" in page.locator(".score-area .detector-link").inner_text()
            assert page.locator(".score-area").get_attribute("data-mode") == mode
            verdict = page.locator(".score-area").inner_text()
            btn("Fingerprint").click()
            panel.wait_for()
            return verdict

        def comparison():
            block = panel.get_by_role("status", name="AI family style scores")
            block.wait_for()
            expect(panel).to_contain_text("MAA1")
            rows = block.locator(".rank")
            assert sorted(rows.locator("span").all_text_contents()) == [
                "Claude", "Gemini", "Llama", "Mistral", "OpenAI (GPT)"
            ]
            values = rows.locator("i").evaluate_all("els=>els.map(e=>parseFloat(e.style.width))")
            assert values == sorted(values, reverse=True) and abs(sum(values) - 100) < 0.01
            for label, v in zip(rows.locator("b").all_text_contents(), values):
                assert label.endswith("%") and abs(float(label.strip("<>%")) - v) <= .101
            return block.inner_text()

        def check_widths(case):
            for width in [320, 390, 768, 1440]:
                page.set_viewport_size({"width": width, "height": 945})
                assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
                    [...document.querySelectorAll('.inspector,.family,.rank')].every(e => e.scrollWidth <= e.clientWidth+1)""")
                if width in (390, 1440):
                    panel.screenshot(path=OUT / f"fingerprint-{case}-{width}.png")

        OUT.mkdir(exist_ok=True, parents=True)
        open_panel(light_sample("strict"), mode="strict")
        expect(enable).to_be_enabled()
        expect(panel).to_contain_text("Light assistance gives style scores only")
        open_panel(excerpt(97))
        expect(enable).to_be_enabled()
        expect(panel).to_contain_text("scores only")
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

        # Long light alerts must work with the already saved classifier in both
        # detector modes, without promoting even a high style score to a match.
        for mode in ("strict", "balanced"):
            verdict = open_panel(light_sample(mode), mode=mode)
            assert "Lightly AI-Assisted" in verdict
            scores = comparison()
            expect(panel).to_contain_text("622 original words")
            expect(panel).to_contain_text("Saved in this browser")
            assert "Style scores only" in scores and "Closest style" not in scores
            expect(panel.locator("table tbody tr")).to_have_count(5)
            if mode == "strict":
                check_widths("light")
            btn("Overview").click()
            assert page.locator(".score-area").inner_text() == verdict

        # A saved classifier must show five shares on the short alert, without
        # naming a match or offering a half-by-half comparison before 100 words.
        open_panel(excerpt(79) + "\nhttps://example.org/extra/words")
        expect(panel).to_contain_text("79 original words")
        expect(panel).to_contain_text("1 more original word to reach 80")
        assert not panel.locator(".rank").count() and not enable.count()
        by_count = {}
        for n in (80, 97, 99, 100):
            verdict = open_panel(excerpt(n))
            assert "Moderately AI-Assisted" in verdict
            scores = comparison()
            by_count[n] = scores
            expect(panel).to_contain_text(f"{n} original words")
            expect(panel).to_contain_text("Saved in this browser")
            if n < 100:
                assert "Style scores only" in scores and "Closest style" not in scores
                assert f"{100 - n} more original word" in scores
                assert not panel.locator("table").count()
                if n == 97:
                    panel.get_by_text("Reference models and limitations").click()
                    check_widths("short")
            else:
                assert "Style scores only" not in scores
                expect(panel.locator("table tbody tr")).to_have_count(5)
            btn("Overview").click()
            assert page.locator(".score-area").inner_text() == verdict

        source = "This supplied sentence must stay out of the comparison."
        open_panel(source + "\n\n" + excerpt(97) + "\nhttps://example.org/extra/words", exclude=source)
        expect(panel).to_contain_text("97 original words")
        assert comparison() == by_count[97]

        light = excerpt(110, BENCH + " " + BENCH) + " " + excerpt(50)
        assert "Lightly AI-Assisted" in open_panel(light)
        light_scores = comparison()
        book = "Chapter 1\n\n" + excerpt(97) + "\n\nChapter 2\n\n" + excerpt(100) + "\n\nChapter 3\n\n" + light
        btn("New").click()
        editor.fill(book)
        heading = page.get_by_role("heading", name="Book report", exact=True)
        assert editor.input_value() == book and not heading.count()
        btn("Analyze book").first.click()
        heading.wait_for()
        assert editor.input_value() == book
        page.get_by_text("SG-2.3 Quick scan · Balanced", exact=False).wait_for()
        btn("Fingerprint").click()
        selector = page.get_by_label("Passage to fingerprint")
        expect(selector.locator("option")).to_have_count(3)
        selector.select_option("0-0")
        expect(panel).to_contain_text("97 original words")
        assert comparison() == by_count[97]
        selector.select_option("1-0")
        expect(panel).to_contain_text("100 original words")
        assert comparison() == by_count[100]
        selector.select_option("2-0")
        expect(panel).to_contain_text("160 original words")
        assert comparison() == light_scores and "Style scores only" in light_scores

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
        check_widths("uncertain")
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
        print("MAA consent, offline reuse, 79/80/97/99/100/622 words, light alerts, exclusions, book parity, removal and import passed")
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--production", action="store_true")
    parser.add_argument("--edge", action="store_true")
    args = parser.parse_args()
    with site(args.production) as base:
        check(base, args.edge)
