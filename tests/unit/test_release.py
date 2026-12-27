import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from scripts import stage_release as release


def archive(name, data=b"verified bytes"):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(name, data)
    raw = out.getvalue()
    return raw, "sha256:" + hashlib.sha256(raw).hexdigest()


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.source = "a" * 40
        self.commit = "b" * 40
        self.run = dict(id=42, head_repository={"full_name": "owner/repo"}, event="workflow_dispatch",
                        path=".github/workflows/candidate.yml", head_sha=self.source,
                        status="completed", conclusion="success")
        self.files = []
        self.responses = {}
        names = ["test / test", "candidate / version"]
        for i, target in enumerate(release.TARGETS, 1):
            names.append(f"candidate / CLI / {target}")
            raw, digest = archive(f"catchall-1.2.3-{target}")
            self.responses[f"artifacts/{i}/zip"] = raw
            self.files.append(dict(id=i, name="cli-" + target, digest=digest, expired=False,
                                   workflow_run=dict(id=42, head_sha=self.source)))
        self.jobs = [dict(name=name, conclusion="success") for name in names]

    def test_stage_verified_bytes(self):
        self.responses.update({
            "runs/42": json.dumps(self.run).encode(),
            "runs/42/jobs?per_page=100": json.dumps(dict(jobs=self.jobs)).encode(),
            "runs/42/artifacts?per_page=100": json.dumps(dict(total_count=4, artifacts=self.files)).encode(),
        })

        def fetch(command):
            self.assertEqual(command[:2], ["gh", "api"])
            return self.responses[command[2].removeprefix("repos/owner/repo/actions/")]

        with tempfile.TemporaryDirectory() as tmp, patch.object(release, "git") as git, \
                patch.object(release.subprocess, "check_output", fetch):
            git.side_effect = [self.commit.encode(), self.commit.encode(), b'__version__ = "1.2.3"',
                               self.source.encode(), b"README.md\0docs/cli.md\0"]
            out = Path(tmp) / "draft"
            release.stage("owner/repo", 42, "v1.2.3", out)
            checks = (out / "SHA256SUMS").read_text().splitlines()
            self.assertEqual(len(checks), 4)
            for line in checks:
                digest, name = line.split()
                self.assertEqual((out / name).read_bytes(), b"verified bytes")
                self.assertEqual(digest, hashlib.sha256(b"verified bytes").hexdigest())

    def test_wrong_run_or_skipped_check(self):
        for change in (dict(id=1), dict(event="pull_request"), dict(conclusion="failure"),
                       dict(path=".github/workflows/test.yml"), dict(head_repository={"full_name": "fork/repo"})):
            with self.assertRaises(ValueError):
                release.verify_run(self.run | change, "owner/repo", 42)
        for index in range(len(self.jobs)):
            with self.assertRaises(ValueError):
                release.verify_jobs(self.jobs[:index] + self.jobs[index+1:])

    def test_source_changes(self):
        for name in (b"src/catchall/web/static/js/app.js", b"uv.lock", b"scripts/build_cli.py",
                     b".github/workflows/binary.yml", b"docs/tool.py", b"tests/e2e/binary.py"):
            with patch.object(release, "git") as git, self.assertRaisesRegex(ValueError, "Re-verify"):
                git.side_effect = [self.commit.encode(), b'__version__ = "1.2.3"', self.source.encode(), name]
                release.verify_source("v1.2.3", self.commit, self.source)

    def test_tag_version_and_ancestry(self):
        version = b'__version__ = "1.2.3-rc.1"'
        for replies, reason in (([self.source.encode()], "Tag"),
                                ([self.commit.encode(), b'__version__ = "1.2.3"'], "version"),
                                ([self.commit.encode(), version, self.commit.encode()], "ancestor")):
            with patch.object(release, "git", side_effect=replies), self.assertRaisesRegex(ValueError, reason):
                release.verify_source("v1.2.3-rc.1", self.commit, self.source)

    def test_wrong_artifacts(self):
        for change in (dict(expired=True), dict(name=self.files[1]["name"]),
                       dict(workflow_run=dict(id=43, head_sha=self.source))):
            with self.assertRaises(ValueError):
                release.artifacts([self.files[0] | change, *self.files[1:]], 42, self.source)
        for name in ("../wrong", "catchall-0.0.1-linux-x64", "catchall-1.2.3-linux-x64"):
            raw, digest = archive(name)
            with self.assertRaises(ValueError):
                release.unpack(raw, digest if name != "catchall-1.2.3-linux-x64" else "bad",
                               "catchall-1.2.3-linux-x64")
