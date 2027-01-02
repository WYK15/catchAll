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

ROOT = Path(__file__).resolve().parents[2]


def check_config(page):
    expect(page.get_by_role("heading", name="iPhone 配对")).to_be_visible()
    expect(page.locator("#keyword, #bp-list, nav")).to_have_count(0)
    expect(page.locator("#endpoint")).to_contain_text("127.0.0.1:51820")
    page.wait_for_function("document.getElementById('qr').naturalWidth > 0")
    expect(page.locator("#desk")).to_be_visible()
    # Check only status codes and cache policy. Never include the pairing URL in assertions.
    results = page.evaluate("""async () => {
        const post = (path, body, type = 'application/json') =>
            fetch(path, {method: 'POST', headers: {'Content-Type': type}, body});
        const config = await fetch('config');
        const rules = await fetch('breakpoints');
        return [config.headers.get('cache-control'), rules.status,
                (await fetch('/config')).status,
                (await post('config', '{}', 'text/plain')).status,
                (await post('config', '{')).status,
                (await post('config', 'x'.repeat(2049))).status,
                (await post('breakpoints', '{"version":-1,"rules":[]}')).status];
    }""")
    assert results == ["no-store", 200, 404, 403, 400, 413, 400], results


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


def check_find(page, history=False):
    page.get_by_role("button", name="Find in Session…", exact=True).click()
    dialog = page.locator("#find-session")
    query = dialog.get_by_label("查找内容")
    results = dialog.locator(".find-results button")
    status = dialog.get_by_role("status")

    def find(term):
        query.fill(term)
        dialog.get_by_role("button", name="Find", exact=True).click()

    expect(dialog.locator("[name=field]:checked")).to_have_count(5)
    find("/echo")
    expect(results.filter(has_text="Request URL").first).to_be_visible()
    find("Content-Type:")
    expect(results.filter(has_text="Request Header").first).to_be_visible()
    expect(results.filter(has_text="Response Header").first).to_be_visible()
    dialog.get_by_text("Selected", exact=True).click()
    find("message=AFTER")
    expect(results.first).to_contain_text("Request Body")
    dialog.get_by_text("Case sensitive", exact=True).click()
    find("MESSAGE=AFTER")
    expect(status).to_contain_text("未找到")
    dialog.get_by_text("Case sensitive", exact=True).click()
    dialog.get_by_text("Path", exact=True).click()
    dialog.get_by_label("限定路径").fill("/ech?")
    dialog.get_by_text("Regular expression", exact=True).click()
    find("[")
    expect(status).to_contain_text("Invalid regular expression")
    find("message=(before|after)")
    expect(results.first).to_be_visible()
    original_url = page.url
    results.nth(1).click()
    expect(dialog).to_be_visible()
    expect(results.nth(1)).to_have_attribute("aria-current", "true")
    expect(status).to_contain_text("2 /")
    expect(page).to_have_url(original_url)
    results.first.click()
    dialog.get_by_text("Next", exact=True).click()
    expect(status).to_contain_text("2 /")
    dialog.get_by_text("Previous", exact=True).click()
    expect(status).to_contain_text("1 /")
    dialog.get_by_text("Regular expression", exact=True).click()
    dialog.get_by_text("Whole words", exact=True).click()
    find("messag")
    expect(status).to_contain_text("未找到")
    dialog.get_by_text("Whole words", exact=True).click()
    dialog.get_by_text("Session", exact=True).click()
    for label in ("Request Body", "Request URL", "Request Header", "Response Header"):
        dialog.get_by_text(label, exact=True).click()
    find("mess?ge=before")
    expect(results.first).to_contain_text("Response Body")
    results.first.dblclick()
    expect(dialog).to_be_visible()
    expect(query).to_have_value("mess?ge=before")
    expect(results.first).to_have_attribute("aria-current", "true")
    assert not dialog.evaluate("element => element.matches(':modal')")
    if history:
        expect(page.locator("article")).to_contain_text("message=before")
    else:
        expect(page.locator(".flow-detail section.response")).to_be_visible()
    dialog.get_by_role("button", name="关闭").click()
    expect(dialog).to_be_hidden()


