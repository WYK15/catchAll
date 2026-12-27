"""Exercise authorized writes using only a temporary state and the built-in local demo."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import tempfile
from urllib.request import urlopen

CLI = Path(__file__).resolve().parents[2] / "catchall"
DEMO = "192.0.2.1"
URL = "http://127.0.0.1:18766/echo"


def call(*args, error=None, body=None):
    p = subprocess.run([CLI, *args, "--state-dir", tmp], input=body, text=True,
                       capture_output=True, timeout=15)
    reply = json.loads(p.stdout)
    if error:
        assert p.returncode and reply["error"]["code"] == error, (args, reply)
    else:
        assert not p.returncode and reply["ok"], (args, reply)
        return reply["data"]


def write(*args, **kw):
    return call(*args, "--confirm", **kw)


def service(*permissions):
    command = [CLI, "start", "--confirm", "--state-dir", tmp, "--endpoint", "127.0.0.1"]
    for item in permissions:
        command.extend(["--allow", item])
    if "traffic" in permissions:
        command.extend(["--traffic-host", DEMO])
    return subprocess.Popen(command, stdout=subprocess.PIPE, text=True)


def rules():
    for group in ("ssl", "block", "breakpoints"):
        def change(op, *args):
            return write(group, op, "--version", current["version"], *args)
        current = call(group, "list")
        old = current["version"]
        before = len(current["rules"])
        current = change("add", "--host", "demo.test")
        assert len(current["rules"]) == before + 1
        write(group, "disable", "--version", old, error="VERSION_CONFLICT")
        index = ["--index", str(before+1)]
        current = change("disable", *index)
        assert not current["rules"][-1]["enabled"]
        current = change("update", *index, "--port", "8080")
        assert current["rules"][-1]["port"] == "8080"
        current = change("enable", *index)
        assert current["rules"][-1]["enabled"]
        if group == "block":
            current = change("mode", "403")
            assert current["mode"] == "403"
        current = change("remove", *index)
        assert len(current["rules"]) == before
    return current["version"]


def send():
    with urlopen(URL, b"message=before", timeout=15) as r:
        return json.load(r)["body"]


def traffic(session):
    with ThreadPoolExecutor() as pool:
        pending = pool.submit(send)
        flow = call("flows", "wait", "--pending", "--until-state", "seen", "--timeout", "4")
        assert flow["host"] == DEMO, flow
        write("capture", "clear", "--session", session, error="FLOW_STATE")
        target = [flow["id"], "--host", DEMO, "--stage", "request"]
        assert write("flows", "edit", *target, "--body-stdin", body="message=after")["pending"]
        assert not write("flows", "resume", *target)["pending"]
        assert pending.result() == "message=after"
        write("flows", "resume", *target, error="FLOW_STATE")
    write("flows", "replay", flow["id"], "--host", "other.test", error="PERMISSION_DENIED")
    replay = write("flows", "replay", flow["id"], "--host", DEMO)
    assert replay["replay_id"] != flow["id"]
    assert call("flows", "get", replay["replay_id"])["status"] == 200


def check():
    call("start", error="CONFIRM_REQUIRED")
    with service("capture", "stop", "clear", "save", "ssl", "breakpoints", "block", "traffic") as desk:
        try:
            assert json.loads(desk.stdout.readline())["ok"]
            session = call("status")["session_id"]
            call("capture", "pause", error="CONFIRM_REQUIRED")
            assert not write("capture", "pause")["recording"]
            assert send() == "message=before"
            assert call("status")["counts"]["total"] == 0
            assert write("capture", "resume")["recording"]
            old = rules()
            traffic(session)
            assert write("session", "save", "demo.mitm", "--method", "POST")["count"] == 2
            path = Path(tmp) / "captures/demo.mitm"
            assert path.stat().st_mode & 0o777 == 0o600
            assert call("session", "info", path)["total"] == 2
            write("session", "save", "demo.mitm", error="FILE_EXISTS")
            write("session", "save", "../bad.mitm", error="INVALID_ARGUMENT")
            new = write("capture", "clear", "--session", session)["session_id"]
            assert new != session and not call("status")["counts"]["total"]
            write("stop", "--session", session, error="MARK_EXPIRED")
            write("stop", "--session", new)
            assert desk.wait(timeout=10) == 0
        finally:
            if desk.poll() is None:
                desk.terminate()
    with service("stop", "breakpoints") as desk:
        try:
            assert json.loads(desk.stdout.readline())["ok"]
            write("capture", "pause", error="PERMISSION_DENIED")
            assert call("block", "list")["mode"] == "403"
            write("breakpoints", "disable", "--version", old, error="VERSION_CONFLICT")
            write("stop", "--session", call("status")["session_id"])
            assert desk.wait(timeout=10) == 0
        finally:
            if desk.poll() is None:
                desk.terminate()
    log = (Path(tmp) / "agent-operations.jsonl").read_text()
    assert "message=after" not in log and "demo.test" not in log
    assert any(json.loads(line)["result"] == "PERMISSION_DENIED" for line in log.splitlines())


with tempfile.TemporaryDirectory() as tmp:
    check()
print("PASS: permissions, recording, versioned rules, edit/resume/replay, save, clear, stop, audit")
