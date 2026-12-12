"""Record one uninterrupted desktop run and its fork with local Chrome and MLX."""

import json
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

dest = Path(sys.argv[1])
dest.mkdir(parents=True, exist_ok=True)
size = dict(width=1440, height=900)

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    errors = []
    page = browser.new_page(
        viewport=size, record_video_dir=dest, record_video_size=size
    )
    page.on("pageerror", lambda error: errors.append(str(error)))
    start = time.monotonic()
    get = page.locator
    wait = page.wait_for_timeout

    def marker(name):
        print(name, round(time.monotonic() - start, 2), flush=True)

    def capture(name):
        page.mouse.move(0, 0)
        wait(460)
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        page.screenshot(path=dest / (name + ".png"))

    try:
        page.goto(os.environ.get("PARALLEL_URL", "http://127.0.0.1:7385"))
        expect(get("#launch")).to_be_enabled(timeout=20000)
        capture("hero-setup")
        wait(900)
        for name in ("Tess", "Nina", "Maya"):
            get('#people button[data-name="' + name + '"]').click()
            capture(name.lower())
            wait(850)
        get("#edit").click()
        get("[name=turns]").select_option("4")
        get("#editor .primary").click()
        wait(600)
        marker("generate")
        get("#launch").click()
        expect(get("#b1m1")).to_be_attached(timeout=95000)
        marker("first reserved")
        expect(get("#b1m3")).to_be_attached(timeout=150000)
        capture("hero-live")
        marker("ready for review pass")
        expect(get("#launch")).to_have_text("Run again", timeout=200000)
        print(get("#status").inner_text(), flush=True)
        marker("review complete")
        expect(get("#fork-1")).to_be_enabled()
        capture("hero")
        wait(1000)
        get("#scrub").fill("3")
        wait(1200)
        get("#compare").click()
        capture("hero-notes")
        print("notes", get("#matrix button").count(), flush=True)
        wait(2300)
        get("#matrix button").nth(1).click()
        expect(get(".cited")).to_be_visible()
        wait(1200)
        get("#latest").click()
        marker("fork begins")
        wait(1200)
        get("#scrub").fill("2")
        wait(1150)
        get("#fork-1").click()
        wait(700)
        get("#next-style").fill(
            "Ask one warm question about what Maya would enjoy. Show interest without pressure."
        )
        capture("fork-desktop-edit")
        wait(1100)
        get("#fork-editor .primary").click()
        marker("fork submitted")
        expect(get("#fork-export")).to_be_visible(timeout=20000)
        expect(get("#fork-export")).to_be_enabled(timeout=190000)
        marker("fork completed")
        print(get("#fork-status").inner_text(), flush=True)
        capture("fork-desktop")
        wait(1500)
        get("#replay").fill("3")
        wait(1400)
        get("#end").click()
        wait(1750)
        with page.expect_download() as saved:
            get("#fork-export").click()
        pair = json.loads(saved.value.path().read_text())
        f = pair["fork"]
        original = pair["original"]["messages"]
        assert f["turn"] == 2 and f["messages"][:2] == original[:2]
        print("fork", f["finish"], flush=True)
        assert f["finish"]["state"] == "completed"
        assert f["finish"]["metrics"]["calls"] <= f["budget"]
        assert "receipt" not in saved.value.path().read_text()
        marker("phone switch")
        page.set_viewport_size({"width": 390, "height": 844})
        page.evaluate("document.getElementById('fork').scrollTop=0")
        capture("fork-mobile")
        get("#again").click()
        capture("fork-mobile-edit")
        get("#fork-close").click()
        get("#tabs button").nth(1).click()
        capture("mobile")
        get("#compare").click()
        capture("mobile-notes")
        assert not errors, errors
    finally:
        page.close()
        page.video.save_as(dest / "walkthrough.webm")
        page.video.delete()
        browser.close()
