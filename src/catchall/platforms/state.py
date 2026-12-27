"""Per-user storage and process lifetime primitives."""
import os
from pathlib import Path
import sys
from contextlib import contextmanager


def default_state():
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/MacPacketLab"
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "catchAll"
    base = Path(os.environ.get("XDG_STATE_HOME", ""))
    return (base if base.is_absolute() else Path.home() / ".local/state") / "catchall"


def check_link(path):
    if path.is_symlink() or path.is_junction():
        raise PermissionError("Unexpected link")
    if os.name == "nt":
        import stat
        try:
            if path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise PermissionError("Unexpected reparse point")
        except FileNotFoundError:
            pass


def private_directory(path):
    check_link(path)
    if os.name == "nt":
        from .security import secure_directory
        secure_directory(path)
    else:
        path.mkdir(mode=0o700, exist_ok=True, parents=True)
        info = path.lstat()
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("状态目录应仅限当前用户访问。")


@contextmanager
def instance_lock(state):
    private_directory(state)
    path = state / "instance.lock"
    check_link(path)
    with path.open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError("无法锁定状态目录，请检查是否已有实例运行。") from error
        yield
