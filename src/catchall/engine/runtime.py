"""WireGuard capture desk, using mitmweb for flow inspection and editing."""
import asyncio
import ipaddress
import json
import logging
import os
import re
import signal
import sys
import webbrowser

from mitmproxy import options
from mitmproxy.tools.web.master import WebMaster

from catchall.config import DEMO, DEMO_BREAKPOINT, PREVIEW_PORT, VPN_PORT, WEB_PORT
from catchall.platforms.state import instance_lock
from catchall.web.certificates import CertificateQR
from catchall.web.routes import install_routes

from .capture import CaptureDesk, KeywordDesk
from .connections import ConnectionLog
from .wireguard import host_routes, lan_ip


class DeskMaster(WebMaster):
    """Publish readiness only after listeners and addon startup have finished."""

    async def running(self):
        await super().running()
        if not self.control.server and (self.machine or self.control.permissions):
            raise OSError("本机控制服务不可用。")
        self.desk.write_pairing_page(self.web_url)
        if self.machine:
            print(json.dumps(dict(ok=True, data=dict(running=True, permissions=self.permissions))), flush=True)
        else:
            if isinstance(self.desk, KeywordDesk):
                mode = "完整抓包台"
            else:
                scope = "全部 IPv4" if not self.desk.hosts else (
                    "仅演示地址" if self.desk.hosts == [DEMO] else "演示地址和指定目标")
                mode = f"独立抓包台（{scope}）"
            if isinstance(self.desk, KeywordDesk):
                print(f"{mode}已启动。抓包页：{self.web_url}\n配对页：{self.desk.page}\n按 Control-C 停止。", flush=True)
            else:
                print(f"{mode}已启动。配对页：{self.desk.page}\n按 Control-C 停止。", flush=True)
        if self.desk.open_browser:
            if sys.platform == "linux" and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
                logging.warning("未检测到图形环境，请在本机桌面打开抓包页面。")
                return
            target = self.web_url if isinstance(self.desk, KeywordDesk) else self.desk.page.as_uri()
            try:
                if not webbrowser.open(target):
                    logging.warning("请手动打开抓包页面。")
            except (OSError, webbrowser.Error):
                logging.warning("浏览器未能启动，请手动打开抓包页面。")


async def run(args, state, *, machine):
    os.umask(0o077)
    with instance_lock(state):
        if not args.standalone or args.all:
            hosts, routes = [], ["0.0.0.0/0"]
        else:
            hosts, addresses = host_routes(args.host)
            routes = [ip + "/32" for ip in addresses]
        endpoint = str(ipaddress.IPv4Address(args.endpoint or lan_ip()))
        desk_class = KeywordDesk if not args.standalone else CaptureDesk
        desk = desk_class(state, hosts, routes, endpoint, args.browser)
        desk.page.unlink(missing_ok=True)
        opts = options.Options(confdir=str(state))
        master = DeskMaster(opts, with_termlog=False)
        master.desk = desk
        master.machine = machine
        master.permissions = args.allow
        intercept = DEMO_BREAKPOINT if args.all else r"~q & ~m POST & ~u /echo$"
        if not args.standalone:
            intercept = desk.restore_breakpoints()
            master.app.add_handlers(r".*", [(r"/cert-qr\.png", CertificateQR)])
            desk.connections = ConnectionLog(master)
            install_routes(master, desk.connections)
            master.addons.add(desk.connections)
        from catchall.control.server import Control
        master.control = Control(state, master, desk, args.allow, args.traffic_host)
        master.addons.add(master.control)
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
        if os.name == "nt":
            def shutdown(*_):
                loop.call_soon_threadsafe(master.shutdown)

            previous = {sig: signal.signal(sig, shutdown) for sig in (signal.SIGINT, signal.SIGBREAK)}
            try:
                await master.run()
            finally:
                for sig, handler in previous.items():
                    signal.signal(sig, handler)
        else:
            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                loop.add_signal_handler(sig, master.shutdown)
            await master.run()
