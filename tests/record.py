"""Record a real demo against localhost. Requires Playwright, Chrome and FFmpeg."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("demo.mp4")
with TemporaryDirectory() as tmp, sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    size = {"width": 1440, "height": 900}
    page = browser.new_page(viewport=size, record_video_dir=tmp, record_video_size=size)
    page.goto(os.environ.get("PARALLEL_URL", "http://127.0.0.1:7385"))
    expect(page.locator("#launch")).to_be_enabled()
    page.wait_for_timeout(920)
    page.locator("#launch").click()
    expect(page.locator("#compare")).to_be_enabled(timeout=180000)
    print(page.locator("#status").inner_text(), flush=True)
    assert "completed" in page.locator("#status").text_content()
    page.wait_for_timeout(1400)
    page.locator("#scrub").fill("3")
    page.wait_for_timeout(2200)
    page.locator("#compare").click()
    page.wait_for_timeout(2900)
    page.locator("#matrix button").nth(1).click()
    page.wait_for_timeout(2200)
    page.close()
    raw = page.video.path()
    browser.close()
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(raw),
            "-an",
            "-c:v",
            "libx264",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(output),
        ],
        check=True,
    )
