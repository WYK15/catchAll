# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["mitmproxy==12.3.1", "segno==1.6.6"]
# ///
"""macOS WireGuard capture desk, using mitmweb for flow inspection and editing."""
import argparse
import asyncio
import base64
import fcntl
import html
import io
import ipaddress
import json
import logging
import os
from pathlib import Path
import re
import signal
import socket
import sys
import webbrowser

from mitmproxy import ctx, exceptions, http, options
from mitmproxy.tools.web.master import WebMaster
from mitmproxy_rs import wireguard
import segno
from breakpoints import build_breakpoints

DEMO = "192.0.2.1"
DEMO_HTTP_HOST = rf"^{re.escape(DEMO)}:80$"
WEB_PORT = 18765
PREVIEW_PORT = 18766
VPN_PORT = 51820
DEMO_BREAKPOINT = r"~q & ~m POST & ~d ^192\.0\.2\.1$ & ~u /echo$"
DEFAULT_STATE = Path.home() / "Library/Application Support/MacPacketLab"
DEMO_FORM = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>测试请求</title><h1>测试请求</h1>
<form method="post" action="/echo"><label>消息 <input name="message" value="before"></label>
<button>发送到 /echo</button></form><p>在 Mac 抓包窗口点 Resume 放行，此页会显示收到的内容。需要改消息时，可先点 Edit。</p></html>"""


def lan_ip():
    # UDP connect selects an interface without sending a datagram.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(("192.0.2.2", 9))
        return sock.getsockname()[0]


def host_routes(names):
    hosts = {DEMO}
    routes = {DEMO}
    for raw in names:
        name = raw.rstrip(".").lower().encode("idna").decode()
        if not re.fullmatch(r"[a-z0-9.-]+", name):
            raise ValueError(f"请输入 IPv4 地址或域名：{raw}")
        routes.update(item[4][0] for item in socket.getaddrinfo(
            name, None, socket.AF_INET, socket.SOCK_STREAM))
        hosts.add(name)
    return sorted(hosts), sorted(routes)


class CaptureDesk:
    def __init__(self, state, hosts, routes, endpoint, open_browser):
        self.state = state
        self.hosts = hosts
        self.routes = routes
        self.endpoint = endpoint
        self.open_browser = open_browser
        self.page = state / "连接设备.html"

    def running(self):
        self.write_pairing_page(ctx.master.web_url)
        print(f"抓包台已启动。配对页：{self.page}\n按 Control-C 停止。", flush=True)
        if self.open_browser:
            webbrowser.open(self.page.as_uri())

    def pairing_qr(self, keyword=""):
        keys = json.loads((self.state / "wireguard.conf").read_text())
        dns = "" if self.hosts else "DNS = 10.0.0.53\n"
        config = (
            f"[Interface]\nPrivateKey = {keys['client_key']}\nAddress = 10.0.0.1/32\n{dns}\n"
            f"[Peer]\nPublicKey = {wireguard.pubkey(keys['server_key'])}\n"
            f"Endpoint = {self.endpoint}:{VPN_PORT}\n"
            f"AllowedIPs = {', '.join(self.routes)}\n"
            "PersistentKeepalive = 25\n"
        )
        if keyword:
            config = f"# Host filter: {keyword}\n{config}"
        qr = io.BytesIO()
        segno.make(config, micro=False).save(qr, kind="png", scale=5)
        return base64.b64encode(qr.getvalue()).decode()

    def write_pairing_page(self, web_url):
        layout = Path(__file__).with_name("pair.html").read_text()
        for key, value in {
            "QR": self.pairing_qr(), "DESK": html.escape(web_url, quote=True),
            "PREVIEW": f"http://127.0.0.1:{PREVIEW_PORT}/",
            "DEMO": DEMO, "ENDPOINT": f"{self.endpoint}:{VPN_PORT}",
            "HOSTS": html.escape(", ".join(self.hosts)) if self.hosts else "全部 IPv4 域名及地址",
        }.items():
            layout = layout.replace("{{" + key + "}}", value)
        self.page.write_text(layout)

    async def request(self, flow: http.HTTPFlow):
        if flow.request.host != DEMO:
            return
        if flow.intercepted:
            # The normal view update runs after this hook, but the UI needs it to resume.
            ctx.master.view.update([flow])
            await flow.wait_for_resume()
        if flow.error:
            return
        path = flow.request.path.split("?", 1)[0]
        if path == "/":
            flow.response = http.Response.make(200, DEMO_FORM, {"Content-Type": "text/html; charset=utf-8"})
        elif path == "/echo":
            result = {
                "method": flow.request.method, "path": flow.request.path,
                "headers": dict(flow.request.headers),
                "body": flow.request.get_text(strict=False),
            }
            flow.response = http.Response.make(200, json.dumps(result, ensure_ascii=False, indent=2),
                                               {"Content-Type": "application/json; charset=utf-8"})
        elif path == "/ca.cer":
            from cryptography import x509
            from cryptography.hazmat.primitives.serialization import Encoding
            cert = x509.load_pem_x509_certificate((self.state / "mitmproxy-ca-cert.pem").read_bytes())
            flow.response = http.Response.make(200, cert.public_bytes(Encoding.DER),
                                               {"Content-Type": "application/x-x509-ca-cert"})
        else:
            flow.response = http.Response.make(404, b"Not found")

    def done(self):
        self.page.unlink(missing_ok=True)


class KeywordDesk(CaptureDesk):
    """Serve the Node UI over the parent's private stdin/stdout pipes."""

    def running(self):
        self.rules, self.rule_filter = build_breakpoints([
            dict(enabled=True, request=True, response=False, method="POST",
                 host=DEMO, path="/echo", port="", protocol="", query="")
        ])
        self.rules_version = 0
        self.applied_filter = DEMO_BREAKPOINT
        self.control_task = asyncio.create_task(self.read_keywords())

    @staticmethod
    def scoped_filter(expression, view_filter):
        if expression and view_filter:
            return f"({expression}) & ({view_filter})"
        return expression

    def breakpoints(self, command):
        action = command.get("action")
        if action == "set":
            if command.get("version") != self.rules_version:
                raise ValueError("规则已在其他页面更新，请重新打开断点设置。")
            rules, expression = build_breakpoints(command.get("rules"))
            expression = expression or None
            scoped = self.scoped_filter(expression, ctx.options.view_filter)
            try:
                ctx.options.update(intercept=scoped)
            except exceptions.OptionsError as error:
                raise ValueError("抓包引擎无法应用此规则，请检查填写的条件。") from error
            ctx.options.update(intercept_active=bool(scoped))
            self.rules, self.rule_filter, self.applied_filter = rules, expression, scoped
            self.rules_version += 1
        elif action != "get":
            raise ValueError("未知的断点操作。")
        return {"rules": self.rules, "version": self.rules_version,
                "manual": ctx.options.intercept != self.applied_filter,
                "active": ctx.options.intercept_active}

    def apply_keyword(self, keyword):
        if not isinstance(keyword, str) or not re.fullmatch(r"\*|[a-zA-Z0-9._-]{0,253}", keyword):
            raise ValueError("请输入域名或 IPv4 关键词，或单独输入 * 以匹配全部。")
        keyword = keyword.lower()
        qr = self.pairing_qr(keyword)
        allow = [DEMO_HTTP_HOST]
        view_filter = None
        if keyword == "*":
            allow = []  # An empty mitmproxy allowlist accepts every host.
        elif keyword:
            literal = re.escape(keyword)
            # allow_hosts receives host:port. Match only the host portion.
            allow.append(rf"^[^:]*{literal}[^:]*:[0-9]+$")
            view_filter = f"~d {literal}"
        changes = dict(allow_hosts=allow, view_filter=view_filter)
        # Keep form-managed pauses visible. Preserve rules entered directly in mitmweb.
        if ctx.options.intercept == self.applied_filter:
            rule = self.scoped_filter(self.rule_filter, view_filter)
            changes["intercept"] = rule
            active = ctx.options.intercept_active
            ctx.options.update(**changes)
            self.applied_filter = rule
            ctx.options.update(intercept_active=active)
        else:
            ctx.options.update(**changes)
        return {"keyword": keyword, "qr": qr, "webUrl": ctx.master.web_url,
                "endpoint": f"{self.endpoint}:{VPN_PORT}"}

    async def read_keywords(self):
        reader = asyncio.StreamReader()
        transport, _ = await asyncio.get_running_loop().connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer)
        try:
            print(json.dumps(self.apply_keyword("")), flush=True)
            while line := await reader.readline():
                try:
                    command = json.loads(line)
                    result = self.breakpoints(command) if isinstance(command, dict) else self.apply_keyword(command)
                except ValueError as error:
                    result = {"error": str(error)}
                print(json.dumps(result), flush=True)
        finally:
            transport.close()
            ctx.master.shutdown()

    def done(self):
        self.control_task.cancel()


