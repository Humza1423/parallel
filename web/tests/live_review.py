"""Capture the live browser workflow, using only the disposable fictional server."""

import re
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "screens" / "live"
OUT.mkdir(exist_ok=True, parents=True)
URL = "http://127.0.0.1:7391"
desktop = {"width": 1440, "height": 900}
mobile = {"width": 390, "height": 844}

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", timeout=90000)
    p = browser.new_page(
        viewport=desktop, record_video_dir=OUT, record_video_size=desktop
    )
    p.set_default_timeout(60000)
    errors = []
    p.on("pageerror", lambda err: errors.append(str(err)))
    start = time.monotonic()

    def button(name):
        return p.get_by_role("button", name=name, exact=True)

    def capture(name):
        p.mouse.move(1, 1)
        p.evaluate("document.fonts.ready")
        p.wait_for_timeout(450)
        assert not errors, errors
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
        p.screenshot(path=OUT / (name + ".png"), animations="disabled")
        print(name, round(time.monotonic() - start, 2), flush=True)

    try:
        state = p.request.get(URL + "/api/state").json()
        assert not state["persistent"] and all(
            c["fictional"] for c in state["conversations"]
        )
        p.goto(URL)
        p.locator(".contact").filter(has_text="Maya").first.click()
        p.locator(".anchored").wait_for()
        capture("workspace")
        p.wait_for_timeout(900)
        button("Backtest").click()
        button("Start backtest").wait_for()
        capture("setup")
        p.wait_for_timeout(1200)
        button("Start backtest").click()
        button("Cancel backtest").wait_for()
        capture("running")
        button("Tie").wait_for(timeout=600000)
        assert "#backtest/maya/" in p.url
        job_id = p.url.split("/")[-1]
        endpoint = URL + "/api/training/jobs/" + job_id
        job = p.request.get(endpoint).json()
        assert job["status"] == "completed" and not job["report"]["promote"]
        assert job["report"]["total"] == 1
        assert not p.locator(".results").count()
        capture("blind")
        p.wait_for_timeout(1600)
        # This is an automated tie to verify workflow, not a human vote.
        button("Tie").click()
        p.locator(".results").wait_for()
        real = job["report"]["modes"]["retrieval"]["bits_per_token"]
        expect(p.locator(".loss-values strong").last).to_have_text(
            f"{real:.3f}", timeout=60000
        )
        capture("backtest")
        p.wait_for_timeout(1400)
        p.reload()
        p.locator(".results").wait_for()
        button("Profile only").click()
        expect(p.locator(".loss-values strong").last).to_have_text(
            f"{job['report']['modes']['profile']['bits_per_token']:.3f}", timeout=60000
        )
        button("Chat").click()
        button("12 turns").click()
        p.locator("#turns").fill("4")
        button("Apply").click()
        p.get_by_label("Exact first reply").fill(
            "Saturday at golden hour? I'll bring the camera"
        )
        capture("draft")
        button("Run three ways").click()
        button("Compare").wait_for(timeout=600000)
        run = p.request.get(URL + "/api/runs/" + p.url.split("/")[-1]).json()
        assert all(
            b["status"] == "completed" and len(b["messages"]) >= 2
            for b in run["branches"]
        ), [(b["status"], len(b["messages"])) for b in run["branches"]]
        assert run["branches"][0]["messages"][0]["text"].startswith(
            "Saturday at golden hour?"
        )
        source = p.request.get(URL + "/api/conversations/maya").json()["messages"]

        def words(msg):
            return tuple(re.findall(r"\w+", msg["text"].casefold()))

        past = {words(msg) for msg in source if len(words(msg)) >= 4}
        assert all(
            words(msg) not in past for b in run["branches"] for msg in b["messages"]
        )
        print("MLX counters", run["metrics"], flush=True)
        capture("conversation")
        p.wait_for_timeout(2000)
        button("Compare").click()
        p.locator("dialog").wait_for()
        capture("compare")
        p.keyboard.press("Escape")
        p.set_viewport_size(mobile)
        p.locator(".tabs button").nth(1).click()
        capture("mobile-run")
        button("Backtest").click()
        p.goto(URL + "/#backtest/maya/" + job_id)
        p.reload()
        p.locator(".results").wait_for()
        capture("mobile-result")
        button("Chat").click()
        p.locator(".anchored").wait_for()
        capture("mobile")
        print(
            "Verified live job, score, saved ballot, three lanes and phone.", flush=True
        )
    except Exception:
        print("Browser errors", errors, flush=True)
        p.screenshot(path=OUT / "failure.png")
        raise
    finally:
        video = p.video
        p.close()
        video.save_as(OUT / "session.webm")
        browser.close()
