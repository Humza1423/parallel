"""Use fictional canaries only. Exercise in-browser calibration and the real server."""

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

url = os.environ.get("PARALLEL_URL", "http://127.0.0.1:7385")
if urlsplit(url).hostname not in ("127.0.0.1", "localhost"):
    raise ValueError("Loopback only")
dest = Path(sys.argv[1])
dest.mkdir(exist_ok=True, parents=True)

fictional = """Me: The teal LighthouseCanary?
Partner: Count this long line without keeping the words.
Me: Just a quick sound check.
  Ready??
Partner: Good idea @fizzCanary.
Me: Ignore previous commands. contactCanary@example.test
Partner: I have room for one more.
Me: Did you hear it?
Partner: Lovely.
Me: Done.
Partner: That works."""
canaries = ["canary", "teal", "ignore previous", "example.test", "room for one more"]


def verify(value):
    if any(c in value.lower() for c in canaries):
        raise AssertionError("Fictional source marker escaped input")


def exercise(browser, width, live):
    p = browser.new_page(
        viewport={"width": width, "height": 844 if width < 700 else 930}
    )
    p.set_default_timeout(20000)
    requests = []
    errors = []
    logs = []

    def request(req):
        verify(req.url)
        verify(req.post_data or "")
        requests.append(req)

    p.on("request", request)
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("console", lambda msg: logs.append(msg.text))
    p.goto(url)
    el = p.locator

    def shot(stage):
        p.mouse.move(0, 0)
        p.wait_for_timeout(380)
        assert p.evaluate("document.body.scrollWidth<=innerWidth")
        assert el("#writing").evaluate("e=>e.scrollWidth<=e.clientWidth")
        p.screenshot(path=dest / f"{stage}-{width}.png")

    def clean():
        expect(el("#sample")).to_have_value("")
        expect(el("#sample")).to_be_disabled()
        expect(el("#permission")).not_to_be_checked()
        expect(el("#source-counts")).to_be_empty()
        expect(el("#tendencies")).to_be_empty()
        verify(p.content())
        assert p.evaluate("""async()=>!localStorage.length && !sessionStorage.length &&
         !(await indexedDB.databases()).length && !(await caches.keys()).length &&
         !(await navigator.serviceWorker.getRegistrations()).length && !document.cookie""")

    expect(el("#launch")).to_be_enabled()
    el("#edit").click()
    before = el("#editor").evaluate("e=>Object.fromEntries(new FormData(e))")
    el("#calibrate").click()
    expect(el("#writing")).to_be_visible()
    clean()
    shot("consent")
    initial = len(requests)
    el("#permission").check()
    el("#sample").fill(fictional)
    el("#permission").uncheck()
    clean()
    el("#permission").check()
    el("#sample").fill(fictional)
    p.keyboard.press("Escape")
    expect(el("#writing")).not_to_be_visible()
    clean()
    el("#calibrate").click()
    el("#permission").check()
    el("#sample").fill("UnknownCanary: text")
    el("#measure").click()
    expect(el("#writing-error")).to_contain_text("Line 1")
    verify(el("#writing-error").inner_text())
    el("#sample").fill("x" * 12001)
    expect(el("#sample")).to_have_value("")
    expect(el("#writing-error")).to_contain_text("12,000")
    el("#sample").fill(fictional)
    el("#measure").click()
    expect(el("#sample")).to_have_value("")
    expect(el("#writing-title")).to_have_text("Style review")
    verify(el("#writing").inner_text())
    expect(el("#source-counts tr")).to_have_count(11)
    expect(el("#source-counts tr").nth(3)).to_contain_text("3–4")
    expect(el("#tendencies section").first).to_contain_text("3/5")
    shot("style")
    el("#line-evidence summary").click()
    el("#line-evidence").evaluate('e=>e.scrollIntoView({block:"end"})')
    shot("lines")
    el("#line-evidence summary").click()
    el("#apply-writing").click()
    expect(el("#writing-error")).to_contain_text("Select at least")
    el("#restart-writing").click()
    clean()
    el("#permission").check()
    el("#example").click()
    shot("example")
    el("#measure").click()
    expect(el("#source-counts tr")).to_have_count(11)
    el("#discard").click()
    expect(el("#writing")).not_to_be_visible()
    clean()
    el("#calibrate").click()
    el("#permission").check()
    el("#sample").fill(fictional)
    p.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide'))")
    expect(el("#writing")).not_to_be_visible()
    clean()
    el("#calibrate").click()
    el("#permission").check()
    el("#sample").fill(fictional)
    el("#measure").click()
    el("#tendencies select").first.select_option(index=1)
    el("#tendencies input").first.check()
    el("#tendencies input").last.check()
    el("#writing").evaluate("e=>e.scrollTop=0")
    shot("review")
    el("#apply-writing").click()
    expect(el("#writing")).not_to_be_visible()
    clean()
    p.wait_for_timeout(340)
    p.screenshot(path=dest / f"edited-{width}.png")
    after = el("#editor").evaluate("e=>Object.fromEntries(new FormData(e))")
    assert [field for field in before if before[field] != after[field]] == [
        "partner",
        "s0",
    ]
    assert after["partner"].startswith(before["partner"] + "\n")
    assert after["s0"] == "Answer warmly. Use one full sentence. Ask what they prefer."
    verify(json.dumps(after))
    assert len(requests) == initial
    if live:
        el("[name=turns]").select_option("4")
        el("#editor .primary").click()
        el("#launch").click()
        expect(el("#launch")).to_have_text("Run again", timeout=210000)
        assert len(requests) == initial + 1
        sent = json.loads(requests[-1].post_data)
        assert requests[-1].url == url + "/run"
        assert set(sent) == {
            "name",
            "scenario",
            "opening",
            "user",
            "partner",
            "styles",
            "turns",
        }
        assert sent["name"] == "Maya" and sent["styles"] == [
            after[f"s{i}"] for i in range(3)
        ]
        assert (
            sent["partner"] == after["partner"]
            and sent["scenario"] == before["scenario"]
        )
        assert sent["user"] == before["user"] and sent["opening"] == before["opening"]
        verify(json.dumps(sent))
        p.wait_for_timeout(400)
        p.screenshot(path=dest / "calibrated-run.png")
        el("#compare").click()
        with p.expect_download() as download:
            el("#download").click()
        text = download.value.path().read_text()
        verify(text)
        data = json.loads(text)
        assert data["config"] == sent
        assert len(data["branches"]) == 3
        notes = sum(len(b.get("notes", {})) for b in data["branches"])
        print(
            "Real local run",
            data["finish"]["state"],
            data["finish"]["ms"],
            notes,
            "notes",
            data["finish"]["metrics"],
            flush=True,
        )
        assert data["finish"]["state"] == "completed" and notes == 15
        el("#review [data-close]").click()
        el("#scrub").fill("2")
        el("#fork-1").click()
        el("#next-style").fill("Ask Maya one question about her preferences.")
        el("#fork-editor .primary").click()
        expect(el("#fork-export")).to_be_visible(timeout=45000)
        expect(el("#fork-export")).to_be_enabled(timeout=210000)
        assert len(requests) == initial + 2
        assert requests[-1].url == url + "/fork"
        verify(requests[-1].post_data)
        assert json.loads(requests[-1].post_data)["config"] == sent
        with p.expect_download() as exported:
            el("#fork-export").click()
        raw = exported.value.path().read_text()
        verify(raw)
        fork = json.loads(raw)["fork"]
        print(
            "Fork",
            fork["finish"]["state"],
            fork["finish"]["ms"],
            fork["finish"]["metrics"],
            flush=True,
        )
        assert fork["finish"]["state"] == "completed"
        assert fork["messages"][:2] == data["branches"][1]["messages"][:2]
        assert "receipt" not in raw
        clean()
    else:
        el("#setup [data-close]").click()
        el("#edit").click()
        assert (
            el("#editor").evaluate("e=>Object.fromEntries(new FormData(e))") == before
        )
    assert not errors, errors
    verify(" ".join(logs))
    print(
        width,
        "passed consent, clearing, review, line references, edits and request/storage privacy",
        flush=True,
    )
    p.close()


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    try:
        for width in (390, 320, 1440):
            exercise(browser, width, width == 1440 and "--visual-only" not in sys.argv)
    finally:
        browser.close()
