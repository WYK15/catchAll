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
