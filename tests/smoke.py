# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["playwright==1.66.0"]
# ///
"""Exercise the shipped launchers and real web UI using only the built-in demo."""
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check_config(page):
    keyword = page.locator("#keyword")
    expect(keyword).to_be_enabled()
    expect(keyword).to_have_value("")
    for value, status in [("example", "匹配「example」"), ("*", "解密全部"), ("", "全部透传")]:
        keyword.fill(value)
        keyword.press("Enter")
        expect(page.locator("#status")).to_contain_text(status)
    page.get_by_role("link", name="iPhone 配对").click()
    expect(page.locator("#endpoint")).to_contain_text("127.0.0.1:51820")
    page.wait_for_function("document.getElementById('qr').naturalWidth > 0")
    expect(keyword).to_be_hidden()
    page.get_by_role("link", name="HTTPS Proxy").click()
    expect(page.locator("#desk")).to_be_visible()


def send_demo(demo):
    demo.evaluate("""() => {
        const form = document.querySelector('form');
        window.echo = null;
        fetch(form.action, {method: form.method, body: new URLSearchParams(new FormData(form))})
            .then(response => response.json()).then(data => { window.echo = data; });
    }""")


def check_breakpoints(browser, config):
    capture = browser.new_page()
    capture.goto(config.locator("#desk").get_attribute("href"))
    demo = browser.new_page()
    demo.goto("http://127.0.0.1:18766/")
    capture.locator("tr").filter(has_text="GET").first.wait_for()
    rows = capture.locator("tr").filter(has_text="POST")
    resume = capture.get_by_role("button", name="Resume", exact=True)

    for attempt in (1, 2):
        if attempt == 2:
            config.get_by_role("button", name="编辑", exact=True).click()
            config.get_by_role("checkbox", name="响应 Response").check()
            config.get_by_role("button", name="保存", exact=True).click()
            expect(config.get_by_role("dialog")).not_to_be_visible()
            expect(config.locator("#bp-list")).to_contain_text("请求＋响应")

        send_demo(demo)
        expect(rows).to_have_count(attempt)
        row = rows.last
        row.click()
        if not resume.is_visible():
            capture.get_by_text("Flow", exact=True).first.click()
        expect(resume).to_be_enabled()
        if attempt == 2:
            capture.get_by_role("button", name="Edit", exact=True).click()
            editor = capture.locator(".contentview [contenteditable=true]")
            expect(editor).to_contain_text("message=before")
            editor.fill("message=after")
            capture.get_by_role("button", name="Done", exact=True).click()
            expect(capture.get_by_role("button", name="Edit", exact=True)).to_be_visible()
        resume.click()
        if attempt == 2:
            expect(row).to_contain_text("200")
            expect(resume).to_be_enabled()
            assert demo.evaluate("window.echo") is None, "response passed its breakpoint"
            resume.click()
        demo.wait_for_function("window.echo !== null")
        expected = "message=before" if attempt == 1 else "message=after"
        assert demo.evaluate("window.echo.body") == expected
        expect(resume).to_be_disabled()


def run():
    with tempfile.TemporaryDirectory() as tmp:
        entry = Path(tmp) / "关键词配置.html"
        server = subprocess.Popen(
            [ROOT / "run1-启动关键词服务.command", "--no-browser", "--state-dir", tmp,
             "--endpoint", "127.0.0.1"], cwd=ROOT, start_new_session=True,
        )
        try:
            deadline = time.monotonic() + 180
            while not entry.exists():
                if server.poll() is not None:
                    raise RuntimeError(f"server exited during startup ({server.returncode})")
                if time.monotonic() >= deadline:
                    raise TimeoutError("server did not create its local entry page")
                time.sleep(0.1)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="chrome")
                config = browser.new_page()
                config.goto(entry.as_uri())
                check_config(config)
                check_breakpoints(browser, config)
                browser.close()
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(server.pid, signal.SIGKILL)
                    server.wait()
        assert server.returncode == 0 and not entry.exists(), "unclean server shutdown"
    print("PASS: keyword modes, pairing, unedited Resume, edited request, response breakpoint, shutdown")


if __name__ == "__main__":
    run()
