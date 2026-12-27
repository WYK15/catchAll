"""Run only the copied one-file program, outside the checkout and without developer tools."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.request import build_opener, ProxyHandler


def verify(root, binary):
    cli = shutil.copy2(binary, root)
    state = root / "本机 state"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "VIRTUAL_ENV"))}
    env["PATH"] = str(Path(os.environ["SYSTEMROOT"]) / "System32") if os.name == "nt" else str(root)
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    http = build_opener(ProxyHandler({}))

    def command(*args):
        return [cli, *args, "--state-dir", state]

    def call(*args, error=None):
        result = subprocess.run(command(*args), cwd=root, env=env, stdout=subprocess.PIPE, timeout=60)
        reply = json.loads(result.stdout)
        if error:
            assert result.returncode and reply["error"]["code"] == error, (args, reply)
            return
        assert result.returncode == 0 and reply["ok"], (args, reply)
        return reply["data"]

    info = call("doctor")
    assert info["packaged"] and info["engine"] and info["resources"]
    assert not (info["running"] or info["uv"] or info["node"] or state.exists())
    call("start", error="CONFIRM_REQUIRED")
    for mode in ("full", "standalone"):
        args = ["start", "--endpoint", "127.0.0.1", "--confirm", "--allow", "stop"]
        if mode == "full":
            args += ["--allow", "save", "--allow", "capture", "--allow", "block"]
        else:
            args += ["--standalone", "--host", "127.0.0.1"]
        with ThreadPoolExecutor(1) as pool, subprocess.Popen(
                command(*args), cwd=root, env=env, stdout=subprocess.PIPE) as desk:
            try:
                line = pool.submit(desk.stdout.readline).result(60)
                assert line and json.loads(line)["data"]["running"], line
                status = call("status")
                assert status["mode"] == mode
                with http.open("http://127.0.0.1:18766/echo", timeout=10) as response:
                    assert response.status == 200
                assert call("status")["counts"]["total"] == 1
                if mode == "full":
                    call(*args, error="START_FAILED")
                    assert not call("capture", "pause", "--confirm")["recording"]
                    assert call("capture", "resume", "--confirm")["recording"]
                    version = call("block", "list")["version"]
                    call("block", "add", "--host", "demo.test", "--version", version, "--confirm")
                    assert call("session", "save", "样本.mitm", "--confirm")["count"] == 1
                    call("session", "save", "样本.mitm", "--confirm", error="FILE_EXISTS")
                call("stop", "--confirm", "--session", status["session_id"])
                assert desk.wait(30) == 0 and not desk.stdout.read()
            finally:
                if desk.poll() is None:
                    desk.kill()
        call("status", error="SERVICE_NOT_RUNNING")
        assert call("session", "info", state / "captures/样本.mitm")["total"] == 1
        print("PASS:", info["platform"], info["architecture"], info["transport"], mode, flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="单文件 CLI ") as directory:
        verify(Path(directory), Path(sys.argv[1]).resolve())