def check_sessions(capture, demo, tmp):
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
    export_button = subset.get_by_role("button", name="Export ▾", exact=True)
    expect(export_button).to_be_enabled()
    export_button.click()
    export_menu = subset.get_by_role("menu")
    expect(export_menu.get_by_role("menuitem")).to_have_text([
        "Copy raw request",
        "Copy raw response",
        "Copy raw request and response",
        "Copy as cURL",
        "Copy as HTTPie",
    ])
    subset.keyboard.press("Escape")
    expect(export_menu).to_be_hidden()
    subset.context.grant_permissions(["clipboard-read", "clipboard-write"])
    for item_name, expected in [
        ("Copy as cURL", "curl "),
        ("Copy as HTTPie", "http POST "),
        ("Copy raw request", "POST /echo HTTP/"),
        ("Copy raw response", "HTTP/1.1 200 OK"),
        ("Copy raw request and response", "message=after"),
    ]:
        export_button.click()
        export_menu.get_by_role("menuitem", name=item_name, exact=True).click()
        expect(export_menu).to_be_hidden()
        expect(subset.locator(".export-status")).to_have_text("已复制")
        copied = subset.evaluate("() => navigator.clipboard.readText()")
        assert expected in copied, (item_name, copied)
    check_find(subset, history=True)
    capture.locator(".flow-table tbody tr").filter(has_text="POST").last.click()
    capture.get_by_text("Structure", exact=True).click()
    capture.get_by_role("link", name="Options", exact=True).click()
    check_find(capture)
    expect(capture.locator("header nav a.active")).to_have_text("Flow List")
    expect(capture.locator(".flow-table tr.selected")).to_contain_text("POST")
    expect(capture.locator("#desk-tree")).to_be_hidden()
    search.blur()
    capture.keyboard.press("Meta+f")
    find_dialog = capture.locator("#find-session")
    expect(find_dialog).to_be_visible()
    find_dialog.get_by_text("Request URL", exact=True).click()
    find_dialog.get_by_text("Response Body", exact=True).click()
    find_dialog.get_by_label("查找内容").fill("10.0.0.2/")
    find_dialog.get_by_role("button", name="Find", exact=True).click()
    find_dialog.locator(".find-results button").filter(has_text="GET").first.dblclick()
    expect(capture.locator(".flow-table tr.selected")).to_contain_text("GET")
    capture.get_by_text("Flow List", exact=True).click()
    expect(find_dialog).to_be_visible()
    find_dialog.get_by_role("button", name="关闭").click()
    expect(search).to_have_value("")
    search.fill("echo")
    search.blur()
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
    marker = subprocess.check_output([ROOT / "catchall", "capture", "mark", "--state-dir", tmp])
    mark = json.loads(marker)["data"]["mark"]
    with capture.expect_response("**/clear") as cleared:
        quick_clear.click()
    stale = subprocess.run([ROOT / "catchall", "flows", "list", "--after", mark, "--state-dir", tmp],
                           capture_output=True, timeout=10)
    assert stale.returncode == 1 and json.loads(stale.stdout)["error"]["code"] == "MARK_EXPIRED"
    assert cleared.value.ok
    assert capture.evaluate("async () => (await fetch('/flows')).json()") == []
    expect(subset.locator("tbody tr")).to_have_count(2)


def open_tool(page, name):
    page.get_by_role("button", name="Tools", exact=True).click()
    page.get_by_role("menuitem", name=name, exact=True).click()
    expect(page.locator("#desk-tools-menu")).to_be_hidden()


def check_tools(page):
    trigger = page.get_by_role("button", name="Tools", exact=True)
    menu = page.locator("#desk-tools-menu")
    original = page.viewport_size
    page.set_viewport_size({"width": 700, "height": 540})
    trigger.press("ArrowDown")
    expect(menu).to_be_in_viewport(ratio=1)
    expect(menu.get_by_role("menuitem", name="SSL Proxying")).to_be_focused()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(page.locator("#bp-panel")).to_be_visible()
    page.keyboard.press("Escape")
    expect(trigger).to_be_focused()
    trigger.click()
    page.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    page.set_viewport_size(original)
    expect(page.locator('header nav [aria-controls="ssl-panel"]')).to_have_count(0)
    for name, selector in [("SSL Proxying", "#ssl-panel"), ("Find in Session", "#find-session"),
                           ("关注列表", "dialog:has-text('关注域名')")]:
        open_tool(page, name)
        expect(page.locator(selector)).to_be_visible()
        page.keyboard.press("Escape")
        if selector == "#find-session":
            expect(page.locator(selector)).to_be_visible()
            page.locator(selector).get_by_role("button", name="关闭").click()
        expect(page.locator(selector)).to_be_hidden()


