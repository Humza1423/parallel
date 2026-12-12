"""Run only on the disposable local Parallel server. Uses made-up chat data."""

import io
import zipfile
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

Path("screens").mkdir(exist_ok=True)
URL = "http://127.0.0.1:7391"


def archive(count):
    people = ["Remy", "Ari"]
    lines = [
        "walk this weekend?",
        "let's do it",
        "sat or sun?",
        "sunday!",
        "want me to bring coffee?",
        "yes please",
        "i can bring your book",
        "sounds good",
        "thank you",
        "see you sunday",
    ]
    buf = io.BytesIO()
    content = {
        "title": "Sunrise walkers",
        "participants": [{"name": name} for name in people],
        "messages": [
            dict(
                sender_name=people[i % 2],
                timestamp_ms=1700000000000 + i * 100000,
                content=m,
            )
            for i, m in enumerate(lines[:count])
        ],
    }
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("messages/inbox/walkers_12/message_1.json", json.dumps(content))
    return dict(name="synthetic.zip", mimeType="application/zip", buffer=buf.getvalue())


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    p = browser.new_page(viewport={"width": 1400, "height": 876})
    p.set_default_timeout(12000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))

    def button(name):
        return p.get_by_role("button", name=name, exact=True)

    def shot(name):
        p.screenshot(path="screens/" + name + ".png", animations="disabled")

    try:
        assert not p.request.get(URL + "/api/state").json()["persistent"]
        p.goto(URL)
        p.locator(".anchored").wait_for()
        p.locator(".source-message").nth(-3).click()
        expect(p.locator(".reply-at")).to_be_visible()
        button("Use latest").click()
        expect(p.locator(".reply-at")).to_have_count(0)
        if p.locator(".recent").count():
            p.locator(".recent").first.click()
            p.locator(".lane").first.wait_for()
            assert "#run/" in p.url
            p.reload()
            p.locator(".lane").first.wait_for()
            shot("reloaded")
            if (
                p.locator(".lane-state").first.inner_text().startswith("4 / 4")
                and button("Fork Playful").count()
            ):
                button("Fork Playful").click()
                expect(p.locator("dialog option")).to_have_count(5)
                p.locator("dialog select").select_option("4")
                shot("fork-fixed")
                p.keyboard.press("Escape")
                p.locator("#scrub").press("ArrowLeft")
                expect(p.locator(".lane-state").first).to_contain_text("3 / 4")
                button("Latest").click()
                button("Compare").click()
                p.locator(".quote").first.click()
                expect(p.locator(".cited")).to_have_count(1)
            button("New run").click()
        for count in [8, 10]:
            button("Import chat").click()
            p.locator("input[type=file]").set_input_files(archive(count))
            expect(button("Preview")).to_be_disabled()
            p.locator("dialog input[type=checkbox]").check()
            button("Preview").click()
            p.locator(".thread").first.click()
            p.locator("dialog select").select_option("Remy")
            p.locator(".preview-line").first.click()
            shot("review-import")
            button("Import " + str(count - 1)).click()
            expect(p.locator(".identity")).to_contain_text("Ari")
            expect(p.locator(".source-message")).to_have_count(count - 1)
            expect(p.locator(".source-message")).not_to_contain_text(
                ["walk this weekend?"]
            )
        button("Profiles").click()
        p.locator("dialog textarea").fill("Brief and casual")
        button("Save changes").click()
        expect(button("Save changes")).to_be_disabled()
        p.locator("summary").filter(has_text="Local training").click()
        expect(button("Train my voice")).to_be_disabled()
        shot("synthetic-profile")
        button("Delete").click()
        button("Delete conversation").click()
        expect(p.locator(".identity")).to_contain_text("Maya")
        assert not any(
            c["name"] == "Ari"
            for c in p.request.get(URL + "/api/state").json()["conversations"]
        )
        button("Dark mode").click()
        p.set_viewport_size({"width": 390, "height": 844})
        p.wait_for_function(
            "document.querySelector('.anchored').getBoundingClientRect().bottom < document.querySelector('.writing').getBoundingClientRect().top"
        )
        shot("dark-mobile")
        assert not errors, errors
        print(
            "Import, exclusion, re-import, correction, training gate, deletion and mobile UI passed."
        )
    except Exception:
        print(errors)
        shot("issue")
        raise
    finally:
        browser.close()
