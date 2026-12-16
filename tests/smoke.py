# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["playwright==1.66.0"]
# ///
"""Exercise the shipped launchers and real web UI using only the built-in demo."""
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check_config(page):
    expect(page.get_by_role("heading", name="iPhone 配对")).to_be_visible()
    expect(page.locator("#keyword, #bp-list, nav")).to_have_count(0)
    expect(page.locator("#endpoint")).to_contain_text("127.0.0.1:51820")
    page.wait_for_function("document.getElementById('qr').naturalWidth > 0")
    expect(page.locator("#desk")).to_be_visible()


def send_demo(demo):
    demo.evaluate("""() => {
        const form = document.querySelector('form');
        window.echo = null;
        fetch(form.action, {method: form.method, body: new URLSearchParams(new FormData(form))})
            .then(response => response.json()).then(data => { window.echo = data; });
    }""")


def check_json_preview(capture, demo):
    cases = [
        ("text/plain; charset=utf-8", '{"name":"测试","items":[1,2]}'),
        ("application/x-www-form-urlencoded", '[{"value":42}]'),
        ("application/json", '{"ok":true}'),
        (None, '  {"nested":{"value":1}}'),
        ("text/plain", "{invalid}"),
    ]
    for index, (media_type, payload) in enumerate(cases):
        result = demo.evaluate("""async ([index, mediaType, payload]) => {
            const response = await fetch('/echo?preview=' + index, {
                method: 'PUT', body: new TextEncoder().encode(payload),
                headers: mediaType ? {'Content-Type': mediaType} : {},
            });
            return response.json();
        }""", [index, media_type, payload])
        assert result["body"] == payload
        assert {key.lower(): value for key, value in result["headers"].items()}.get("content-type") == media_type
        capture.locator(".flow-table tr").filter(has_text=f"preview={index}").click()
        capture.locator(".flow-detail nav").get_by_text("Request", exact=True).click()
        body = capture.locator(".request .contentview")
        if payload == "{invalid}":
            expect(body.locator("pre")).to_have_text(payload)
            continue
        expect(body.locator("h5")).to_contain_text("JSON")
        expect(body.locator("pre > div")).to_have_count(len(json.dumps(json.loads(payload), indent=4).splitlines()))
        flow_id = capture.url.split("/flows/")[1].split("/")[0]
        raw = capture.request.get(f"http://127.0.0.1:18765/flows/{flow_id}/request/content/Raw.json")
        assert raw.json()["text"] == payload


