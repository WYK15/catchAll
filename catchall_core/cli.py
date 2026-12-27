"""Command line and offline session reader."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sys
import time

from mitmproxy import io, version

from . import Problem, __version__
from .commands import ACTIONS, RULES, configure
from .records import FIELDS, summary
from .query import execute, compare, matches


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


def read(path):
    try:
        with path.open("rb") as stream:
            yield from io.FlowReader(stream).stream()
    except Exception:
        raise Problem("INVALID_SESSION_FILE", "无法读取 .mitm 文件。") from None


def request(state, argv, timeout, body=None):
    if os.name != "posix":
        raise Problem("UNSUPPORTED_CAPABILITY", "当前平台仅支持离线查询。")
    from .control import address, check_directory
    connected = False
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(timeout + 10)
            path = address(state)
            check_directory(path.parent)
            if path.is_symlink():
                raise PermissionError
            client.connect(str(path))
            connected = True
            client.sendall(json.dumps(dict(version=1, args=argv, body=body)).encode() + b"\n")
            with client.makefile("rb") as reply:
                return json.loads(reply.readline())
    except PermissionError:
        raise Problem("PERMISSION_DENIED", "本地查询接口目录或权限异常。") from None
    except TimeoutError:
        raise Problem("SERVICE_TIMEOUT", "控制服务响应超时，请核对结果，勿自动重试写操作。") from None
    except (OSError, ValueError):
        if connected:
            raise Problem("RESULT_UNKNOWN", "连接中断，请核对结果，勿自动重试写操作。") from None
        raise Problem("SERVICE_NOT_RUNNING", "无法连接抓包台，请检查启动状态和 --state-dir。") from None


def run(argv, default_state, *, launcher=False):
    a = parse(argv, launcher=launcher)
    state = (a.state_dir or default_state).expanduser().resolve()
    if a.group == "mcp":
        from .mcp_server import serve
        serve(state, a.capture_dir, a.offline_only)
        return None
    if (a.permission or a.op == "start") and not a.confirm:
        raise Problem("CONFIRM_REQUIRED", "请在获授权后指定 --confirm。")
    if a.op == "start":
        if sys.platform != "darwin" or getattr(sys, "frozen", False):
            raise Problem("UNSUPPORTED_CAPABILITY", "启动抓包台需要 macOS 源码版。")
        if bool(a.traffic_host) != ("traffic" in a.allow):
            raise Problem("INVALID_ARGUMENT", "traffic 权限必须同时指定 --traffic-host。")
        launcher = Path(__file__).resolve().parents[1] / "run1-启动关键词服务.command"
        command = [str(launcher), "--cli", "--state-dir", str(state)]
        if not a.browser:
            command.append("--no-browser")
        if a.endpoint:
            command.append("--endpoint=" + a.endpoint)
        for permission in a.allow:
            command.append("--allow=" + permission)
        for host in a.traffic_host:
            if not re.fullmatch(r"[a-zA-Z0-9._-]{1,253}", host):
                raise Problem("INVALID_ARGUMENT", "请填写完整主机名。")
            command.append("--traffic-host=" + host.lower())
        try:
            os.execv(launcher, command)
        except OSError:
            raise Problem("START_FAILED", "无法执行启动脚本。") from None
    if a.op == "doctor":
        data = dict(python=sys.version.split()[0], mitmproxy=version.VERSION,
                    node=bool(shutil.which("node")), uv=bool(shutil.which("uv")), offline=True)
        try:
            data["running"] = request(state, ["status"], 0)["ok"]
        except Problem:
            data["running"] = False
    elif a.op == "compare":
        def filtered(path):
            return [row for row in map(summary, read(path)) if matches(row, a)]
        data = compare(filtered(a.before), filtered(a.second), a)
    elif a.file:
        data = execute(read(a.file), a)
    else:
        body = None
        if a.op == "edit":
            body = sys.stdin.buffer.read(8193)
            if len(body) > 8192:
                raise Problem("INVALID_ARGUMENT", "请求正文不能超过 8192 字节。")
            body = body.decode("utf-8")
        reply = request(state, argv, 110 if a.op == "save" else a.timeout, body)
        if a.op == "stop" and reply["ok"]:
            from .control import address
            for _ in range(100):
                if not address(state).exists():
                    break
                time.sleep(.05)
            else:
                raise Problem("SERVICE_TIMEOUT", "已请求停止，未确认退出。")
        return reply
    return dict(ok=True, data=data)


def main(argv, default_state):
    try:
        reply = run(argv, default_state, launcher=True)
        if reply is None:
            return 0
    except Problem as e:
        reply = dict(ok=False, error=dict(code=e.code, message=str(e)))
    except (ValueError, OverflowError, TypeError, AttributeError, KeyError):
        reply = dict(ok=False, error=dict(code="INVALID_DATA", message="数据或参数格式异常。"))
    output = sys.stderr if argv[:2] == ["mcp", "serve"] else sys.stdout
    # Pipes on Windows may default to a local code page. Always emit UTF-8 JSON.
    output.buffer.write(json.dumps(reply, ensure_ascii=False).encode("utf-8", "replace") + b"\n")
    return 0 if reply["ok"] else 1
