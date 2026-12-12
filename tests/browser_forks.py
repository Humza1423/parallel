"""Exercise real original → fork → replay → cancel on both layouts."""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
url = os.environ.get("PARALLEL_URL", "http://127.0.0.1:7385")
dest = Path(os.environ.get("PARALLEL_SCREENS", root / "docs"))
dest.mkdir(exist_ok=True, parents=True)


def exercise(browser, mobile):
    page = browser.new_page(
        viewport={"width": 390, "height": 844}
        if mobile
        else {"width": 1440, "height": 900}
    )
    name = "mobile" if mobile else "desktop"
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "console", lambda msg: errors.append(msg.text) if msg.type == "error" else None
    )
    page.goto(url)
    get = page.locator

    def capture(stage):
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        page.screenshot(path=dest / ("fork-" + name + stage + ".png"))

    expect(get("#launch")).to_be_enabled(timeout=30000)
    page.wait_for_timeout(550)
    page.screenshot(path=dest / (name + "-setup.png"))
    get("#edit").click()
    get("[name=turns]").select_option("4")
    get("#editor .primary").click()
    get("#launch").click()
    if mobile:
        expect(get("#b1m1")).to_be_attached(timeout=95000)
        get("#tabs button").nth(1).click()
        page.wait_for_timeout(400)
        page.screenshot(path=dest / "mobile-live.png")
    expect(get("#fork-1")).to_be_attached(timeout=180000)
    if mobile:
        get("#tabs button").nth(1).click()
        page.wait_for_timeout(400)
        page.screenshot(path=dest / "mobile.png")
        get("#compare").click()
        page.wait_for_timeout(450)
        page.screenshot(path=dest / "mobile-notes.png")
        get("#review [data-close]").click()
    expect(get("#fork-1")).to_be_visible()
    print(name, get("#status").text_content(), flush=True)
    original = get("#body1 .msg div").all_text_contents()
    assert len(original) >= 2
    get("#scrub").fill("2")
    get("#fork-1").focus()
    page.keyboard.press("Enter")
    get("#cut").select_option("2" if len(original) > 2 else "1")
    get("#next-style").fill(
        "Ask one warm question about what Maya would enjoy. Show interest without pressure."
    )
    if mobile:
        assert get("#next-scenario").evaluate(
            "el => el.scrollHeight <= el.clientHeight"
        )
    capture("-edit")
    get("#fork-editor .primary").click()
    expect(get("#fork-export")).to_be_visible(timeout=15000)
    expect(get("#fork-export")).to_be_enabled(timeout=180000)
    print(name, get("#fork-status").text_content(), flush=True)
    page.wait_for_timeout(260)
    capture("")
    with page.expect_download() as file:
        get("#fork-export").click()
    pair = json.loads(file.value.path().read_text())
    f = pair["fork"]
    assert f["parent"] == pair["parent"] and f["run"] != pair["parent"]
    assert f["finish"]["state"] == "completed"
    assert f["finish"]["metrics"]["calls"] <= f["budget"]
    assert f["messages"][: f["turn"]] == pair["original"]["messages"][: f["turn"]]
    assert [m["text"] for m in pair["original"]["messages"]] == original
    assert "receipt" not in file.value.path().read_text()
    assert len(f["messages"]) > f["turn"]
    if get("#replay").is_visible():
        get("#replay").fill(str(f["turn"] + 1))
        expect(get(".paired")).to_have_count(1)
        get("#end").click()
    get("#fork-close").click()
    get("#fork-1").click()
    expect(get("#fork-title")).to_have_text("Two paths")
    get("#again").click()
    get("#cut").select_option("0")
    get("#next-scenario").fill("Jules and Maya are looking for a quiet beach.")
    get("#fork-editor .primary").click()
    expect(get("#fork-close")).to_have_text("Stop")
    expect(get("#fork-close")).to_be_enabled(timeout=15000)
    get("#fork-close").click()
    expect(get("#fork-status")).to_contain_text("cancelled", timeout=30000)
    get("#fork-close").click()
    get("#latest").click()
    assert get("#body1 .msg div").all_text_contents() == original
    assert not errors, errors
    print(name, "fork, export, replay, cancellation passed", flush=True)
    page.close()


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    for mobile in (True,) if "--mobile" in sys.argv else (False, True):
        exercise(browser, mobile)
    browser.close()
