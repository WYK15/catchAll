"""macOS WireGuard capture desk, using mitmweb for flow inspection and editing."""
import argparse
import asyncio
import fcntl
import ipaddress
import logging
import os
import re
import signal
import sys
from pathlib import Path

from mitmproxy import options
from mitmproxy.tools.web.master import WebMaster

from catchall import DEFAULT_STATE
from catchall.config import DEMO, DEMO_BREAKPOINT, PREVIEW_PORT, VPN_PORT, WEB_PORT
from catchall.web.certificates import CertificateQR
from catchall.web.routes import install_routes

from .capture import CaptureDesk, KeywordDesk
from .connections import ConnectionLog
from .wireguard import host_routes, lan_ip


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
            install_routes(master, desk.connections)
            master.addons.add(desk.connections)
        from catchall.control.server import Control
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
    parser = argparse.ArgumentParser(description="Mac 抓包台")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--host", action="append", default=[], help="调试服务的域名或 IPv4，可重复指定")
    scope.add_argument("--all", action="store_true", help="让所有 IPv4 目标走 VPN，并取消域名过滤")
    parser.add_argument("--endpoint", help="iPhone 可访问的 Mac 局域网 IPv4")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--no-browser", action="store_true")
    from catchall.protocol.commands import PERMISSIONS
    parser.add_argument("--allow", choices=PERMISSIONS, action="append", default=[])
    parser.add_argument("--traffic-host", action="append", default=[])
    parser.add_argument("--keyword-control", action="store_true", help=argparse.SUPPRESS)
    logging.basicConfig(level=logging.WARNING)
    try:
        asyncio.run(run(parser.parse_args()))
    except (OSError, ValueError) as error:
        sys.exit(f"启动失败：{error}")
