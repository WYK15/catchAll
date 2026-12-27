# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["mitmproxy==12.3.1", "playwright==1.66.0"]
# ///
"""Exercise the WireGuard protocol stack with loopback streams and two temporary CAs."""
import asyncio
from ipaddress import ip_address
from pathlib import Path
import ssl
import sys
import tempfile
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from aioquic.asyncio import QuicConnectionProtocol, connect, serve
from aioquic.h3.connection import H3Connection
from aioquic.h3.events import DataReceived, HeadersReceived
from aioquic.quic.configuration import QuicConfiguration
from cryptography import x509
from mitmproxy import certs, options
from mitmproxy.proxy import layers, mode_servers, mode_specs
from mitmproxy.tools.web.master import WebMaster
from mitmproxy_rs import udp
from playwright.async_api import async_playwright, expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from catchall.engine.connections import ConnectionLog, ConnectionRecord
from catchall.web.handlers.history import history_records
from catchall.web.routes import install_routes

LOCAL = "127.0.0.1"


async def origin(reader, writer):
    request = await reader.readuntil(b"\r\n\r\n")
    keep = request.startswith(b"GET /keep ")
    connection = b"keep-alive" if keep else b"close"
    writer.write(b"HTTP/1.1 200 OK\r\nConnection: " + connection + b"\r\nContent-Length: 4\r\n\r\ndone")
    await writer.drain()
    if keep:
        await reader.read()
    writer.close()


async def forward(master, destination, reader, writer):
    handler = mode_servers.ProxyConnectionHandler(
        master, reader, writer, master.options, mode_specs.ProxyMode.parse("wireguard"))
    handler.layer = layers.modes.TransparentProxy(handler.layer.context)
    handler.layer.context.server.address = destination
    with master.addons.get("proxyserver").register_connection(handler.client.id, handler):
        await handler.handle_client()


