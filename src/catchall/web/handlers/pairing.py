"""Loopback-only pairing page and settings for the full desk."""
import json
import secrets
from pathlib import Path
from tempfile import NamedTemporaryFile

from mitmproxy.tools.web import app as web_app
from tornado.web import Application, RequestHandler

from ..resources import template

PORT = 18767
ADDRESS = f"127.0.0.1:{PORT}"
ORIGIN = "http://" + ADDRESS


class PairingHandler(RequestHandler):
    def initialize(self, desk, prefix):
        self.desk = desk
        self.prefix = prefix

    def set_default_headers(self):
        self.set_header("Cache-Control", "no-store")
        self.set_header("Referrer-Policy", "no-referrer")
        self.set_header("X-Content-Type-Options", "nosniff")
        self.set_header("X-Frame-Options", "DENY")

    def reject(self, status, message):
        self.set_status(status)
        self.finish({"error": message})

    def prepare(self):
        uri = self.request.uri
        if self.request.host != ADDRESS or not uri.startswith(self.prefix):
            return self.reject(404, "请从电脑的 iPhone 配对页进入。")
        self.resource = uri[len(self.prefix):]
        if self.resource not in ("config", "breakpoints") and not (
                self.request.method == "GET" and self.resource == ""):
            self.reject(404, "地址无效。")

    def get(self):
        if self.resource == "":
            self.set_header("Content-Type", "text/html; charset=utf-8")
            self.write(template("pairing.html"))
        elif self.resource == "config":
            self.write(self.desk.config())
        else:
            self.write(self.desk.breakpoints({"action": "get"}))

    def post(self):
        headers = self.request.headers
        if headers.get("Origin") != ORIGIN or headers.get("Content-Type") != "application/json":
            return self.reject(403, "请在本机配置页提交设置。")
        if len(self.request.body) > (2048 if self.resource == "config" else 48 * 1024):
            return self.reject(413, "提交的配置过长。")
        try:
            data = json.loads(self.request.body)
        except (ValueError, RecursionError):
            return self.reject(400, "无效的 JSON。")
        if not isinstance(data, dict):
            return self.reject(400, "配置格式错误。")
        try:
            if self.resource == "config":
                if not isinstance(data.get("keyword"), str):
                    return self.reject(400, "请输入关键词。")
                self.desk.connections.set_keyword(data["keyword"].strip())
                self.write(self.desk.config())
            else:
                self.write(self.desk.breakpoints({**data, "action": "set"}))
        except ValueError as error:
            self.reject(400, str(error))

    def log_exception(self, typ, value, tb):
        # The URL contains the pairing capability. Never log request details.
        import logging
        logging.error("Pairing request failed (%s)", typ.__name__)


class DeskPairing(web_app.RequestHandler):
    def set_default_headers(self):
        self.set_header("Cache-Control", "no-store")
        self.set_header("Referrer-Policy", "no-referrer")
        self.set_header("X-Content-Type-Options", "nosniff")
        self.set_header("X-Frame-Options", "DENY")

    def get(self):
        fetch_site = self.request.headers.get("Sec-Fetch-Site")
        if fetch_site and fetch_site not in ("same-origin", "none"):
            self.set_status(403)
            self.finish({"error": "请从本机抓包页查看配对二维码。"})
            return
        desk = self.master.addons.get("keyworddesk")
        if desk is None or not hasattr(desk, "qr"):
            self.set_status(404)
            self.finish({"error": "配对配置仅在完整抓包台可用。"})
            return
        config = desk.config()
        self.write({"qr": config["qr"], "endpoint": config["endpoint"]})


def start_pairing(desk):
    prefix = "/" + secrets.token_hex(24) + "/"
    app = Application([(r"/.*", PairingHandler, dict(desk=desk, prefix=prefix))],
                      log_function=lambda handler: None)
    server = app.listen(PORT, "127.0.0.1", max_body_size=64 * 1024)
    url = ORIGIN + prefix
    try:
        with NamedTemporaryFile("w", dir=desk.state, encoding="utf-8", delete_on_close=False) as page:
            page.write('<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
                       f'<meta http-equiv="refresh" content="0;url={url}"><a href="{url}">打开 iPhone 配对页</a>')
            page.close()
            Path(page.name).replace(desk.page)
    except BaseException:
        server.stop()
        raise
    return server
