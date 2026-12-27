"""Run the official MCP client against the same executable that users configure."""
import argparse
import asyncio
import os
from contextlib import asynccontextmanager
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from urllib.request import urlopen

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mitmproxy import io
from mitmproxy.test import tflow

LAUNCHER = Path(__file__).resolve().parents[2] / "catchall"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("cli", type=Path, nargs="?", default=LAUNCHER)
parser.add_argument("--offline-only", action="store_true")
options = parser.parse_args()
CLI = options.cli.resolve()
SHARED = {"list_flows", "get_flow", "search_flows", "list_connections", "analyze"}
LIVE = {"status", "capture_mark", "wait_for_flow"}
FILES = {"session_info", "compare_sessions"}


@asynccontextmanager
async def connect(tmp, *, live=True, files=True):
    args = ["mcp", "serve", "--state-dir", str(tmp / "state")]
    if files:
        args += ["--capture-dir", str(tmp / "samples")]
    if not live:
        args += ["--offline-only"]
    params = StdioServerParameters(command=str(CLI), args=args, cwd=str(tmp))
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        hello = await session.initialize()
        assert hello.serverInfo.name == "catchall"
        assert hello.serverInfo.version == subprocess.check_output(
            [CLI, "--version"], text=True, timeout=15).strip().split()[-1]
        tools = (await session.list_tools()).tools
        expected = SHARED | (LIVE if live else set()) | (FILES if files else set())
        assert {t.name for t in tools} == {"catchall_" + n for n in expected}
        assert all(t.annotations.readOnlyHint and not t.inputSchema["additionalProperties"] for t in tools)

        async def call(tool, code=None, **kwargs):
            response = await session.call_tool("catchall_" + tool, kwargs)
            reply = response.structuredContent
            assert reply == json.loads(response.content[0].text), response
            assert "hidden-value" not in response.content[0].text
            assert response.isError == bool(code) and reply["ok"] != bool(code), reply
            if code:
                assert reply["error"]["code"] == code, reply
            else:
                return reply["data"]
        yield call


def cli(tmp, *args):
    return json.loads(subprocess.check_output([CLI, *args, "--state-dir", tmp / "state"],
                                              cwd=tmp / "samples", timeout=15))["data"]


async def offline(tmp):
    root = tmp / "samples"
    root.mkdir()
    a = tflow.tflow(resp=True)
    a.request.url = "https://demo.test/items?token=hidden-value"
    a.response.content = '{"password":"hidden-value","name":"blue 蓝色"}'.encode()
    b = a.copy()
    b.response.status_code = 503
    connection = tflow.ttcpflow()
    connection.metadata["catchall_bytes"] = 72
    for name, flows in [("a.mitm", [a]), ("b.mitm", [a, b, connection])]:
        with (root / name).open("wb") as out:
            writer = io.FlowWriter(out)
            for flow in flows:
                writer.add(flow)
    invalid_files = ["bad.mitm", "missing.mitm"]
    if os.name != "nt":  # Windows symlink creation may require extra privileges.
        (root / "alias.mitm").symlink_to(root / "a.mitm")
        invalid_files.append("alias.mitm")
    (root / "bad.mitm").write_bytes(b"broken")
    sample = root / "测试 会话.mitm"
    shutil.copyfile(root / "b.mitm", sample)
    original = sample.read_bytes()
    info = cli(tmp, "session", "info", sample.name)
    assert info["total"] == 3 and info["errors"] == 1 and info["types"] == {"http": 2, "tls": 1}, info
    errors = cli(tmp, "analyze", "errors", "--file", sample.name)
    assert [item["id"] for item in errors["items"]] == [b.id]
    for invalid in ("bad.mitm", "missing.mitm"):
        proc = subprocess.run([CLI, "session", "info", invalid], cwd=root,
                              capture_output=True, timeout=30, env=dict(os.environ, PYTHONIOENCODING="cp1252"))
        assert proc.returncode == 1 and not proc.stderr, proc
        assert json.loads(proc.stdout)["error"]["code"] == "INVALID_SESSION_FILE"
    async with connect(tmp, live=False) as call:
        assert await call("session_info", file=sample.name) == info
        hits = await call("search_flows", file=sample.name, term="蓝色", scope=["response.body"])
        assert [item["id"] for item in hits["items"]] == [a.id, b.id]
        assert all("[redacted]" in item["snippet"] for item in hits["items"])
        await call("status", "UNSUPPORTED_CAPABILITY")
        await call("list_flows", "INVALID_ARGUMENT")
        await call("get_flow", "INVALID_ARGUMENT", file="a.mitm", id=a.id, state_dir="other")
        for name in ("../a.mitm", str(root / "a.mitm"), "nested/x.mitm", "x.txt"):
            await call("session_info", "INVALID_ARGUMENT", file=name)
        for name in invalid_files:
            await call("session_info", "INVALID_SESSION_FILE", file=name)
        file = "b.mitm"
        assert await call("session_info", file=file) == cli(tmp, "session", "info", file)
        assert await call("list_flows", file=file, limit=1) == cli(tmp, "flows", "list", "--file", file, "--limit", "1")
        assert (await call("list_flows", file=file, cursor=1))["items"][0]["id"] == b.id
        assert await call("get_flow", file=file, id=a.id, include=["request.query", "response.body"]) == cli(
            tmp, "flows", "get", a.id, "--file", file, "--include", "request.query,response.body")
        await call("get_flow", "CONTENT_ENCRYPTED", file=file, id=connection.id, include=["response"])
        assert await call("search_flows", file=file, term="blue", scope=["response.body"]) == cli(
            tmp, "flows", "search", "blue", "--in", "response.body", "--file", file)
        assert not (await call("search_flows", file=file, term="--help"))["items"]
        assert await call("list_connections", file=file) == cli(tmp, "connections", "list", "--file", file)
        for mode in ("summary", "hosts", "endpoints", "duplicates", "errors", "slow"):
            assert await call("analyze", file=file, mode=mode) == cli(tmp, "analyze", mode, "--file", file)
        assert await call("compare_sessions", before="a.mitm", after=file) == cli(
            tmp, "session", "compare", "a.mitm", file)
    assert sample.read_bytes() == original
    if options.offline_only:
        return
    async with connect(tmp, files=False) as call:
        await call("list_flows", "INVALID_ARGUMENT", file="a.mitm")
        await call("status", "SERVICE_NOT_RUNNING")


