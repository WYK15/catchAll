import hashlib
import os
from pathlib import Path


def address(state):
    # macOS limits sockaddr_un.sun_path to 104 bytes, even for long state directories.
    key = hashlib.sha256(os.fsencode(state)).hexdigest()[:24]
    return Path("/tmp") / f"catchall-{os.getuid()}-{key}" / "control.sock"


def check_directory(directory):
    stat = directory.lstat()
    if directory.is_symlink() or stat.st_uid != os.getuid() or stat.st_mode & 0o077:
        raise PermissionError
