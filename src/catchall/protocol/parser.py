import argparse
import re
import time
from datetime import datetime
from pathlib import Path

from catchall import Problem, __version__
from catchall.analysis.records import FIELDS

from .commands import ACTIONS, RULES, configure


class Parser(argparse.ArgumentParser):
    def __init__(self, **kwargs):
        super().__init__(allow_abbrev=False, **kwargs)

    def error(self, message):
        raise Problem("INVALID_ARGUMENT", message)


def moment(value):
    m = re.fullmatch(r"(\d+)([smhd])", value)
    if m:
        return time.time() - int(m[1]) * dict(s=1, m=60, h=3600, d=86400)[m[2]]
    return datetime.fromisoformat(value).timestamp()


def select(value):
    fields = []
    for name in value.split(","):
        fields.extend([k for k in FIELDS if k.startswith(name + ".")] or [name])
    if not set(fields) <= {*FIELDS, "url", "timing"}:
        raise ValueError
    return list(dict.fromkeys(fields))


def parse(argv, *, launcher=False):
    parser = Parser(prog="catchall", description="分析抓包文件并按授权控制本地抓包台，输出 JSON")
    groups = parser.add_subparsers(dest="group", required=True)
    if launcher:
        parser.add_argument("--version", action="version", version=f"catchall {__version__}")
        mcp = groups.add_parser("mcp", help="启动只读 MCP 服务")
        serve = mcp.add_subparsers(dest="op", required=True).add_parser("serve")
        serve.add_argument("--state-dir", type=Path, help="实时抓包台的状态目录")
        serve.add_argument("--capture-dir", type=Path, help="允许读取的 .mitm 文件目录")
        serve.add_argument("--offline-only", action="store_true", help="禁用实时查询，需指定 --capture-dir")
        serve.set_defaults(file=None, timeout=0, permission=None)
    for group, actions in {
        "doctor": "", "status": "", "start": "", "stop": "",
        "capture": "mark status pause resume clear",
        **{group: ACTIONS for group in RULES}, "block": ACTIONS + " mode",
        "flows": "list get search wait pending edit resume replay", "connections": "list get",
        "session": "info compare save", "analyze": "summary hosts endpoints errors slow duplicates",
    }.items():
        parent = groups.add_parser(group)
        sub = parent.add_subparsers(dest="op", required=True) if actions else None
        for action in actions.split() or [group]:
            p = sub.add_parser(action) if sub else parent
            p.set_defaults(op=action, file=None, after=None, timeout=0)
            p.add_argument("--json", action="store_true", help="默认输出 JSON")
            p.add_argument("--state-dir", type=Path, help="与启动时的状态目录一致")
            if configure(p, group, action) or action in ("status", "doctor", "mark"):
                continue
            if action == "info":
                p.add_argument("file", type=Path)
            elif action == "compare":
                p.add_argument("before", type=Path)
                p.add_argument("second", type=Path)
            elif action not in ("wait", "save"):
                p.add_argument("--file", type=Path, help="离线读取 .mitm")
            if action == "get":
                p.add_argument("id")
                p.add_argument("--include", type=select, default=[], help="request,response,timing 或 request.body 等")
                p.add_argument("--max-bytes", type=int, default=8192)
                continue
            if action not in ("info", "compare"):
                p.add_argument("--after", help="实时抓包标记")
            p.add_argument("--host")
            p.add_argument("--path")
            p.add_argument("--method")
            p.add_argument("--status", type=int)
            p.add_argument("--type", choices=["http", "tls", "quic", "tcp", "udp", "dns"])
            p.add_argument("--since", type=moment, help="例如 5m 或 ISO 8601")
            p.add_argument("--until", type=moment)
            p.add_argument("--pending", action="store_true", default=action == "pending")
            p.add_argument("--error", action="store_true")
            p.add_argument("--min-duration", type=int, help="毫秒")
            if action == "wait":
                p.add_argument("--timeout", type=int, default=60)
                p.add_argument("--until-state", choices=["seen", "complete"], default="complete")
                continue
            if action in ("summary", "info", "save"):
                continue
            p.add_argument("--limit", type=int, default=20)
            p.add_argument("--cursor", type=int, default=0)
            p.set_defaults(fields=None)
            if action in ("list", "pending"):
                p.add_argument("--fields", type=lambda x: x.split(","))
            if action == "search":
                p.add_argument("term")
                p.add_argument("--in", dest="scope", type=select, default=["url", *FIELDS])
    a = parser.parse_args(argv)
    if (not 1 <= getattr(a, "limit", 1) <= 200 or not 0 <= getattr(a, "cursor", 0) <= 10**9
            or not 1 <= getattr(a, "max_bytes", 1) <= 65536 or "url" in getattr(a, "include", [])
            or "timing" in getattr(a, "scope", []) or (a.file and a.after) or not 0 <= a.timeout <= 600 or not getattr(a, "term", "ok")):
        raise Problem("INVALID_ARGUMENT", "检查分页、字段、正文上限或超时参数，离线文件不能使用实时标记。")
    return a
