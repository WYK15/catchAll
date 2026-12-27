"""Local permission-scoped control socket, owned by the running desk."""
import asyncio
import hashlib
import json
import logging
import os
from pathlib import Path
import secrets
import time

from . import Problem
from .actions import audit, perform
from .commands import RULES
from .cli import parse
from .query import execute, overview
from .records import summary


def address(state):
    # macOS limits sockaddr_un.sun_path to 104 bytes, even for long state directories.
    key = hashlib.sha256(os.fsencode(state)).hexdigest()[:24]
    return Path("/tmp") / f"catchall-{os.getuid()}-{key}" / "control.sock"


def check_directory(directory):
    stat = directory.lstat()
    if directory.is_symlink() or stat.st_uid != os.getuid() or stat.st_mode & 0o077:
        raise PermissionError


class Control:
    def __init__(self, state, master, desk, permissions, hosts):
        self.state = state
        self.master = master
        self.desk = desk
        self.permissions = set(permissions)
        self.traffic_hosts = set(hosts)
        self.instance = secrets.token_hex(12)
        view = master.view
        self.path = address(state)
        self.view = view
        self.log = getattr(desk, "connections", None)
        self.server = None
        self.reset()
        view.sig_store_refresh.connect(self.reset)
        view.sig_store_remove.connect(self.reset)

    def reset(self, flow=None):
        self.session = secrets.token_hex(12)

    async def running(self):
        directory = self.path.parent
        try:
            directory.mkdir(mode=0o700, exist_ok=True)
            check_directory(directory)
            self.server = await asyncio.start_unix_server(self.handle, path=self.path)
            if self.permissions:
                audit(self, "start", sorted(self.permissions))
        except (OSError, Problem):
            if self.permissions:
                self.master.shutdown()
                raise
            logging.warning("catchAll 本地查询接口不可用，网页仍可使用。")

    def done(self):
        if self.server:
            self.server.close()
            self.path.unlink(missing_ok=True)
            try:
                self.path.parent.rmdir()
            except OSError:
                pass

    def offset(self, mark):
        if not mark:
            return 0
        key, _, value = mark.partition(":")
        if key != self.session or not value.isdecimal() or int(value) > self.view.store_count():
            raise Problem("MARK_EXPIRED", "标记已失效，请重新标记。")
        return int(value)

    async def dispatch(self, a, reader, body):
        if a.file or a.op in ("compare", "doctor", "start"):
            raise Problem("UNSUPPORTED_CAPABILITY", "离线命令仅可在客户端运行。")
        if a.permission or a.group in RULES:
            return perform(self, a, body)
        if a.op == "mark":
            return dict(session_id=self.session, mark=f"{self.session}:{self.view.store_count()}")
        if a.op == "status":
            session = self.session
            flows = self.view.resolve("@all")
            counts = await asyncio.to_thread(lambda: overview(list(map(summary, flows))))
            return dict(running=True, mode="full" if self.log else "standalone",
                        recording=self.log.recording() if self.log else True,
                        session_id=session, counts=counts,
                        connection_summaries=bool(self.log), permissions=sorted(self.permissions),
                        traffic_hosts=sorted(self.traffic_hosts))
        deadline = time.monotonic() + a.timeout
        while True:
            if reader.at_eof():
                raise ConnectionAbortedError
            offset = self.offset(a.after)
            flows = self.view.resolve("@all")[offset:]
            # Keep expensive body processing and aggregation off the proxy event loop.
            result = await asyncio.to_thread(execute, flows, a)
            self.offset(a.after)
            if result is not None:
                return result
            if time.monotonic() >= deadline:
                raise Problem("WAIT_TIMEOUT", "未观察到符合条件的记录。")
            await asyncio.sleep(0.2)

    async def handle(self, reader, writer):
        try:
            try:
                req = json.loads(await asyncio.wait_for(reader.readline(), 5))
                if req["version"] != 1 or not isinstance(req["args"], list) or not all(
                        isinstance(x, str) and not x.startswith("-h") and x != "--help" for x in req["args"]):
                    raise Problem("INVALID_ARGUMENT", "不支持的命令。")
                opts = parse(req["args"])
                data = await self.dispatch(opts, reader, req.get("body"))
                reply = dict(ok=True, data=data)
            except Problem as e:
                reply = dict(ok=False, error=dict(code=e.code, message=str(e)))
            except Exception:
                reply = dict(ok=False, error=dict(code="INVALID_DATA", message="未能确认结果，请检查实际状态。"))
            writer.write(json.dumps(reply).encode() + b"\n")
            await writer.drain()
            if reply["ok"] and opts.op == "stop":
                self.master.shutdown()
        except ConnectionError:
            pass
        finally:
            writer.close()