def check_sessions(capture, demo):
    toggle = capture.locator("#desk-record")
    expect(toggle).to_contain_text("暂停抓取")
    before = capture.evaluate("async () => (await (await fetch('/flows')).json()).length")
    toggle.click()
    expect(toggle).to_contain_text("开始抓取")
    send_demo(demo)
    demo.wait_for_function("window.echo !== null", timeout=5000)
    assert demo.evaluate("window.echo.body") == "message=before"
    assert capture.evaluate("async () => (await (await fetch('/flows')).json()).length") == before
    toggle.click()
    expect(toggle).to_contain_text("暂停抓取")
    demo.reload()
    capture.wait_for_function("async count => (await (await fetch('/flows')).json()).length > count", arg=before)
    capture.get_by_text("Flow List", exact=True).click()
    file_menu = capture.get_by_text("File", exact=True)

    def save(label):
        file_menu.click()
        with capture.expect_download() as pending:
            capture.get_by_text(label, exact=True).click()
        download = pending.value
        assert re.fullmatch(r"\d{8}_\d{6}\.mitm", download.suggested_filename)
        return download.path()

    def open_file(path):
        file_menu.click()
        with capture.expect_file_chooser() as chooser:
            capture.get_by_text("Open...", exact=True).click()
        with capture.context.expect_page() as opened:
            chooser.value.set_files(path)
        return opened.value

    saved = save("Save")
    search = capture.get_by_placeholder("Search", exact=True)
    search.fill("echo")
    expect(capture.locator("tr").filter(has_text="GET")).to_have_count(0)
    filtered = save("Save filtered")
    all_flows = open_file(saved)
    expect(all_flows.locator("tbody tr").filter(has_text="GET").first).to_be_visible()
    subset = open_file(filtered)
    expect(subset.locator("tbody tr")).to_have_count(2)
    subset.locator("tbody tr").last.click()
    expect(subset.locator("article")).to_contain_text("message=after")
    expect(subset.locator("article")).to_contain_text("Response")
    all_flows.get_by_role("searchbox").fill("no-matching-host")
    expect(all_flows.locator("tbody tr")).to_have_count(0)
    expect(subset.locator("tbody tr")).to_have_count(2)
    invalid = open_file({"name": "invalid.mitm", "mimeType": "application/octet-stream", "buffer": b"invalid"})
    expect(invalid.locator("body")).to_contain_text("无法读取")
    expect(search).to_have_value("echo")
    expect(capture.locator("tr").filter(has_text="POST")).to_have_count(2)
    search.fill("")
    expect(capture.locator("tr").filter(has_text="GET").first).to_be_visible()
    search.press("Escape")
    posts = capture.locator(".flow-table tbody tr").filter(has_text="POST")
    posts.first.click()
    capture.get_by_text("Flow", exact=True).first.click()
    original = capture.evaluate("async () => (await (await fetch('/flows')).json()).find(item => item.request?.method === 'POST')")
    for expected in (3, 4):
        capture.get_by_role("button", name="Replay", exact=True).click()
        expect(posts).to_have_count(expected)
        expect(posts.last).to_contain_text("200")
        flows = capture.evaluate("async () => (await (await fetch('/flows')).json()).filter(item => item.request?.method === 'POST')")
        assert flows[0] == original
        assert len({item["id"] for item in flows}) == expected
        assert flows[-1]["is_replay"] == "request"
        assert flows[-1]["request"]["timestamp_start"] > flows[-2]["request"]["timestamp_start"]
        assert flows[-1]["request"]["contentHash"] == original["request"]["contentHash"]
    capture.get_by_text("Flow List", exact=True).click()
    search.fill("echo")
    search.press("Escape")
    capture.get_by_text("Flow", exact=True).first.click()
    clear = capture.get_by_role("button", name="Delete All", exact=True)
    expect(clear).to_have_count(1)
    assert clear.evaluate("button => button.previousElementSibling.textContent.trim()") == "Delete"
    expect(posts).to_have_count(4)
    with capture.expect_response("**/clear") as cleared:
        clear.click()
    assert cleared.value.ok
    expect(posts).to_have_count(0)
    assert capture.evaluate("async () => (await fetch('/flows')).json()") == []
    demo.reload()
    capture.wait_for_function("async () => (await (await fetch('/flows')).json()).some(item => item.request?.method === 'GET')")
    expect(capture.locator(".flow-table tr").filter(has_text="GET")).to_have_count(0)
    check_json_preview(capture, demo)
    quick_clear = capture.get_by_role("button", name="Clear", exact=True)
    assert quick_clear.evaluate("button => button.previousElementSibling.textContent.trim()") == "Capture"
    with capture.expect_response("**/clear") as cleared:
        quick_clear.click()
    assert cleared.value.ok
    assert capture.evaluate("async () => (await fetch('/flows')).json()") == []
    expect(subset.locator("tbody tr")).to_have_count(2)


