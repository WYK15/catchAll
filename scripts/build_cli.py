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
        run("uv", "export", "--locked", "--no-emit-project", "--group", "build", "--format", "requirements-txt",
            "--no-header", "-o", requirements, stdout=subprocess.DEVNULL)
        run("uv", "venv", env, "--python", "3.12")
        run("uv", "pip", "install", "--python", python, "--require-hashes", "-r", requirements)
        run(python, "-m", "PyInstaller", "--onefile", "--name", "catchall", "--paths", ROOT / "src",
            "--specpath", tmp, "--workpath", tmp / "work", "--distpath", ROOT / "dist",
            "--add-data", f"{ROOT}/src/catchall/web/templates:catchall/web/templates",
            "--add-data", f"{ROOT}/src/catchall/web/static:catchall/web/static",
            "--collect-data", "mitmproxy", "--collect-data", "publicsuffix2",
            "--copy-metadata", "mitmproxy", "--copy-metadata", "mcp", ROOT / "src/catchall/__main__.py",
            env=dict(os.environ, PYINSTALLER_CONFIG_DIR=str(tmp / "cache")))
        run(ROOT / "dist" / ("catchall.exe" if os.name == "nt" else "catchall"), "--version")


if __name__ == "__main__":
    main()
