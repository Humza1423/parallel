"""Requires the Parallel loopback server with fictional examples available."""

from playwright.sync_api import sync_playwright
import os
from pathlib import Path

Path("screens").mkdir(exist_ok=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    try:
        p = browser.new_page(viewport={"width": 1400, "height": 876})
        failures = []
        p.on("pageerror", lambda err: failures.append(str(err)))
        p.on(
            "console",
            lambda msg: (
                print(msg.type, msg.text[:250]) if msg.type == "error" else None
            ),
        )
        p.goto(os.getenv("PARALLEL_URL", "http://127.0.0.1:5179"))

        def button(name):
            return p.get_by_role("button", name=name, exact=True)

        def shot(name):
            p.evaluate("document.fonts.ready")
            p.screenshot(path="screens/" + name + ".png", animations="disabled")
            assert not failures, failures

        p.locator(".contact").filter(has_text="Maya").first.click()
        p.locator(".anchored").wait_for()
        shot("desktop")
        button("Profiles").click()
        p.locator("dialog").wait_for()
        shot("profiles")
        p.keyboard.press("Escape")
        p.set_viewport_size({"width": 390, "height": 844})
        shot("mobile")
        button("New topic").click()
        p.get_by_label("New topic", exact=True).fill("an evening walk")
        p.get_by_label("Exact first reply").fill("what about tonight?")
        button("12 turns").click()
        p.locator("#turns").fill("4")
        p.locator(".voice > label textarea").nth(2).fill("Playful — Short, light and teasing.")
        shot("settings")
        button("Apply").click()
        shot("draft")
        if os.getenv("PARALLEL_RUN") == "1":
            p.set_viewport_size({"width": 1400, "height": 876})
            button("Run three ways").click()
            p.locator(".lane").first.wait_for()
            p.locator(".lane .turn").first.wait_for(timeout=120000)
            shot("lanes")
            button("Compare").wait_for(timeout=240000)
            shot("completed")
            button("Compare").click()
            shot("comparison")
            p.keyboard.press("Escape")
            p.set_viewport_size({"width": 390, "height": 844})
            p.locator(".tabs button").last.click()
            shot("phone-run")
            assert p.locator(".lane.selected h2").inner_text() == "Playful"
            button("Fork Playful").click()
            shot("fork")
            assert not failures, failures
    finally:
        print(failures)
        browser.close()