def check_breakpoints(browser, config):
    capture = browser.new_page()
    capture.goto(config.locator("#desk").get_attribute("href"))
    demo = browser.new_page()
    demo.goto("http://127.0.0.1:18766/")
    first_get = capture.locator("tr").filter(has_text="GET").first
    first_get.wait_for()
    search = capture.get_by_placeholder("Search", exact=True)
    search.fill("example")
    expect(first_get).not_to_be_visible()
    capture.get_by_role("link", name="SSL", exact=True).click()
    panel = capture.locator("#ssl-panel")
    status = panel.get_by_role("status")
    ssl_rules = capture.locator("#ssl-list .rule-row")
    dialog = capture.locator("#ssl-dialog")
    keyword = dialog.locator("#ssl-keyword")

    def add_domain(value):
        capture.locator("#ssl-add").click()
        expect(keyword).to_have_value("")
        keyword.fill(value)
        keyword.press("Enter")
        expect(dialog).to_be_hidden()

    expect(status).to_have_text("全部透传")
    expect(ssl_rules).to_have_count(0)
    add_domain("Example")
    add_domain("api.test")
    expect(status).to_have_text("已启用 2 条")
    expect(ssl_rules).to_have_count(2)
    expect(ssl_rules.first).to_contain_text("example")
    assert panel.evaluate("element => element.matches(':modal')")
    ssl_rules.last.get_by_role("checkbox").uncheck()
    expect(status).to_have_text("已启用 1 条")
    ssl_rules.last.get_by_text("编辑").click()
    expect(keyword).to_have_value("api.test")
    for value, message in [("bad/path", "请输入域名"), ("EXAMPLE", "已存在")]:
        keyword.fill(value)
        keyword.press("Enter")
        expect(dialog.get_by_role("alert")).to_contain_text(message)
    keyword.fill("Other.test")
    dialog.get_by_text("保存").click()
    expect(ssl_rules.last).to_contain_text("other.test")
    expect(ssl_rules.last.get_by_role("checkbox")).not_to_be_checked()
    ssl_rules.last.get_by_role("checkbox").check()
    expect(status).to_have_text("已启用 2 条")
    add_domain("*")
    expect(status).to_have_text("全部解密")
    for count in (2, 1, 0):
        ssl_rules.last.get_by_text("删除").click()
        expect(ssl_rules).to_have_count(count)
    expect(status).to_have_text("全部透传")
    add_domain("TeSt")
    add_domain("disabled.test")
    ssl_rules.last.get_by_role("checkbox").uncheck()
    expect(status).to_have_text("已启用 1 条")
    panel.get_by_role("button", name="关闭").click()
    expect(panel).to_be_hidden()
    expect(search).to_have_value("example")
    search.fill("")
    expect(first_get).to_be_visible()
    first_get.click()
    selected = capture.url
    capture.get_by_role("link", name="SSL", exact=True).click()
    expect(ssl_rules.first).to_contain_text("test")
    expect(first_get).to_be_visible()
    capture.keyboard.press("Escape")
    capture.get_by_role("link", name="Cert", exact=True).click()
    guide = capture.locator("#cert-panel")
    expect(panel).to_be_hidden()
    expect(guide).to_be_visible()
    qr = guide.get_by_role("img", name="扫码下载抓包证书")
    expect(qr).to_be_in_viewport(ratio=1)
    capture.wait_for_function("document.querySelector('#cert-panel img').naturalWidth > 0")
    certificate = capture.request.get("http://127.0.0.1:18766/ca.cer")
    assert certificate.ok and certificate.headers["content-type"] == "application/x-x509-ca-cert"
    for text in ("WireGuard", "http://192.0.2.1/ca.cer", "已下载描述文件", "证书信任设置",
                 "mitmproxy", "https://192.0.2.1/"):
        expect(guide).to_contain_text(text)
    assert guide.evaluate("element => element.matches(':modal')")
    guide.get_by_role("button", name="关闭").click()
    expect(capture).to_have_url(selected)
    expect(first_get).to_be_visible()
    breakpoints = capture.get_by_role("link", name="Breakpoints", exact=True)
    breakpoints.click()
    expect(guide).to_be_hidden()
    expect(panel).to_be_hidden()
    expect(first_get).to_be_visible()
    rules = capture.locator("#bp-list .rule-row")
    expect(rules).to_have_count(1)
    capture.locator("#bp-add").click()
    capture.locator("#bp-host").fill("api.example.test")
    capture.locator("#bp-path").fill("/demo")
    capture.get_by_role("button", name="保存", exact=True).click()
    expect(rules).to_have_count(2)
    expect(rules.last).to_contain_text("api.example.test/demo")
    with capture.expect_response("**/breakpoints") as saved:
        rules.last.get_by_role("checkbox").uncheck()
    assert not saved.value.json()["rules"][-1]["enabled"]
    rules.last.get_by_role("button", name="删除").click()
    expect(rules).to_have_count(1)
    capture.get_by_role("link", name="Flow List", exact=True).click()
    expect(capture).to_have_url(selected)
    rows = capture.locator("tr").filter(has_text="POST")
    resume = capture.get_by_role("button", name="Resume", exact=True)

    edited_body = "message=after" + "aB09" * 1500
    for attempt in (1, 2):
        if attempt == 2:
            breakpoints.click()
            capture.get_by_role("button", name="编辑", exact=True).click()
            capture.get_by_role("checkbox", name="响应 Response").check()
            capture.get_by_role("button", name="保存", exact=True).click()
            expect(capture.locator("#bp-dialog")).not_to_be_visible()
            expect(capture.locator("#bp-list")).to_contain_text("请求＋响应")

        send_demo(demo)
        expect(rows).to_have_count(attempt)
        row = rows.last
        row.click()
        if not resume.is_visible():
            capture.get_by_text("Flow", exact=True).first.click()
        expect(resume).to_be_enabled()
        if attempt == 2:
            request = capture.locator(".flow-detail section.request")
            headers = request.locator(".headers")
            body = request.locator(".contentview")
            handle = request.locator(".headers + hr")
            expect(handle).to_be_visible()
            before = headers.bounding_box()["height"]
            body_height = body.bounding_box()["height"]
            box = handle.bounding_box()
            center = box["x"] + box["width"] / 2
            capture.mouse.move(center, box["y"] + 6)
            capture.mouse.down()
            capture.mouse.move(center, box["y"] - 64, steps=5)
            capture.mouse.up()
            assert headers.bounding_box()["height"] < before - 60
            assert body.bounding_box()["height"] > body_height + 60
            handle.dblclick()
            assert abs(headers.bounding_box()["height"] - before) < 2
            capture.get_by_role("button", name="Edit", exact=True).click()
            editor = capture.locator(".contentview [contenteditable=true]")
            expect(editor).to_contain_text("message=before")
            editor.fill(edited_body)
            expect(editor).to_have_text(edited_body)
            capture.wait_for_function("""() => {
                const scroller = document.querySelector('.request .cm-scroller');
                const line = scroller.querySelector('.cm-line');
                return line && line.offsetHeight > 2 * parseFloat(getComputedStyle(line).lineHeight)
                    && scroller.scrollWidth <= scroller.clientWidth + 1;
            }""")
            capture.get_by_role("button", name="Done", exact=True).click()
            expect(capture.get_by_role("button", name="Edit", exact=True)).to_be_visible()
            preview = body.locator("pre")
            expect(preview).to_contain_text(edited_body.split("=", 1)[1])
            wide_height = preview.bounding_box()["height"]
            viewport = capture.viewport_size
            capture.set_viewport_size({**viewport, "width": 900})
            assert preview.bounding_box()["height"] > wide_height
            for region in (preview, body):
                assert region.evaluate("element => element.scrollWidth <= element.clientWidth + 1")
            capture.set_viewport_size(viewport)
        resume.click()
        if attempt == 2:
            expect(row).to_contain_text("200")
            expect(resume).to_be_enabled()
            assert demo.evaluate("window.echo") is None, "response passed its breakpoint"
            resume.click()
        demo.wait_for_function("window.echo !== null")
        expected = "message=before" if attempt == 1 else edited_body
        assert demo.evaluate("window.echo.body") == expected
        expect(resume).to_be_disabled()
    check_sessions(capture, demo)
    breakpoints.click()
    capture.locator("#bp-add").click()
    capture.locator("#bp-host").fill("disabled.test")
    capture.locator("#bp-dialog button[type=submit]").click()
    expect(rules).to_have_count(2)
    with capture.expect_response("**/breakpoints") as saved:
        rules.last.get_by_role("checkbox").uncheck()
    assert not saved.value.json()["rules"][-1]["enabled"]


