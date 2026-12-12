"""Exercise all three profile presets against the local MLX server with no substitutes."""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("docs")
out.mkdir(exist_ok=True, parents=True)
with sync_playwright() as pw:
    b = pw.chromium.launch(channel="chrome")
    p = b.new_page(viewport={"width": 1440, "height": 900})
    p.set_default_timeout(20000)
    p.on("pageerror", lambda e: print(e, flush=True))
    p.goto(os.environ.get("PARALLEL_URL", "http://127.0.0.1:7385"))
    get = p.locator
    expect(get("#launch")).to_be_enabled(timeout=20000)
    get("#people button").first.focus()
    p.keyboard.press("ArrowLeft")
    expect(get("#name")).to_have_text("Nina")
    p.keyboard.press("ArrowRight")
    expect(get("#name")).to_have_text("Maya")
    failures = []
    for idx, name in enumerate(["Maya", "Tess", "Nina"]):
        get("#people button").nth(idx).click()
        expect(get("#name")).to_have_text(name)
        assert (
            get("#portrait").get_attribute("src")
            == "/portraits/" + name.lower() + ".jpg"
        )
        p.wait_for_timeout(650)
        p.screenshot(path=out / (name.lower() + ".png"))
        get("#edit").click()
        get("[name=turns]").select_option("4")
        get("#editor .primary").click()
        get("#launch").click()
        expect(get("#launch")).to_have_text("Run again", timeout=205000)
        if get("#compare").is_disabled():
            print(name, "no results", get("#status").inner_text(), flush=True)
            failures.append(name)
            get("#back").click()
            continue
        p.wait_for_timeout(300)
        p.screenshot(path=out / (name.lower() + "-run.png"))
        get("#compare").click()
        with p.expect_download() as downloaded:
            get("#download").click()
        run = json.loads(downloaded.value.path().read_text())
        assert run["config"]["name"] == name
        assert len(run["branches"]) == 3
        notes = 0
        for branch in run["branches"]:
            messages = branch["messages"]
            assert all(
                message["speaker"] == ("Jules" if i % 2 == 0 else name)
                for i, message in enumerate(messages)
            )
            for mid, note in branch.get("notes", {}).values():
                assert messages[mid - 1]["id"] == mid and note
                notes += 1
        print(
            name,
            run["finish"]["state"],
            run["finish"]["ms"],
            notes,
            "notes",
            run["finish"]["metrics"],
            flush=True,
        )
        if notes != 15 or run["finish"]["state"] != "completed":
            failures.append(name)
        get("#review [data-close]").click()
        get("#back").click()
    b.close()
    assert not failures, failures
