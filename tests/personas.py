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
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(os.environ.get("PARALLEL_URL", "http://127.0.0.1:7385"))
    get = p.locator

    def shot(name):
        p.wait_for_timeout(440)
        assert p.evaluate("document.body.scrollWidth<=innerWidth")
        p.screenshot(path=out / (name + ".png"))

    def mobile(enabled):
        p.set_viewport_size(
            {"width": 390, "height": 844} if enabled else {"width": 1440, "height": 900}
        )
        p.evaluate("scrollTo(0,0)")

    expect(get("#launch")).to_be_enabled(timeout=20000)
    get("#people button").first.focus()
    p.keyboard.press("ArrowLeft")
    expect(get("#name")).to_have_text("Nina")
    p.keyboard.press("ArrowRight")
    expect(get("#name")).to_have_text("Maya")
    get("#edit").click()
    marker = "Fictional Maya draft. This stays with Maya."
    get("[name=partner]").fill(marker)
    get("#editor .primary").click()
    get("#people button").nth(1).click()
    get("#edit").click()
    expect(get("[name=partner]")).not_to_have_value(marker)
    get("#setup [data-close]").click()
    get("#people button").first.click()
    get("#edit").click()
    expect(get("[name=partner]")).to_have_value(marker)
    get("#reset").click()
    expect(get("[name=partner]")).not_to_have_value(marker)
    get("#editor .primary").click()
    print("Profile drafts and reset passed.", flush=True)
    failures = []
    for idx, name in enumerate(["Maya", "Tess", "Nina"]):
        get("#people button").nth(idx).click()
        expect(get("#name")).to_have_text(name)
        assert (
            get("#portrait").get_attribute("src")
            == "/portraits/" + name.lower() + ".jpg"
        )
        shot(name.lower())
        mobile(True)
        shot(name.lower() + "-mobile")
        mobile(False)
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
        shot(name.lower() + "-run")
        mobile(True)
        get("#tabs button").nth(1).click()
        shot(name.lower() + "-run-mobile")
        get("#tabs button").first.click()
        mobile(False)
        get("#compare").click()
        shot(name.lower() + "-notes")
        mobile(True)
        shot(name.lower() + "-notes-mobile")
        mobile(False)
        with p.expect_download() as downloaded:
            get("#download").click()
        run = json.loads(downloaded.value.path().read_text())
        assert run["config"]["name"] == name
        assert len(run["branches"]) == 3
        notes = 0
        for branch in run["branches"]:
            messages = branch["messages"]
            replies = [m["text"] for m in messages if m["speaker"] == "Jules"]
            if replies:
                counts = branch["observed"]
                assert counts["replies"] == len(replies)
                assert counts["questions"] <= sum(
                    t.count("?") + t.count("？") for t in replies
                )
                if branch["title"] == "Reserved":
                    assert counts["questions"] == 0 and all(
                        len(t.split()) <= 8 for t in replies
                    )
                print(branch["title"], counts, replies, flush=True)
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
        if notes:
            get("#matrix button").first.click()
            expect(get(".cited")).to_be_visible()
            get("#latest").click()
        else:
            get("#review [data-close]").click()
        if (
            name == "Maya"
            and get("#fork-1").count()
            and len(run["branches"][1]["messages"]) >= 3
        ):
            mobile(True)
            get("#tabs button").nth(1).click()
            get("#scrub").fill("2")
            get("#fork-1").click()
            get("#next-style").fill(
                "Ask one warm question about what Maya would enjoy. Show interest without pressure."
            )
            shot("fork-mobile-edit")
            get("#fork-editor .primary").click()
            expect(get("#fork-export")).to_be_visible(timeout=30000)
            expect(get("#fork-export")).to_be_enabled(timeout=200000)
            shot("fork-mobile")
            print("Phone fork", get("#fork-status").text_content(), flush=True)
            with p.expect_download() as saved:
                get("#fork-export").click()
            pair = json.loads(saved.value.path().read_text())
            f = pair["fork"]
            assert f["messages"][:2] == run["branches"][1]["messages"][:2]
            assert f["finish"]["metrics"]["calls"] <= 6
            if f["finish"]["state"] != "completed":
                failures.append("Phone fork")
            get("#fork-close").click()
            mobile(False)
        get("#back").click()
    b.close()
    assert not errors, errors
    assert not failures, failures
