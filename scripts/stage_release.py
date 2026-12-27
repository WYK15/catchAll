"""Verify one candidate run and stage its exact executable bytes for a draft."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import zipfile

TARGETS = ("macos-arm64", "linux-x64", "linux-arm64", "windows-x64.exe")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(*args):
    return subprocess.check_output(["git", *args])


def verify_source(tag, commit, source):
    require(re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(-rc\.[0-9]+)?", tag), "Invalid version")
    require(re.fullmatch("[0-9a-f]{40}", source), "Invalid candidate SHA")
    ref = f"refs/tags/{tag}^{{commit}}"
    require(git("rev-parse", "--verify", ref).decode().strip() == commit, "Tag and checkout differ")
    version = git("show", f"{commit}:src/catchall/__init__.py").decode()
    require(re.search(rf'^__version__ = "{re.escape(tag[1:])}"$', version, re.M), "Wrong CLI version")
    require(git("merge-base", source, commit).decode().strip() == source, "Candidate is not an ancestor")
    changes = git("diff", "--no-renames", "--name-only", "-z", source, commit)
    for name in changes.split(b"\0"):
        if name and name != b"README.md" and not (name.startswith(b"docs/") and name.endswith(b".md")):
            raise ValueError(f"Re-verify candidate after changes to {name!r}")


def verify_run(run, repo, run_id):
    require(run["id"] == run_id and run["head_repository"]["full_name"] == repo
            and run["event"] == "workflow_dispatch" and run["path"] == ".github/workflows/candidate.yml",
            "Expected a manual Candidate verification run in this repository")
    require(run["status"] == "completed" and run["conclusion"] == "success", "Candidate did not pass")
    return run["head_sha"]


def verify_jobs(jobs):
    required = {"test / test", "candidate / version"}
    required.update(f"candidate / CLI / {target}" for target in TARGETS)
    passed = {job["name"] for job in jobs if job["conclusion"] == "success"}
    require(required <= passed, "Source tests or platform checks missing or skipped")


def artifacts(items, run_id, source):
    expected = {"cli-" + target for target in TARGETS}
    require(len(items) == len(expected) and {a["name"] for a in items} == expected,
            "Expected exactly one artifact per platform from one run")
    for a in items:
        require(not a["expired"] and a["workflow_run"]["id"] == run_id
                and a["workflow_run"]["head_sha"] == source and a["id"] > 0,
                f"Expired or mismatched artifact: {a['name']}")
    return {a["name"]: a for a in items}


def unpack(data, digest, name):
    require("sha256:" + hashlib.sha256(data).hexdigest() == digest, f"Bad archive digest: {name}")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        require(archive.namelist() == [name] and 0 < archive.getinfo(name).file_size <= 256 * 1024**2,
                f"Unexpected archive contents: {name}")
        return archive.read(name)


def stage(repo, run_id, tag, output):
    def api(path):
        return subprocess.check_output(["gh", "api", f"repos/{repo}/actions/{path}"])

    path = f"runs/{run_id}"
    source = verify_run(json.loads(api(path)), repo, run_id)
    commit = git("rev-parse", "HEAD").decode().strip()
    verify_source(tag, commit, source)
    verify_jobs(json.loads(api(path + "/jobs?per_page=100"))["jobs"])
    listing = json.loads(api(path + "/artifacts?per_page=100"))
    require(listing["total_count"] == len(TARGETS), "Missing or duplicate candidate artifacts")
    files = artifacts(listing["artifacts"], run_id, source)
    print(f"Candidate {run_id} at {source} -> {tag} at {commit}", flush=True)
    output.mkdir()
    checks = []
    for target in TARGETS:
        item = files["cli-" + target]
        name = f"catchall-{tag[1:]}-{target}"
        data = unpack(api(f"artifacts/{item['id']}/zip"), item["digest"], name)
        (output / name).write_bytes(data)
        checks.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
        print(f"Artifact {item['id']}: {checks[-1].strip()}", flush=True)
    (output / "SHA256SUMS").write_text("".join(checks), encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo")
    parser.add_argument("run_id", type=int)
    parser.add_argument("tag")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    stage(args.repo, args.run_id, args.tag, args.output)
