"""Shared foreground launch for start.command and catchall start."""
import asyncio
import logging
import re
import sys

from catchall import DEFAULT_STATE, Problem
from catchall.protocol.parser import parse


def launch(args, state, *, machine):
    if sys.platform != "darwin" or getattr(sys, "frozen", False):
        raise Problem("UNSUPPORTED_CAPABILITY", "启动抓包台需要 macOS 源码版。")
    if (args.host or args.all) and not args.standalone:
        raise Problem("INVALID_ARGUMENT", "请在独立模式 --standalone 下使用 --host 或 --all。")
    if bool(args.traffic_host) != ("traffic" in args.allow):
        raise Problem("INVALID_ARGUMENT", "traffic 权限必须同时指定 --traffic-host。")
    if any(not re.fullmatch(r"[a-zA-Z0-9._-]{1,253}", h) for h in args.traffic_host):
        raise Problem("INVALID_ARGUMENT", "请填写完整主机名。")
    args.traffic_host = [h.lower() for h in args.traffic_host]
    from catchall.engine.runtime import run

    logging.basicConfig(level=logging.WARNING)
    try:
        asyncio.run(run(args, state, machine=machine))
    except (OSError, ValueError, SystemExit) as error:
        message = "抓包台启动或运行失败，请检查端口和配置。" if machine else f"启动失败：{error}"
        raise Problem("START_FAILED", message) from None


def desktop():
    try:
        args = parse(["start", *sys.argv[1:]], launcher=True)
        if args.browser is None:
            args.browser = True
        launch(args, (args.state_dir or DEFAULT_STATE).expanduser().resolve(), machine=False)
    except Problem as error:
        sys.exit(str(error))


if __name__ == "__main__":
    desktop()