def check_breakpoints(browser, config, tmp):
    capture = browser.new_page()
    capture.goto(config.locator("#desk").get_attribute("href"))
    demo = browser.new_page()
    demo.goto("http://127.0.0.1:18766/")
    first_get = capture.locator("tr").filter(has_text="GET").first
    first_get.wait_for()
    check_tools(capture)
    first_get.click(button="right")
    capture.locator("#desk-menu").get_by_text("Breakpoints…", exact=True).click()
    expect(capture.locator("#bp-method")).to_have_value("GET")
    expect(capture.locator("#bp-path")).to_have_value("/")
    capture.keyboard.press("Escape")
    def block_cli(*args):
        result = subprocess.run([ROOT / "catchall", "block", *args, "--state-dir", tmp],
                                capture_output=True, timeout=10)
        return json.loads(result.stdout)

    old_version = block_cli("list")["data"]["version"]
    open_tool(capture, "Block List")
    capture.locator("#block-add").click()
    capture.locator("#block-host").fill("alpha.test\n*.beta.test")
    capture.locator("#block-dialog button[type=submit]").click()
    expect(capture.locator("#block-list .rule-row")).to_have_count(2)
    capture.locator("#block-panel .rule-switch").uncheck()
    expect(capture.locator("#block-panel [role=status]")).to_have_text("已暂停")
    capture.keyboard.press("Escape")
    stale = block_cli("enable", "--version", old_version, "--confirm")
    assert stale["error"]["code"] == "VERSION_CONFLICT"
    current = block_cli("list")["data"]
    assert not current["enabled"] and len(current["rules"]) == 2
    changed = block_cli("add", "--host", "cli.test", "--version", current["version"], "--confirm")["data"]
    open_tool(capture, "Block List")
    expect(capture.locator("#block-list .rule-row")).to_have_count(3)
    expect(capture.locator("#block-list .rule-row").last).to_contain_text("cli.test")
    capture.keyboard.press("Escape")
    assert block_cli("remove", "--index", "3", "--version", changed["version"], "--confirm")["ok"]
    search = capture.get_by_placeholder("Search", exact=True)
    search.fill("example")
    expect(first_get).not_to_be_visible()
    open_tool(capture, "SSL Proxying")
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
    open_tool(capture, "SSL Proxying")
    expect(ssl_rules.first).to_contain_text("test")
    expect(first_get).to_be_visible()
    capture.keyboard.press("Escape")
    open_tool(capture, "Cert · 安装证书")
    guide = capture.locator("#cert-panel")
    expect(panel).to_be_hidden()
    expect(guide).to_be_visible()
    qr = guide.get_by_role("img", name="扫码下载抓包证书")
    expect(qr).to_be_in_viewport(ratio=1)
    assert qr.evaluate("async image => { await image.decode(); return image.naturalWidth > 0; }")
    for cert_path in ("/ssl", "/cer"):
        certificate = capture.request.get(f"http://127.0.0.1:18766{cert_path}")
        assert certificate.ok and certificate.headers["content-type"] == "application/x-x509-ca-cert"
        assert certificate.headers["content-disposition"] == 'attachment; filename="catchall.cer"'
    for text in ("WireGuard", "http://catch.pro/ssl", "http://10.0.0.2/cer", "已下载描述文件",
                 "证书信任设置", "Android 安装", "catchall.cer", "https://catch.pro/"):
        expect(guide).to_contain_text(text)
    assert guide.evaluate("element => element.matches(':modal')")
    guide.get_by_role("button", name="关闭").click()
    pairing_tab = capture.get_by_role("link", name="配对", exact=True)
    pairing_tab.click()
    pairing_panel = capture.locator("#pairing-panel")
    expect(pairing_panel).to_be_visible()
    expect(pairing_panel.locator("#pairing-endpoint")).to_contain_text("127.0.0.1:51820")
    capture.wait_for_function("document.getElementById('pairing-qr').naturalWidth > 0")
    pairing_panel.get_by_role("button", name="关闭").click()
    expect(capture).to_have_url(selected)
    expect(first_get).to_be_visible()
    breakpoints = capture.get_by_role("link", name="Breakpoints", exact=True)
    breakpoints.click()
    expect(guide).to_be_hidden()
    expect(panel).to_be_hidden()
    expect(first_get).to_be_visible()
    settings = capture.get_by_role("dialog", name="Breakpoints 设置")
    expect(settings).to_be_visible()
    assert settings.evaluate("element => element.matches(':modal')")
    rules = settings.locator("#bp-list .rule-row")
    expect(rules).to_have_count(1)
    capture.locator("#bp-add").click()
    capture.locator("#bp-host").fill("api.example.test")
    capture.locator("#bp-path").fill("/demo")
    capture.get_by_role("button", name="保存", exact=True).click()
    expect(rules).to_have_count(2)
    expect(rules.last).to_contain_text("api.example.test/demo")
    search_rules = settings.get_by_role("searchbox")
    search_rules.fill("api.example")
    expect(rules).to_have_count(1)
    rules.first.get_by_text("api.example.test/demo").dblclick()
    capture.locator("#bp-path").fill("/cancelled")
    capture.locator("#bp-cancel").click()
    expect(settings).to_be_visible()
    expect(rules.first).to_contain_text("api.example.test/demo")
    search_rules.fill("")
    expect(rules).to_have_count(2)
    settings.locator(".rule-switch").uncheck()
    expect(settings.get_by_role("status")).to_have_text("已暂停")
    settings.locator(".rule-switch").check()
    expect(settings.get_by_role("status")).to_have_text("已启用 2 条")
    with capture.expect_response("**/breakpoints") as saved:
        rules.last.get_by_role("checkbox").uncheck()
    assert not saved.value.json()["rules"][-1]["enabled"]
    rules.last.get_by_role("button", name="删除").click()
    expect(rules).to_have_count(1)
    settings.get_by_role("button", name="关闭").click()
    expect(settings).to_be_hidden()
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
            capture.keyboard.press("Escape")
            expect(settings).to_be_hidden()

        send_demo(demo)
        expect(rows).to_have_count(attempt)
        row = rows.last
        if attempt == 1:
            search.fill("invisible.test")
            expect(row).not_to_be_visible()
            capture.get_by_text("待处理 (1)", exact=True).click()
            expect(capture.locator("#desk-tree")).to_contain_text("请求暂停")
            capture.get_by_text("Sequence", exact=True).click()
            search.fill("")
            search.blur()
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
    check_sessions(capture, demo, tmp)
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
    open_tool(capture, "Block List")
    expect(capture.locator("#block-list .rule-row")).to_have_count(2)
    expect(capture.locator("#block-panel .rule-switch")).not_to_be_checked()
    capture.keyboard.press("Escape")
    for tab, prefix in (("SSL Proxying", "ssl"), ("Breakpoints", "bp")):
        if prefix == "bp":
            capture.keyboard.press("Escape")
            expect(capture.locator("#ssl-panel")).to_be_hidden()
        open_tool(capture, tab)
        expect(capture.locator(f"#{prefix}-add")).to_be_enabled()
        rules = capture.locator(f"#{prefix}-list .rule-row")
        if cleared:
            expect(rules).to_have_count(0)
            continue
        expect(rules).to_have_count(2)
        if prefix == "ssl":
            expect(rules.first).to_contain_text("test")
        else:
            expect(rules.first.locator(".bp-description > span")).to_have_text(
                ["POST", "10.0.0.2/echo", "请求＋响应"])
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
            [ROOT / "start.command", "--no-browser", "--state-dir", tmp,
             "--allow", "block", "--endpoint", "127.0.0.1"], cwd=ROOT, start_new_session=True,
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
                check_breakpoints(browser, config, tmp)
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
