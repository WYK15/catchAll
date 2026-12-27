"""Build the CLI and stdio adapter for the current host. Requires uv."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def run(*args, **kwargs):
    subprocess.run(args, cwd=ROOT, check=True, **kwargs)


def main():
    with tempfile.TemporaryDirectory(prefix="catchall-build-") as directory:
        tmp = Path(directory)
        env = tmp / "env"
        python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        requirements = tmp / "requirements.txt"
        run("uv", "export", "--locked", "--script", "desk.py", "--format", "requirements-txt",
            "--no-header", "-o", requirements, stdout=subprocess.DEVNULL)
        run("uv", "venv", env, "--python", "3.12")
        run("uv", "pip", "install", "--python", python, "--require-hashes", "-r", requirements)
        run("uv", "pip", "install", "--python", python, "pyinstaller==6.22.3")
        run(python, "-m", "PyInstaller", "--onefile", "--name", "catchall", "--paths", ROOT,
            "--specpath", tmp, "--workpath", tmp / "work", "--distpath", ROOT / "dist",
            "--collect-data", "mitmproxy", "--collect-data", "publicsuffix2",
            "--copy-metadata", "mitmproxy", "--copy-metadata", "mcp", "catchall_core/__main__.py",
            env=dict(os.environ, PYINSTALLER_CONFIG_DIR=str(tmp / "cache")))
        run(ROOT / "dist" / ("catchall.exe" if os.name == "nt" else "catchall"), "--version")


if __name__ == "__main__":
    main()
