"""WireGuard capture desk, using mitmweb for flow inspection and editing."""
import html
import json
import socket

from mitmproxy import ctx, dns, exceptions, http

from catchall.config import DEMO, DEMO_HOST, PREVIEW_PORT, VPN_PORT
from catchall.rules.breakpoints import build_breakpoints
from catchall.rules.storage import load_rules, save_rules
from catchall.web.handlers.pairing import start_pairing
from catchall.web.resources import template

from .wireguard import pairing_qr

DEMO_FORM = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>测试请求</title><h1>测试请求</h1>
<form method="post" action="/echo"><label>消息 <input name="message" value="before"></label>
<button>发送到 /echo</button></form><p>在电脑抓包窗口点 Resume 放行，此页会显示收到的内容。需要改消息时，可先点 Edit。</p></html>"""


class CaptureDesk:
    def __init__(self, state, hosts, routes, endpoint, open_browser):
        self.state = state
        self.hosts = hosts
        self.routes = routes
        self.endpoint = endpoint
        self.open_browser = open_browser
        self.page = state / "连接设备.html"

    def write_pairing_page(self, web_url):
        layout = template("standalone.html").decode("utf-8")
        for key, value in {
            "QR": pairing_qr(self.state, self.hosts, self.endpoint, self.routes), "DESK": html.escape(web_url, quote=True),
            "PREVIEW": f"http://127.0.0.1:{PREVIEW_PORT}/",
            "DEMO": DEMO, "ENDPOINT": f"{self.endpoint}:{VPN_PORT}",
            "HOSTS": html.escape(", ".join(self.hosts)) if self.hosts else "全部 IPv4 域名及地址",
        }.items():
            layout = layout.replace("{{" + key + "}}", value)
        self.page.write_text(layout, encoding="utf-8")

    def dns_request(self, flow: dns.DNSFlow):
        if flow.response or flow.error or not flow.request.questions:
            return
        question = flow.request.questions[0]
        name = question.name.rstrip(".").lower()
        if name != DEMO_HOST or question.class_ != dns.classes.IN:
            return
        if question.type == dns.types.A:
            answer = dns.ResourceRecord(
                name=question.name, type=dns.types.A, class_=dns.classes.IN,
                ttl=60, data=socket.inet_aton(DEMO),
            )
            flow.response = flow.request.succeed([answer])
        elif question.type == dns.types.AAAA:
            flow.response = flow.request.succeed([])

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
        elif path in ("/ssl", "/cer"):
            from cryptography import x509
            from cryptography.hazmat.primitives.serialization import Encoding
            cert = x509.load_pem_x509_certificate((self.state / "mitmproxy-ca-cert.pem").read_bytes())
            flow.response = http.Response.make(
                200, cert.public_bytes(Encoding.DER),
                {
                    "Content-Type": "application/x-x509-ca-cert",
                    "Content-Disposition": 'attachment; filename="catchall.cer"',
                },
            )
        else:
            flow.response = http.Response.make(404, b"Not found")

    def done(self):
        self.page.unlink(missing_ok=True)


class KeywordDesk(CaptureDesk):
    """Full desk settings shared by the pairing service, mitmweb and CLI."""

    def __init__(self, *args):
        super().__init__(*args)
        self.page = self.state / "关键词配置.html"

    def write_pairing_page(self, web_url):
        self.qr = pairing_qr(self.state, self.hosts, self.endpoint, self.routes)
        self.pairing = start_pairing(self)

    def done(self):
        if hasattr(self, "pairing"):
            self.pairing.stop()
        super().done()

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
