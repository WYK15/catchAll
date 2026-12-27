import json
import shutil
import platform
import os
from importlib.util import find_spec
import sys

from mitmproxy import version

from catchall import Problem
from catchall.control.client import request, wait_for_stop
from catchall.operations import query
from catchall.protocol.parser import parse


def run(argv, default_state, *, launcher=False):
    a = parse(argv, launcher=launcher)
    state = (a.state_dir or default_state).expanduser().resolve()
    if a.group == "mcp":
        from catchall.mcp.server import serve
        serve(state, a.capture_dir, a.offline_only)
        return None
    if (a.permission or a.op == "start") and not a.confirm:
        raise Problem("CONFIRM_REQUIRED", "请在获授权后指定 --confirm。")
    if a.op == "start":
        from .launch import launch
        launch(a, state, machine=True)
        return None
    if a.op == "doctor":
        from catchall.web.resources import ROOT
        data = dict(platform=sys.platform, architecture=platform.machine(),
                    packaged=bool(getattr(sys, "frozen", False)),
                    transport="named-pipe" if os.name == "nt" else "unix",
                    engine=find_spec("mitmproxy_rs") is not None,
                    resources=all(ROOT.joinpath(name).is_file() for name in
                                  ("templates/pairing.html", "templates/standalone.html", "static/js/app.js")),
                    state_exists=state.is_dir(),
                    python=sys.version.split()[0], mitmproxy=version.VERSION,
                    node=bool(shutil.which("node")), uv=bool(shutil.which("uv")), offline=True)
        try:
            data["running"] = request(state, ["status"], 0)["ok"]
        except Problem:
            data["running"] = False
    elif a.file or a.op == "compare" or not a.permission:
        return query(a, argv, state)
    else:
        body = None
        if a.op == "edit":
            body = sys.stdin.buffer.read(8193)
            if len(body) > 8192:
                raise Problem("INVALID_ARGUMENT", "请求正文不能超过 8192 字节。")
            body = body.decode("utf-8")
        reply = request(state, argv, 110 if a.op == "save" else a.timeout, body)
        if a.op == "stop" and reply["ok"]:
            wait_for_stop(state)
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