async def live(tmp):
    with subprocess.Popen([CLI, "start", "--confirm", "--endpoint", "127.0.0.1",
                           "--state-dir", tmp / "state", "--allow", "capture", "--allow", "stop"], stdout=subprocess.PIPE) as desk:
        try:
            deadline = time.monotonic() + 60
            while not (tmp / "state" / "关键词配置.html").exists():
                assert desk.poll() is None and time.monotonic() < deadline
                await asyncio.sleep(.1)
            async with connect(tmp) as call:
                assert await call("status") == cli(tmp, "status")
                await call("pause", "UNSUPPORTED_CAPABILITY")
                await call("list_flows", "INVALID_ARGUMENT", confirm=True)
                await call("list_flows", "INVALID_ARGUMENT", file="a.mitm", after="stale")
                marker = await call("capture_mark")
                assert marker == cli(tmp, "capture", "mark")
                wait = asyncio.create_task(call("wait_for_flow", after=marker["mark"], path="/echo", timeout=6))
                await asyncio.sleep(.3)
                assert (await call("status"))["recording"] and not wait.done()
                with urlopen("http://127.0.0.1:18766/echo", timeout=4) as response:
                    assert response.status == 200
                row = await wait
                assert row == cli(tmp, "flows", "get", row["id"])
                assert await call("get_flow", id=row["id"]) == row
                assert await call("list_flows", after=marker["mark"]) == cli(
                    tmp, "flows", "list", "--after", marker["mark"])
                await call("wait_for_flow", "WAIT_TIMEOUT", path="/absent", timeout=0)
                assert (await call("session_info", file="a.mitm"))["total"] == 1
            assert cli(tmp, "status")["recording"]
        finally:
            try:
                session = cli(tmp, "status")["session_id"]
                cli(tmp, "stop", "--session", session, "--confirm")
                assert desk.wait(timeout=30) == 0
            finally:
                if desk.poll() is None:
                    desk.kill()


async def main():
    with tempfile.TemporaryDirectory() as directory:
        global CLI
        if CLI != LAUNCHER:
            isolated = Path(directory) / "独立 CLI"
            isolated.mkdir()
            CLI = Path(shutil.copy2(CLI, isolated))
        await offline(Path(directory))
        if options.offline_only:
            print("PASS: MCP stdio, 7 offline tools, source restrictions, CLI parity, redaction")
            return
        await live(Path(directory))
    print("PASS: MCP stdio, 10 tools, source restrictions, CLI parity, redaction, concurrent waits")


if __name__ == "__main__":
    asyncio.run(main())