def check_restored(browser, config, cleared):
    capture = browser.new_page()
    capture.goto(config.locator("#desk").get_attribute("href"))
    for tab, prefix in (("SSL", "ssl"), ("Breakpoints", "bp")):
        if prefix == "bp":
            capture.keyboard.press("Escape")
            expect(capture.locator("#ssl-panel")).to_be_hidden()
        capture.get_by_role("link", name=tab, exact=True).click()
        expect(capture.locator(f"#{prefix}-add")).to_be_enabled()
        rules = capture.locator(f"#{prefix}-list .rule-row")
        if cleared:
            expect(rules).to_have_count(0)
            continue
        expect(rules).to_have_count(2)
        expect(rules.first).to_contain_text("test" if prefix == "ssl" else "192.0.2.1/echo · 请求＋响应")
        expect(rules.first.get_by_role("checkbox")).to_be_checked()
        expect(rules.last).to_contain_text("disabled.test")
        expect(rules.last.get_by_role("checkbox")).not_to_be_checked()
        if prefix == "bp":
            state = capture.evaluate("async () => (await fetch('/breakpoints')).json()")
            assert state["active"] and not state["manual"]
        for remaining in (1, 0):
            rules.last.get_by_role("button", name="删除").click()
            expect(rules).to_have_count(remaining)
    if cleared:
        state = capture.evaluate("async () => (await fetch('/breakpoints')).json()")
        assert not state["active"] and not state["manual"]


def run():
    with tempfile.TemporaryDirectory() as tmp:
        for attempt in range(3):
            run_session(tmp, attempt)
    print("PASS: SSL, pairing, breakpoints, recording toggle, saves, history, rule persistence across restarts")


def run_session(tmp, attempt):
    with sync_playwright() as playwright:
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
            browser = playwright.chromium.launch(channel="chrome")
            config = browser.new_page()
            config.goto(entry.as_uri())
            check_config(config)
            if attempt == 0:
                check_breakpoints(browser, config)
            else:
                check_restored(browser, config, cleared=attempt == 2)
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


if __name__ == "__main__":
    run()
