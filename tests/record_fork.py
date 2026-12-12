"""Record a real four-turn original and follow one fork in Chrome."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

with TemporaryDirectory() as folder, sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    size = dict(width=1440, height=900)
    page = browser.new_page(
        viewport=size, record_video_dir=folder, record_video_size=size
    )
    page.goto(os.environ.get("PARALLEL_URL", "http://127.0.0.1:7385"))
    get = page.locator
    wait = page.wait_for_timeout
    get("#edit").click()
    get("[name=turns]").select_option("4")
    get("#editor .primary").click()
    wait(550)
    get("#launch").click()
    expect(get("#fork-1")).to_be_visible(timeout=180000)
    print("Original", get("#status").text_content(), flush=True)
    wait(1100)
    get("#scrub").fill("2")
    wait(800)
    get("#fork-1").click()
    wait(850)
    get("#next-style").fill(
        "Be open. Ask Maya what to bring and explain why you’re excited."
    )
    wait(1300)
    get("#fork-editor .primary").click()
    expect(get("#fork-export")).to_be_visible(timeout=20000)
    expect(get("#fork-export")).to_be_enabled(timeout=180000)
    print("Fork", get("#fork-status").text_content(), flush=True)
    assert "completed" in get("#fork-status").text_content()
    wait(1800)
    get("#replay").fill("3")
    wait(1200)
    get("#end").click()
    wait(2100)
    page.close()
    path = page.video.path()
    browser.close()
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(path),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "16",
            "-movflags",
            "+faststart",
            str(Path(sys.argv[1])),
        ],
        check=True,
    )
