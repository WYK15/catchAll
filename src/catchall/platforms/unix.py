import asyncio
import hashlib
import os
from pathlib import Path


def address(state):
    # macOS limits sockaddr_un.sun_path to 104 bytes, even for long state directories.
    key = hashlib.sha256(os.fsencode(state)).hexdigest()[:24]
    # MCP clients strip XDG_RUNTIME_DIR. Derive the same private endpoint in both processes.
    return Path("/tmp") / f"catchall-{os.getuid()}-{key}" / "control.sock"


def check_directory(directory):
    stat = directory.lstat()
    if directory.is_symlink() or stat.st_uid != os.getuid() or stat.st_mode & 0o077:
        raise PermissionError


async def connect(state):
    path = address(state)
    check_directory(path.parent)
    if path.is_symlink():
        raise PermissionError
    return await asyncio.open_unix_connection(path)


def exists(state):
    return address(state).exists()


class Listener:
    def __init__(self, path, server):
        self.path = path
        self.server = server

    def close(self):
        self.server.close()
        self.path.unlink(missing_ok=True)
        try:
            self.path.parent.rmdir()
        except OSError:
            pass


async def listen(state, handle):
    path = address(state)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    check_directory(path.parent)
    return Listener(path, await asyncio.start_unix_server(handle, path=path))
