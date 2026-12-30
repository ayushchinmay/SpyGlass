"""Opt-in, download, offline reuse, deletion and file-import checks on an isolated site."""

import argparse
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
        page.on("dialog", lambda d: d.accept())
        page.set_default_timeout(20000)
        page.goto(base, wait_until="domcontentloaded", timeout=60000)
        btn = lambda name: page.get_by_role("button", name=name, exact=True)
        btn("Offline ready").wait_for(timeout=90000)
        page.wait_for_function("!!navigator.serviceWorker.controller")
        panel = (
            page.locator("details")
            .filter(has=page.get_by_text("Model family comparison", exact=True))
            .last
        )

        def open_panel():
            btn("New").click()
            page.get_by_label("Document text", exact=True).fill(DEMO)
            btn("Analyze text").first.click()
            page.locator(".score-area").wait_for()
            print(page.locator(".score-area").inner_text().replace("\n", " "), flush=True)
            page.get_by_text("Model family comparison", exact=True).click()
            panel.get_by_label("Comparison model").select_option("maa1")
            expect(panel).to_contain_text("Non-Commercial Research")

        def comparison():
            block = panel.get_by_role("status")
            block.wait_for()
            assert block.locator(".rank").count() in [0, 5]
            return block.inner_text()

        open_panel()
        before = page.locator(".score-area").inner_text()
        expect(btn("Download & compare")).to_be_disabled()
        assert not any(url.endswith("/maa.bin") for _, url in requests)
        panel.get_by_role("checkbox").check()
        btn("Download & compare").click()
        initial = comparison()
        assert before == page.locator(".score-area").inner_text()
        assert sum(url.endswith("/maa.bin") for _, url in requests) == 1
        print(ascii(initial[:80]), flush=True)
        panel.get_by_role("status").scroll_into_view_if_needed()
        page.screenshot(path=OUT / "attribution.png")
        context.set_offline(True)
        page.reload()
        open_panel()
        panel.get_by_role("checkbox").check()
        btn("Compare families").click()
        assert comparison() == initial
        btn("Remove family model").click()
        expect(btn("Download & compare")).to_be_disabled()
        panel.get_by_role("checkbox").check()
        picker = panel.locator("input[type=file]")
        picker.set_input_files(
            dict(name="maa.bin", mimeType="application/octet-stream", buffer=b"bad file")
        )
        panel.get_by_role("alert").wait_for()
        picker.set_input_files(WEB.parent / "data/sg22/maa/maa.bin")
        assert comparison() == initial
        btn("Remove family model").click()
        expect(btn("Download & compare")).to_be_disabled()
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
