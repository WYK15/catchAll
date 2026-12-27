import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from catchall import Problem
from catchall.platforms.state import default_state, instance_lock
from catchall.sessions.writer import export_session


class PlatformTests(unittest.TestCase):
    def test_state(self):
        with patch.object(sys, "platform", "darwin"):
            self.assertEqual(default_state(), Path.home() / "Library/Application Support/MacPacketLab")
        if os.name == "posix":
            with patch.object(sys, "platform", "linux"), patch.dict(os.environ, XDG_STATE_HOME="relative"):
                self.assertEqual(default_state(), Path.home() / ".local/state/catchall")
                os.environ["XDG_STATE_HOME"] = "/custom"
                self.assertEqual(default_state(), Path("/custom/catchall"))

    @unittest.skipUnless(os.name == "posix", "Unix socket discovery")
    def test_mcp_environment(self):
        from catchall.platforms.unix import address

        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            state = Path(tmp) / "state"
            with patch.object(sys, "platform", "linux"), patch.dict(os.environ, XDG_RUNTIME_DIR=tmp):
                server = address(state)
                del os.environ["XDG_RUNTIME_DIR"]
                self.assertEqual(address(state), server)

    def test_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "本机 state"
            with instance_lock(state):
                with self.assertRaises(ValueError), instance_lock(state):
                    self.fail("lock acquired twice")
            with instance_lock(state):
                pass
            if os.name == "posix":
                state.chmod(0o755)
                with self.assertRaises(PermissionError), instance_lock(state):
                    self.fail("public state accepted")

    def test_export_names(self):
        for name in ("NUL.mitm", r"..\a.mitm", "a:b.mitm", "COM1.mitm", "../a.mitm"):
            with self.assertRaises(Problem) as caught:
                export_session(None, SimpleNamespace(name=name))
            self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_large_reply_and_shutdown(self):
        import asyncio
        import json
        from catchall.control.client import exchange
        from catchall.platforms.ipc import listen, exists

        async def handle(reader, writer):
            request = json.loads(await reader.readline())
            writer.write(json.dumps([request["version"], "x" * 100000]).encode() + b"\n")
            await writer.drain()
            writer.close()

        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp).resolve()
            server = await listen(state, handle)
            try:
                results = await asyncio.gather(*(exchange(state, ["status"], 1, None) for _ in range(3)))
                self.assertEqual(results, [[1, "x" * 100000]] * 3)
            finally:
                server.close()
            await asyncio.sleep(.05)
            self.assertFalse(exists(state))