async def exchange(master, destination, host, path, trust=None):
    finished = asyncio.Event()

    async def proxy(reader, writer):
        await forward(master, destination, reader, writer)
        finished.set()

    async with await asyncio.start_server(proxy, LOCAL, 0) as listener:
        tls = dict(ssl=ssl.create_default_context(cafile=trust), server_hostname=host) if trust else {}
        reader, writer = await asyncio.open_connection(*listener.sockets[0].getsockname(), **tls)
        writer.write(f"GET /{path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
        await writer.drain()
        assert (await reader.read()).endswith(b"done")
        writer.close()
        await finished.wait()


async def check_keyword_change(master, log, state, server_tls):
    async def expect_closed(reader, writer):
        try:
            assert await asyncio.wait_for(reader.read(1), 3) == b""
        except ConnectionResetError:
            assert writer.is_closing()
        finally:
            writer.close()

    async def proxy(reader, writer):
        await forward(master, destination, reader, writer)

    log.set_keyword("")
    trust = ssl.create_default_context(cafile=state / "origin-ca-cert.pem")
    async with (await asyncio.start_server(origin, LOCAL, 0, ssl=server_tls) as secure,
                await asyncio.start_server(proxy, LOCAL, 0) as listener):
        destination = secure.sockets[0].getsockname()
        relay = listener.sockets[0].getsockname()
        target, target_writer = await asyncio.open_connection(*relay, ssl=trust, server_hostname="api.example.test")
        other, other_writer = await asyncio.open_connection(*relay, ssl=trust, server_hostname="other.test")
        old = next(entry.record for entry in log.active.values() if entry.record.client_conn.sni == "api.example.test")
        log.set_keyword("example")
        await expect_closed(target, target_writer)
        await exchange(master, destination, "api.example.test", "reconnected", state / "mitmproxy-ca-cert.pem")
        assert old in master.view and old.client_conn.timestamp_end
        assert any(item.type == "http" and item.request.path == "/reconnected" for item in master.view)
        other_writer.write(b"GET /still-open HTTP/1.1\r\nHost: other.test\r\n\r\n")
        await other_writer.drain()
        assert (await other.read()).endswith(b"done")
        other_writer.close()
        assert not any(item.type == "http" and item.request.path == "/still-open" for item in master.view)
        proxy_trust = ssl.create_default_context(cafile=state / "mitmproxy-ca-cert.pem")
        plain, plain_writer = await asyncio.open_connection(*relay, ssl=proxy_trust, server_hostname="api.example.test")
        opaque, opaque_writer = await asyncio.open_connection(*relay, ssl=trust, server_hostname="other.test")
        opaque_writer.write(b"GET /keep HTTP/1.1\r\nHost: other.test\r\n\r\n")
        await opaque_writer.drain()
        await opaque.readuntil(b"\r\n\r\ndone")
        fresh, fresh_writer = await asyncio.open_connection(*relay, ssl=trust, server_hostname="other.test")
        log.set_keyword("*")
        await expect_closed(fresh, fresh_writer)
        await expect_closed(opaque, opaque_writer)
        plain_writer.write(b"GET /preserved HTTP/1.1\r\nHost: api.example.test\r\n\r\n")
        await plain_writer.drain()
        assert (await plain.read()).endswith(b"done")
        plain_writer.close()
        assert any(item.type == "http" and item.request.path == "/preserved" for item in master.view)
        active, active_writer = await asyncio.open_connection(*relay, ssl=proxy_trust, server_hostname="api.example.test")
        active_writer.write(b"GET /keep HTTP/1.1\r\nHost: api.example.test\r\n\r\n")
        await active_writer.drain()
        await active.readuntil(b"\r\n\r\ndone")
        log.set_keyword("")
        await expect_closed(active, active_writer)
        await exchange(master, destination, "api.example.test", "after-clear", state / "origin-ca-cert.pem")
        paths = [item.request.path for item in master.view if item.type == "http"]
        assert "/keep" in paths and "/after-clear" not in paths
        log.set_keyword("*")
        excluded, excluded_writer = await asyncio.open_connection(*relay, ssl=proxy_trust, server_hostname="other.test")
        log.set_keyword("example")
        await expect_closed(excluded, excluded_writer)

        api_rule = {"keyword": "example", "enabled": True}
        other_rule = {"keyword": "other", "enabled": True}
        log.set_rules([api_rule, other_rule, {"keyword": "api.example", "enabled": True}])
        api, api_writer = await asyncio.open_connection(*relay, ssl=proxy_trust, server_hostname="api.example.test")
        other, other_writer = await asyncio.open_connection(*relay, ssl=proxy_trust, server_hostname="other.test")
        log.set_rules([api_rule, {**other_rule, "enabled": False}])
        await expect_closed(other, other_writer)
        await exchange(master, destination, "other.test", "disabled", state / "origin-ca-cert.pem")
        api_writer.write(b"GET /keep HTTP/1.1\r\nHost: api.example.test\r\n\r\n")
        await api_writer.drain()
        await asyncio.wait_for(api.readuntil(b"\r\n\r\ndone"), 3)
        log.set_rules([])
        await expect_closed(api, api_writer)
        assert not any(item.type == "http" and item.request.path == "/disabled" for item in master.view)


class Http3Peer(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.http = H3Connection(self._quic)
        self.received = asyncio.Event()

    def quic_event_received(self, event):
        for message in self.http.handle_event(event):
            if isinstance(message, HeadersReceived) and (b":method", b"GET") in message.headers:
                self.http.send_headers(message.stream_id, [(b":status", b"200")])
                self.http.send_data(message.stream_id, b"done", end_stream=True)
                self.transmit()
            if isinstance(message, DataReceived) and message.data == b"done":
                self.received.set()


async def check_http3(master, log, state, leaf):
    server = QuicConfiguration(is_client=False, alpn_protocols=["h3"],
                               certificate=leaf.cert.to_cryptography(), private_key=leaf.privatekey)
    listener = await serve(LOCAL, 0, configuration=server, create_protocol=Http3Peer)
    destination = listener._transport.get_extra_info("sockname")

    async def proxy(stream):
        await forward(master, destination, stream, stream)

    relay = await udp.start_udp_server(LOCAL, 0, proxy)
    try:
        cases = [("", "origin"), ("example", "mitmproxy"), ("other", "origin"), ("*", "mitmproxy")]
        for index, (keyword, issuer) in enumerate(cases):
            log.set_keyword(keyword)
            client = QuicConfiguration(is_client=True, alpn_protocols=["h3"], server_name="api.example.test",
                                       cafile=str(state / f"{issuer}-ca-cert.pem"))
            async with connect(*relay.getsockname(), configuration=client, create_protocol=Http3Peer) as peer:
                peer.http.send_headers(0, [
                    (b":method", b"GET"), (b":scheme", b"https"),
                    (b":authority", f"api.example.test:{destination[1]}".encode()),
                    (b":path", f"/quic{index}".encode()),
                ], end_stream=True)
                peer.transmit()
                await peer.received.wait()
        records = [item for item in master.view if item.type == "udp"]
        assert len(records) == 4 and all(item.metadata["catchall_bytes"] > 0 for item in records)
        paths = [item.request.path for item in master.view if item.type == "http" and item.request.is_http3]
        assert paths == ["/quic1", "/quic3"], paths
    finally:
        relay.close()
        listener.close()


async def check(master, log, page, state):
    upstream = certs.CertStore.from_store(state, "origin", 2048)
    leaf = upstream.get_cert("other.test", [x509.DNSName("api.example.test"), x509.DNSName("other.test"),
                                            x509.IPAddress(ip_address(LOCAL))])
    cert = state / "leaf.pem"
    cert.write_bytes(leaf.cert.to_pem())
    server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_tls.load_cert_chain(cert, state / "origin-ca.pem")
    origin_ca = state / "origin-ca-cert.pem"
    master.options.update(ssl_verify_upstream_trusted_ca=str(origin_ca))
    await page.goto(master.web_url)
    async with (await asyncio.start_server(origin, LOCAL, 0) as plain,
                await asyncio.start_server(origin, LOCAL, 0, ssl=server_tls) as secure):
        destination = secure.sockets[0].getsockname()
        master.options.update(desk_recording=False)
        await exchange(master, destination, "other.test", "paused-opaque", origin_ca)
        log.set_keyword("example")
        await exchange(master, destination, "api.example.test", "paused-tls", state / "mitmproxy-ca-cert.pem")
        assert not list(master.view)
        master.options.update(desk_recording=True)
        for index, keyword in enumerate(("", "example", "*")):
            log.set_keyword(keyword)
            await exchange(master, plain.sockets[0].getsockname(), "other.test", f"plain{index}")
            for host in ("api.example.test", "other.test"):
                decrypt = keyword == "*" or (keyword == "example" and host.startswith("api."))
                trust = state / "mitmproxy-ca-cert.pem" if decrypt else origin_ca
                await exchange(master, destination, host, f"secure{index}", trust)

    rows = page.locator("tbody tr").filter(has_text="TLS ")
    await expect(rows).to_have_count(6)
    await expect(rows.filter(has_text="透传")).to_have_count(3)
    await expect(rows.filter(has_text="已解密")).to_have_count(3)
    await expect(rows.locator(".col-time").filter(has_text="...")).to_have_count(0)
    assert await rows.first.locator(".col-comment").evaluate("cell => cell.scrollWidth <= cell.clientWidth")
    await page.locator(".flow-table col.col-path").evaluate("column => column.style.width = '1183px'")
    label = rows.filter(has_text="透传").first.locator(".col-comment")
    await expect(label).to_be_in_viewport(ratio=1)
    assert await label.evaluate("""cell => {
        const path = cell.parentElement.querySelector('.col-path').getBoundingClientRect()
        const label = cell.getBoundingClientRect()
        return label.left === path.left && label.right <= path.right && label.top === path.top
    }""")
    for refresh in (False, True):
        if refresh:
            await page.reload()
        data = await page.evaluate("fetch('/flows').then(response => response.json())")
        summaries = [item for item in data if item["type"] == "tcp"]
        assert len(summaries) == 6 and not log.active
        for item in summaries:
            assert item["server_conn"]["address"] == list(destination)
            assert item["client_conn"]["timestamp_end"] > item["client_conn"]["timestamp_start"]
            assert item["messages_meta"]["contentLength"] > 0 and item["messages_meta"]["count"] == 0
        paths = [item["request"]["path"] for item in data if item["type"] == "http"]
        assert paths == ["/plain0", "/plain1", "/secure1", "/plain2", "/secure2", "/secure2"], paths
        search = page.get_by_placeholder("Search", exact=True)
        await search.fill("example")
        await expect(rows).to_have_count(3)
        await expect(page.locator("tr").filter(has_text="GET")).to_have_count(2)
        await search.fill(LOCAL)
        await expect(rows).to_have_count(6)
        await search.fill("")
        await expect(page.locator("tr").filter(has_text="GET")).to_have_count(6)
    await rows.first.click()
    await page.get_by_text("Connection", exact=True).click()
    await expect(page.get_by_text("api.example.test", exact=True)).to_be_visible()
    assert await rows.first.locator(".col-path").evaluate("cell => cell.clientWidth >= 200")
    async with await asyncio.start_server(origin, LOCAL, 0, ssl=server_tls) as secure:
        destination = secure.sockets[0].getsockname()
        log.set_keyword("example")
        await exchange(master, destination, LOCAL, "opaque", origin_ca)
        log.set_keyword("127.0.0")
        await exchange(master, destination, LOCAL, "by-ip", state / "mitmproxy-ca-cert.pem")
    assert [item.request.path for item in master.view if item.type == "http"][-1] == "/by-ip"
    assert not any(item.type == "http" and item.request.path == "/opaque" for item in master.view)
    with TestCase().assertNoLogs("mitmproxy.proxy.server", level="ERROR"):
        await check_http3(master, log, state, leaf)
    await page.get_by_text("Flow List", exact=True).click(timeout=3000)
    await page.get_by_placeholder("Search", exact=True).fill("~comment QUIC")
    for error, status in [("Cannot parse QUIC header: Malformed head (71d4)", "解析失败"),
                          ("Connection timed out", "连接失败")]:
        sample = next(item for item in master.view if item.type == "udp").copy()
        sample.client_conn.sni = None
        sample.client_conn.error = error
        sample.server_conn.address = (LOCAL, 443)
        layer = Mock(spec=layers.ServerQuicLayer)
        layer.context = SimpleNamespace(client=sample.client_conn, server=sample.server_conn)
        failed = ConnectionRecord(layer, master.view)
        failed.finish()
        assert failed.record.error.msg == error
        await expect(page.locator("td.col-comment").filter(has_text=f"QUIC {status} · {LOCAL}")).to_be_visible()
    sample = next(item for item in master.view if item.type == "tcp").copy()
    sample.server_conn.address = (LOCAL, 443)
    sample.client_conn.sni = "fp-test.fengkongcloud.com"
    context = SimpleNamespace(client=sample.client_conn, server=sample.server_conn)
    entry = ConnectionRecord(SimpleNamespace(context=context), master.view)
    entry.status("透传")
    await page.set_viewport_size({"width": 1672, "height": 900})
    await page.get_by_placeholder("Search", exact=True).fill("fp-test", timeout=3000)
    label = page.locator("td.col-comment").filter(has_text="HTTPS 透传 · fp-test.fengkongcloud.com")
    await expect(label).to_be_in_viewport(ratio=1)
    assert await label.evaluate("cell => cell.scrollWidth <= cell.clientWidth")
    dump = await page.request.get(f"http://{LOCAL}:18768/flows/dump?filter=fp-test")
    assert dump.ok
    history = history_records(await dump.body())
    assert len(history) == 1 and history[0]["comment"] == "HTTPS 透传 · fp-test.fengkongcloud.com"
    saved = await page.request.get(f"http://{LOCAL}:18768/flows/dump")
    history = history_records(await saved.body())
    assert len(history) == len(master.view)
    assert any(item["comment"] == f"QUIC 解析失败 · {LOCAL}" for item in history)
    assert any(item.get("messages_meta", {}).get("contentLength", 0) > 0 for item in history)
    assert any(item.get("request", {}).get("path") == "/secure1" and item["response"]["body"] == "done"
               for item in history)
    await check_keyword_change(master, log, state, server_tls)
    await check_locations(master, log, page, state, server_tls)


async def check_locations(master, log, page, state, server_tls):
    await page.get_by_placeholder("Search", exact=True).fill("secure1")
    row = page.locator("tr").filter(has_text="GET").first
    await expect(row).to_contain_text("secure1")
    await row.click(button="right")
    await page.get_by_text("Focus", exact=True).click()
    await page.get_by_text("Structure", exact=True).click()
    tree = page.locator("#desk-tree")
    await tree.locator("summary").filter(has_text="api.example.test").click(timeout=2500)
    item = tree.locator("button").filter(has_text="secure1").first
    await item.click()
    await expect(page.locator(".flow-detail")).to_be_visible()
    await item.click(button="right")
    await page.get_by_text("Block URL…", exact=True).click()
    await expect(page.locator("#block-host")).to_have_value("api.example.test")
    await expect(page.locator("#block-path")).to_have_value("/secure1")
    await page.locator("#block-port").fill("")
    await page.locator("#block-dialog button[type=submit]").click()
    await expect(page.locator("#block-dialog")).to_be_hidden()
    await page.get_by_role("button", name="Tools", exact=True).click()
    await page.get_by_role("menuitem", name="Block List").click()
    await expect(page.locator("#block-list")).to_contain_text("/secure1")
    async with page.expect_response(lambda response: response.url.endswith("/block-list") and response.request.method == "POST") as changed:
        await page.locator(".rule-mode").select_option("403")
    assert (await (await changed.value).json())["mode"] == "403"
    await expect(page.locator("#block-panel")).not_to_have_attribute("inert", "")
    await page.keyboard.press("Escape")
    await page.get_by_text("Sequence", exact=True).click()
    await expect(page.locator(".flow-table tr.selected")).to_contain_text("secure1")
    await page.get_by_placeholder("Search", exact=True).fill("")

    async def proxy(reader, writer):
        await forward(master, destination, reader, writer)

    log.set_rules([{"keyword": "*", "enabled": True},
                   {"keyword": "other.?est", "match": "host", "enabled": True, "exclude": True}])
    async with (await asyncio.start_server(origin, LOCAL, 0, ssl=server_tls) as secure,
                await asyncio.start_server(proxy, LOCAL, 0) as listener):
        destination = secure.sockets[0].getsockname()
        relay = listener.sockets[0].getsockname()
        trust = ssl.create_default_context(cafile=state / "mitmproxy-ca-cert.pem")
        reader, writer = await asyncio.open_connection(*relay, ssl=trust, server_hostname="api.example.test")
        writer.write(b"GET /secure1?x=1 HTTP/1.1\r\nHost: api.example.test\r\nConnection: close\r\n\r\n")
        await writer.drain()
        assert b"403" in await reader.readline()
        writer.close()
        await exchange(master, destination, "api.example.test", "allowed", state / "mitmproxy-ca-cert.pem")
        await exchange(master, destination, "other.test", "opaque", state / "origin-ca-cert.pem")
        log.blocks.update({"version": log.blocks.version, "rules": [
            {"host": "*.test", "port": str(destination[1]), "enabled": True}]})
        with TestCase().assertRaises((ConnectionResetError, ssl.SSLError)):
            await asyncio.open_connection(*relay, ssl=ssl.create_default_context(cafile=state / "origin-ca-cert.pem"),
                                          server_hostname="other.test")
        assert any("Blocked · *.test" in record.comment for record in master.view)
        log.blocks.update({"version": log.blocks.version, "rules": [
            {"host": "api.example.test", "path": "/deny", "query": "id=?", "enabled": True}]})
        reader, writer = await asyncio.open_connection(*relay, ssl=trust, server_hostname="api.example.test")
        writer.write(b"GET /deny?id=2 HTTP/1.1\r\nHost: api.example.test\r\nConnection: close\r\n\r\n")
        await writer.drain()
        assert not await reader.read()
        writer.close()
        assert any(record.comment == "Blocked · api.example.test/deny" for record in master.view)
        await exchange(master, destination, "api.example.test", "deny?id=22", state / "mitmproxy-ca-cert.pem")
        for index in range(40):
            await exchange(master, destination, "api.example.test", f"scroll/{index}", state / "mitmproxy-ca-cert.pem")
        await page.get_by_placeholder("Search", exact=True).fill("scroll")
        table = page.locator(".flow-table")
        await expect(table.locator("tbody tr").filter(has_text="GET").first).to_be_visible()
        await table.evaluate("table => table.scrollTop = table.scrollHeight")
        last = table.locator("tr").filter(has_text="scroll/39")
        await last.click(button="right", timeout=3000)
        await page.get_by_text("Block URL…", exact=True).click()
        await expect(page.locator("#block-path")).to_have_value("/scroll/39")
        await page.keyboard.press("Escape")
        await last.click()
        await page.get_by_role("button", name="Find in Session…", exact=True).click()
        dialog = page.locator("#find-session")
        await dialog.get_by_label("查找内容").fill("/scroll/")
        await dialog.get_by_role("button", name="Find", exact=True).click()
        hit = dialog.locator(".find-results button").first
        await hit.click()
        await expect(table.locator("tr.selected")).to_contain_text("scroll/39")
        await hit.dblclick()
        await expect(table.locator("tr.selected")).to_contain_text("scroll/0")
        await expect(table.locator("tr.selected")).to_be_in_viewport(ratio=0.5)
        await expect(dialog).to_be_visible()
        await dialog.get_by_text("Next", exact=True).click()
        second = dialog.locator(".find-results button").nth(1)
        await expect(second).to_have_attribute("aria-current", "true")
        await second.press("Enter")
        await expect(table.locator("tr.selected")).to_contain_text("scroll/1")
        await expect(dialog).to_be_visible()
        await dialog.get_by_role("button", name="关闭").click()
        await expect(dialog).to_be_hidden()


async def run():
    with tempfile.TemporaryDirectory() as tmp:
        master = WebMaster(options.Options(confdir=tmp), with_termlog=False)
        master.options.update(web_port=18768, web_host=LOCAL, web_open_browser=False,
                              connection_strategy="lazy", upstream_cert=False, server=False)
        log = ConnectionLog(master)
        install_routes(master, log)
        master.addons.add(log)
        await master.running()
        try:
            async with async_playwright() as playwright, asyncio.timeout(30):
                browser = await playwright.chromium.launch(channel="chrome")
                await check(master, log, await browser.new_page(), Path(tmp))
                await browser.close()
        finally:
            await master.done()
    print("PASS: HTTP, selective TLS, HTTP/3 without proxy errors, no SNI, connection summaries, search and reload")


if __name__ == "__main__":
    asyncio.run(run())
