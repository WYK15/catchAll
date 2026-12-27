# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["mitmproxy==12.3.1"]
# ///
"""Black-box test of the shipped CLI using synthetic flows and an isolated loopback desk."""
import gzip
import json
import socket
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.request import urlopen

from mitmproxy import io
from mitmproxy.test import tflow

ROOT = Path(__file__).resolve().parents[1]


def call(*args, error=None):
    p = subprocess.run([ROOT / "catchall", *args, "--json", "--state-dir", tmp],
                       cwd=tmp, text=True, capture_output=True, timeout=20)
    assert "never-print" not in p.stdout, p.stdout
    result = json.loads(p.stdout)
    if error:
        assert p.returncode and result["error"]["code"] == error, result
    else:
        assert p.returncode == 0 and result["ok"], (result, p.stderr)
        return result["data"]


def offline():
    a = tflow.tflow(resp=True)
    a.response.timestamp_end = a.request.timestamp_start + 0.25
    a.request.url = "https://demo.test/items?token=never-print&page=2"
    a.request.headers["cookie"] = "never-print"
    a.request.content = b'{"password":"never-print","q":"blue"}'
    a.response.content = b'{"items":[{"secret":"never-print","name":"blue"}]}'
    a.response.raw_content = gzip.compress(a.response.content)
    a.response.headers["content-encoding"] = "gzip"
    b = a.copy()
    b.response.status_code = 503
    b.response.timestamp_end = b.request.timestamp_start + 2
    c = tflow.ttcpflow()
    c.metadata["catchall_bytes"] = 123
    c.comment = "HTTPS 透传 · demo.test"
    for path, flows in [("one.mitm", [a]), ("two.mitm", [a, b, c])]:
        with (Path(tmp) / path).open("wb") as stream:
            writer = io.FlowWriter(stream)
            for f in flows:
                writer.add(f)
    with (Path(tmp) / "large.mitm").open("wb") as stream:
        writer = io.FlowWriter(stream)
        big = a.copy()
        big.request.content = b"x" * (1024 * 1024 + 1)
        for _ in range(32):
            writer.add(big)
    assert call("session", "info", "large.mitm")["total"] == 32
    assert call("flows", "get", big.id, "--file", "large.mitm",
                "--include", "request.body")["unavailable"]["request.body"] == "BODY_UNAVAILABLE"
    file = ["--file", "two.mitm"]
    assert call("session", "info", "two.mitm")["total"] == 3
    assert call("flows", "list", *file, "--limit", "1")["next_cursor"] == 1
    assert call("flows", "list", *file, "--cursor", "1", "--fields", "id")["items"][0] == {"id": b.id}
    detail = call("flows", "get", a.id, *file, "--include", "request,response,timing")
    assert detail["request.query"]["page"] == "2" and detail["timing"]["duration_ms"] == 250
    assert call("flows", "list", *file, "--method", "DELETE")["items"] == []
    assert call("flows", "get", a.id, *file, "--include", "response.body", "--max-bytes", "5")["truncated"]
    assert call("flows", "search", "blue", *file, "--in", "response.body")["items"][0]["id"] == a.id
    assert not call("flows", "search", "never-print", *file)["items"]
    assert call("connections", "list", *file)["items"][0]["bytes"] == 123
    call("flows", "get", c.id, *file, "--include", "response", error="CONTENT_ENCRYPTED")
    call("flows", "get", "unknown", *file, error="FLOW_NOT_FOUND")
    assert call("analyze", "errors", *file)["items"][0]["id"] == b.id
    assert call("analyze", "slow", *file)["items"][0]["id"] == b.id
    assert call("analyze", "hosts", *file)["items"]
    assert call("analyze", "duplicates", *file)["items"][0]["count"] == 2
    assert call("session", "compare", "one.mitm", "two.mitm")["items"][0]["change"] == "changed"
    (Path(tmp) / "bad.mitm").write_bytes(b"invalid")
    call("session", "info", "bad.mitm", error="INVALID_SESSION_FILE")
    call("flows", "list", "--limit", "0", error="INVALID_ARGUMENT")


def live():
    call("status", error="SERVICE_NOT_RUNNING")
    with subprocess.Popen([ROOT / "start.command", "--no-browser", "--state-dir", ".",
                           "--endpoint", "127.0.0.1"], cwd=tmp) as service:
        try:
            deadline = time.monotonic() + 60
            while not (Path(tmp) / "关键词配置.html").exists():
                assert service.poll() is None and time.monotonic() < deadline
                time.sleep(.1)
            initial = call("status")
            assert initial["mode"] == "full"
            call("start", "--endpoint", "127.0.0.1", "--confirm", error="START_FAILED")
            assert call("status")["session_id"] == initial["session_id"]
            call("capture", "pause", "--confirm", error="PERMISSION_DENIED")
            mark = call("capture", "mark")["mark"]
            with subprocess.Popen([ROOT / "catchall", "flows", "wait", "--after", mark, "--path",
                                   "/echo", "--timeout", "5", "--state-dir", tmp],
                                  stdout=subprocess.PIPE) as wait:
                time.sleep(1)
                with urlopen("http://127.0.0.1:18766/echo", timeout=5) as response:
                    assert response.status == 200
                flow = json.loads(wait.communicate(timeout=10)[0])["data"]
                assert flow["complete"] and flow["status"] == 200
            assert call("flows", "get", flow["id"])["path"] == "/echo"
            assert call("analyze", "endpoints", "--after", mark)["items"][0]["count"] == 1
            new = call("capture", "mark")["mark"]
            call("flows", "wait", "--after", new, "--timeout", "0", error="WAIT_TIMEOUT")
            call("flows", "list", "--after", "old:0", error="MARK_EXPIRED")
        finally:
            service.terminate()
            service.wait(timeout=12)
    call("status", error="SERVICE_NOT_RUNNING")


def standalone():
    with subprocess.Popen([ROOT / "start.command", "--standalone", "--no-browser", "--state-dir", ".",
                           "--endpoint", "127.0.0.1"], cwd=tmp) as service:
        try:
            deadline = time.monotonic() + 60
            while not (Path(tmp) / "连接设备.html").exists():
                assert service.poll() is None and time.monotonic() < deadline
                time.sleep(.1)
            status = call("status")
            assert status["mode"] == "standalone" and not status["connection_summaries"]
            assert call("doctor")["running"]
        finally:
            service.terminate()
            service.wait(timeout=12)


with tempfile.TemporaryDirectory() as tmp:
    offline()
    call("start", "--host", "demo.test", "--confirm", error="INVALID_ARGUMENT")
    with socket.socket() as occupied:
        occupied.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        occupied.bind(("127.0.0.1", 18767))
        occupied.listen()
        call("start", "--confirm", "--endpoint", "127.0.0.1", error="START_FAILED")
        assert not (Path(tmp) / "关键词配置.html").exists()
        call("status", error="SERVICE_NOT_RUNNING")
    live()
    standalone()
print("PASS: CLI offline, privacy, search, analytics, compare, live mark/wait, shutdown")
