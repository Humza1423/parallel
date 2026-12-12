"""Offline UI contract checks. Only fictional fixtures, no API or model calls.
Screenshots are layout checks with synthetic scores, never release evidence.
"""

from pathlib import Path
import runpy
from urllib.parse import urlparse
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "dist"
OUT = ROOT / "screens" / "fixture"
OUT.mkdir(parents=True, exist_ok=True)
chats = list(runpy.run_path(str(ROOT.parent / "examples.py"))["examples"]())
for c in chats:
    c.update(
        last=c["messages"][-1]["text"],
        count=len(c["messages"]),
        timestamp=c["messages"][-1]["timestamp"],
        jobs=[],
    )
chats[-1]["messages"] = chats[-1]["messages"][:2]
chats[-1]["count"] = 2
index = dict(
    conversations=chats,
    styles=[
        "Nonchalant — relaxed and understated. Give things room.",
        "Kind & Outgoing — express warmth, show curiosity and take initiative.",
        "Direct — say what you mean. Make a concrete suggestion.",
    ],
    model="Test fixture",
    memory="Test fixture",
    runs=[],
    persistent=False,
)
snapshot = dict(
    samples=2,
    situations=1,
    word_count=4,
    token_f1=0.3,
    question_match=0.5,
    length_error=1.3,
    copy_rate=0,
    repeated_trigrams=0,
    empty_rate=0,
    bits_per_token=4.2,
    scored_situations=1,
    better_than_base=0,
)
report = dict(
    modes=dict(
        base=snapshot,
        profile=snapshot,
        retrieval={
            **snapshot,
            "bits_per_token": 3.1,
            "better_than_base": 1,
            "token_f1": 0.44,
            "length_error": 1.6,
            "question_match": 1,
        },
    ),
    total=1,
    judged=0,
    ties=0,
    wins=None,
    repeats=2,
    experiment={},
)
job = dict(
    id="test-job",
    created=1700000000000,
    status="queued",
    kind="backtest",
    speaker="partner",
    conversationId="maya",
    active=False,
    progress={},
)
pair = dict(
    id="pair",
    context=[dict(speaker="self", text="worth getting soaked for then?")],
    a="it was worth it",
    b="ha yes definitely",
)
requests = []


def respond(route):
    req = route.request
    url = urlparse(req.url)
    assert url.netloc == "127.0.0.1:5179", url.netloc
    path = url.path
    if not path.startswith("/api/"):
        file = BUILD / ("index.html" if path == "/" else path.lstrip("/"))
        assert BUILD in file.resolve().parents
        route.fulfill(path=file)
        return
    requests.append((req.method, path))
    if path == "/api/state":
        response = index
    elif path.startswith("/api/conversations/"):
        response = next(c for c in chats if path.endswith(c["id"]))
    elif path == "/api/backtests":
        assert req.post_data_json == dict(
            conversationId="maya", speaker="partner", limit=8, repeats=2
        )
        job.update(status="running", progress=dict(stage="base", step=1, total=6))
        response = dict(id=job["id"])
    elif path.endswith("/review"):
        if req.method == "POST":
            assert req.post_data_json == dict(id="pair", choice="tie")
            report.update(wins=0, judged=1, ties=1)
            job.update(report=report)
        response = dict(pair=pair if report["judged"] == 0 else None, report=report)
    elif path.endswith("/cancel"):
        job.update(status="cancelled")
        response = dict(id=job["id"])
    elif path.endswith("/test-job"):
        response = job
    else:
        raise AssertionError(path)
    route.fulfill(json=response)


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    p = browser.new_page(viewport={"width": 1440, "height": 900})
    p.set_default_timeout(6000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.route("**/*", respond)

    def button(name):
        return p.get_by_role("button", name=name, exact=True)

    def shot(name):
        p.evaluate("document.fonts.ready")
        p.screenshot(path=OUT / (name + ".png"), animations="disabled")
        assert not errors, errors
        assert p.evaluate("document.documentElement.scrollWidth===innerWidth")

    try:
        p.goto("http://127.0.0.1:5179/")
        p.locator(".anchored").wait_for()
        shot("chat")
        p.get_by_label("Exact first reply").fill("let’s try saturday")
        button("Backtest").click()
        shot("setup")
        assert chats[0]["last"] not in p.locator("body").inner_text()
        button("Chat").click()
        expect(p.get_by_label("Exact first reply")).to_have_value("let’s try saturday")
        button("Backtest").click()
        p.locator(".contact").last.click()
        button("Backtest").click()
        expect(button("Start backtest")).to_be_disabled()
        shot("short")
        p.locator(".contact").first.click()
        button("Backtest").click()
        button("Start backtest").click()
        button("Cancel backtest").wait_for()
        shot("running")
        button("Cancel backtest").click()
        button("New backtest").click()
        button("Start backtest").click()
        button("Cancel backtest").wait_for()
        job.update(status="completed", report=report)
        button("Tie").wait_for()
        assert chats[0]["last"] not in p.locator("body").inner_text()
        assert not p.locator(".results").count()
        shot("blind")
        p.set_viewport_size(dict(width=390, height=844))
        shot("mobile-blind")
        button("Tie").click()
        p.locator(".results").wait_for()
        shot("mobile-results")
        button("Profile only").click()
        expect(p.locator(".loss-values strong").last).to_have_text("4.200")
        button("Parallel").click()
        p.set_viewport_size(dict(width=1440, height=900))
        shot("results")
        button("All tests").click()
        p.set_viewport_size(dict(width=390, height=844))
        shot("mobile-setup")
        button("Chat").click()
        shot("mobile-chat")
        expect(p.locator(".anchored")).to_be_in_viewport()
        button("Conversations").click()
        button("Dark mode").click()
        button("Close conversations").click()
        button("Backtest").click()
        p.locator(".test-list button").first.click()
        p.locator(".results").wait_for()
        shot("dark-results")
        p.set_viewport_size(dict(width=320, height=568))
        shot("small-results")
        print("Passed offline browser contract:", len(requests), "fixture requests")
    except Exception:
        print(errors, requests)
        p.screenshot(path=OUT / "issue.png")
        raise
    finally:
        browser.close()
