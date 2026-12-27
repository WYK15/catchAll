# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["mitmproxy==12.3.1", "segno==1.6.6", "mcp==1.30.0"]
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
from mitmproxy.tools.web import app
from mitmproxy.tools.web.master import WebMaster
from mitmproxy_rs import wireguard
import segno
from catchall_core import DEFAULT_STATE
from breakpoints import build_breakpoints
from connections import ConnectionLog
from rule_store import load_rules, save_rules

DEMO = "192.0.2.1"
WEB_PORT = 18765
PREVIEW_PORT = 18766
VPN_PORT = 51820
DEMO_BREAKPOINT = r"~q & ~m POST & ~d ^192\.0\.2\.1$ & ~u /echo$"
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


class CertificateQR(app.RequestHandler):
    def get(self):
        image = io.BytesIO()
        segno.make(f"http://{DEMO}/ca.cer", micro=False).save(image, kind="png", scale=5)
        self.set_header("Content-Type", "image/png")
        self.write(image.getvalue())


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
        scope = "全部 IPv4" if not self.hosts else "仅演示地址" if self.hosts == [DEMO] else "演示地址和指定目标"
        print(f"独立抓包台已启动（{scope}）。配对页：{self.page}\n按 Control-C 停止。", flush=True)
        if self.open_browser:
            webbrowser.open(self.page.as_uri())

    def pairing_qr(self):
        keys = json.loads((self.state / "wireguard.conf").read_text())
        dns = "" if self.hosts else "DNS = 10.0.0.53\n"
        config = (
            f"[Interface]\nPrivateKey = {keys['client_key']}\nAddress = 10.0.0.1/32\n{dns}\n"
            f"[Peer]\nPublicKey = {wireguard.pubkey(keys['server_key'])}\n"
            f"Endpoint = {self.endpoint}:{VPN_PORT}\n"
            f"AllowedIPs = {', '.join(self.routes)}\n"
            "PersistentKeepalive = 25\n"
        )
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
        if flow.request.host != DEMO or flow.response or flow.error:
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

    def restore_breakpoints(self):
        self.rules_path = self.state / "breakpoints.json"
        data = load_rules(self.rules_path, [
            dict(enabled=True, request=True, response=False, method="POST",
                 host=DEMO, path="/echo", port="", protocol="", query="")
        ])
        if isinstance(data, list):
            data = {"rules": data}
        if not isinstance(data, dict) or not isinstance(data.get("enabled", True), bool):
            raise ValueError("断点设置格式有误。")
        self.enabled = data.get("enabled", True)
        self.rules, expression = build_breakpoints(data.get("rules"))
        self.rules_version = 0
        self.applied_filter = (expression or None) if self.enabled else None
        return self.applied_filter

    def running(self):
        self.qr = self.pairing_qr()
        self.control_task = asyncio.create_task(self.read_keywords())

    def breakpoints(self, command):
        action = command.get("action")
        if action == "set":
            if command.get("version") != self.rules_version:
                raise ValueError("规则已在其他页面更新，请重新打开断点设置。")
            rules, expression = build_breakpoints(command.get("rules"))
            enabled = command.get("enabled", self.enabled)
            if not isinstance(enabled, bool):
                raise ValueError("断点开关格式有误。")
            expression = (expression or None) if enabled else None
            previous = ctx.options.intercept, ctx.options.intercept_active
            try:
                ctx.options.update(intercept=expression)
            except exceptions.OptionsError as error:
                raise ValueError("抓包引擎无法应用此规则，请检查填写的条件。") from error
            try:
                save_rules(self.rules_path, {"enabled": enabled, "rules": rules})
            except ValueError:
                ctx.options.update(intercept=previous[0])
                ctx.options.update(intercept_active=previous[1])
                raise
            self.enabled = enabled
            self.rules, self.applied_filter = rules, expression
            self.rules_version += 1
        elif action != "get":
            raise ValueError("未知的断点操作。")
        return {"enabled": self.enabled, "rules": self.rules, "version": self.rules_version,
                "manual": ctx.options.intercept != self.applied_filter,
                "active": ctx.options.intercept_active}

    def config(self):
        return {"keyword": self.connections.keyword, "qr": self.qr, "webUrl": ctx.master.web_url,
                "endpoint": f"{self.endpoint}:{VPN_PORT}"}

    async def read_keywords(self):
        reader = asyncio.StreamReader()
        transport, _ = await asyncio.get_running_loop().connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer)
        try:
            print(json.dumps(self.config()), flush=True)
            while line := await reader.readline():
                try:
                    command = json.loads(line)
                    if isinstance(command, str):
                        self.connections.set_keyword(command)
                        result = self.config()
                    elif command == {"action": "config"}:
                        result = self.config()
                    else:
                        result = self.breakpoints(command)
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
        intercept = DEMO_BREAKPOINT if args.all else r"~q & ~m POST & ~u /echo$"
        if args.keyword_control:
            intercept = desk.restore_breakpoints()
            master.app.add_handlers(r".*", [(r"/cert-qr\.png", CertificateQR)])
            desk.connections = ConnectionLog(master)
            master.addons.add(desk.connections)
        from catchall_core.control import Control
        master.addons.add(Control(state, master, desk, args.allow, args.traffic_host))
        master.addons.add(desk)
        opts.update(
            mode=[f"wireguard@{endpoint}:{VPN_PORT}",
                  f"reverse:http://{DEMO}@127.0.0.1:{PREVIEW_PORT}"],
            web_host="127.0.0.1", web_port=WEB_PORT, web_open_browser=False,
            connection_strategy="lazy", upstream_cert=False,
            allow_hosts=[rf"^{re.escape(h)}(:[0-9]+)?$" for h in hosts],
            intercept=intercept,
        )
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            loop.add_signal_handler(sig, master.shutdown)
        await master.run()


if __name__ == "__main__":
    if sys.argv[1:2] == ["cli"]:
        from catchall_core.cli import main
        sys.exit(main(sys.argv[2:], DEFAULT_STATE))
    parser = argparse.ArgumentParser(description="Mac 抓包台")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--host", action="append", default=[], help="调试服务的域名或 IPv4，可重复指定")
    scope.add_argument("--all", action="store_true", help="让所有 IPv4 目标走 VPN，并取消域名过滤")
    parser.add_argument("--endpoint", help="iPhone 可访问的 Mac 局域网 IPv4")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--no-browser", action="store_true")
    from catchall_core.commands import PERMISSIONS
    parser.add_argument("--allow", choices=PERMISSIONS, action="append", default=[])
    parser.add_argument("--traffic-host", action="append", default=[])
    parser.add_argument("--keyword-control", action="store_true", help=argparse.SUPPRESS)
    logging.basicConfig(level=logging.WARNING)
    try:
        asyncio.run(run(parser.parse_args()))
    except (OSError, ValueError) as error:
        sys.exit(f"启动失败：{error}")