async def run(args):
    state = args.state_dir.expanduser().resolve()
    os.umask(0o077)
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (state / "instance.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("抓包台已在运行。请先停止当前实例，再用新的目标配置启动。")
        if args.all:
            hosts, routes = [], ["0.0.0.0/0"]
        else:
            hosts, addresses = host_routes(args.host)
            routes = [ip + "/32" for ip in addresses]
        endpoint = str(ipaddress.IPv4Address(args.endpoint or lan_ip()))
        desk_class = KeywordDesk if args.keyword_control else CaptureDesk
        desk = desk_class(state, hosts, routes, endpoint, not args.no_browser)
        desk.page.unlink(missing_ok=True)
        opts = options.Options(confdir=str(state))
        master = WebMaster(opts, with_termlog=False)
        master.addons.add(desk)
        opts.update(
            mode=[f"wireguard@{endpoint}:{VPN_PORT}",
                  f"reverse:http://{DEMO}@127.0.0.1:{PREVIEW_PORT}"],
            web_host="127.0.0.1", web_port=WEB_PORT, web_open_browser=False,
            connection_strategy="lazy", upstream_cert=False,
            allow_hosts=(
                [DEMO_HTTP_HOST] if args.keyword_control
                else [rf"^{re.escape(h)}(:[0-9]+)?$" for h in hosts]
            ),
            intercept=DEMO_BREAKPOINT if args.all else r"~q & ~m POST & ~u /echo$",
        )
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            loop.add_signal_handler(sig, master.shutdown)
        await master.run()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Mac 抓包台")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--host", action="append", default=[], help="调试服务的域名或 IPv4，可重复指定")
    scope.add_argument("--all", action="store_true", help="让所有 IPv4 目标走 VPN，并取消域名过滤")
    parser.add_argument("--endpoint", help="iPhone 可访问的 Mac 局域网 IPv4")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--keyword-control", action="store_true", help=argparse.SUPPRESS)
    logging.basicConfig(level=logging.WARNING)
    try:
        asyncio.run(run(parser.parse_args()))
    except (OSError, ValueError) as error:
        sys.exit(f"启动失败：{error}")
