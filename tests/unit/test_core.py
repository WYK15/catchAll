"""Fast checks that require no browser, network or running desk."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import TestCase

from catchall import Problem
from catchall.analysis.records import clean
from catchall.analysis.statistics import overview
from catchall.operations import query
from catchall.protocol.parser import parse
from catchall.rules.matching import Locations
from catchall.web import resources


class QueryTests(TestCase):
    def test_offline_imports_without_engine(self):
        code = """
import sys
import catchall.cli.main
assert 'catchall.engine.runtime' not in sys.modules
assert 'catchall.control.server' not in sys.modules
assert 'mitmproxy.tools.web.master' not in sys.modules
"""
        subprocess.run([sys.executable, "-c", code], check=True)

    def test_read_only_dispatch(self):
        for argv in (["start", "--confirm"], ["capture", "pause", "--confirm"]):
            with self.subTest(argv=argv), self.assertRaises(Problem) as caught:
                query(parse(argv), argv, Path("."))
            self.assertEqual(caught.exception.code, "UNSUPPORTED_CAPABILITY")

    def test_counts_separate_connections_and_http(self):
        base = dict(pending=False, blocked=False, error=False, start=1)
        data = overview([dict(base, type="tls"), dict(base, type="http", status=503)])
        self.assertEqual(data["types"], {"tls": 1, "http": 1})
        self.assertEqual(data["errors"], 1)

    def test_nested_secrets(self):
        self.assertEqual(clean([{"token": "example", "name": "sample"}]),
                         [{"token": "[redacted]", "name": "sample"}])


class RuleTests(TestCase):
    def test_stale_update_leaves_active_and_saved_rules_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rules.json"
            settings = Locations(path, ssl=True)
            settings.update(dict(version=0, rules=[dict(enabled=True, keyword="demo.test")]))
            before = json.loads(path.read_text())
            with self.assertRaises(ValueError):
                settings.update(dict(version=0, rules=[]))
            self.assertEqual(settings.config, before)
            self.assertEqual(Locations(path, ssl=True).config, before)


class ResourceTests(TestCase):
    def test_packaged_assets(self):
        for name in ("pairing.html", "standalone.html", "history.html"):
            self.assertTrue(resources.template(name))
        for name in resources.SCRIPTS:
            self.assertTrue(resources.script(name))
        self.assertIn(b"#desk-record", resources.stylesheet())
        with self.assertRaises(KeyError):
            resources.script("../templates/pairing.html")
