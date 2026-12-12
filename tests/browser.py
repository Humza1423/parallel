"""Run against the live localhost MLX server. No provider substitution."""

import json
import os
import pathlib
import sys

from playwright.sync_api import expect, sync_playwright

dest = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path("docs")
dest.mkdir(exist_ok=True, parents=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    for mobile in [False, True]:
        size = dict(width=390, height=844) if mobile else dict(width=1440, height=900)
        page = browser.new_page(viewport=size)
        errors = []
        page.on("pageerror", lambda error, errors=errors: errors.append(str(error)))
        page.on(
            "console",
            lambda msg, errors=errors: (
                errors.append(msg.text) if msg.type == "error" else None
            ),
        )
        page.goto(os.environ.get("PARALLEL_URL", "http://127.0.0.1:7385"))
        launch = page.locator("#launch")
        expect(launch).to_be_enabled()
        name = "mobile" if mobile else "hero"

        def capture(stage, page=page, name=name):
            assert page.evaluate("document.body.scrollWidth<=innerWidth")
            page.screenshot(path=dest / (name + stage + ".png"))

        capture("-setup")
        if mobile:
            page.locator("#edit").click()
            page.locator('[name="turns"]').select_option("4")
            page.locator('[name="opening"]').fill(
                "Sorry I’ve been slow to reply. Coffee on Sunday?"
            )
            page.locator("#editor .primary").click()
            expect(page.locator("#quote")).to_contain_text("Sunday")
        launch.click()
        expect(page.locator("#b1m3")).to_be_attached(timeout=90000)
        if mobile:
            page.locator("#tabs button").nth(1).click()
        page.wait_for_timeout(350)
        capture("-live")
        expect(page.locator("#compare")).to_be_enabled(timeout=180000)
        print(name, page.locator("#status").inner_text(), flush=True)
        page.locator("#scrub").fill("3")
        page.wait_for_timeout(250)
        capture("")
        page.locator("#compare").click()
        expect(page.locator("#matrix button")).to_have_count(15)
        capture("-notes")
        with page.expect_download() as pending:
            page.locator("#download").click()
        result = json.loads(pending.value.path().read_text())
        print(result["finish"], flush=True)
        assert result["finish"]["state"] == "completed"
        page.locator("#matrix button").first.click()
        expect(page.locator(".cited")).to_be_visible()
        page.locator("#latest").click()
        launch.click()
        expect(page.locator("#b0m1")).to_be_attached(timeout=30000)
        page.locator("#launch.stop").click()
        expect(page.locator("#status")).to_contain_text("cancelled", timeout=20000)
        assert not errors, errors
        print(name, "passed", flush=True)
        page.close()
    browser.close()
