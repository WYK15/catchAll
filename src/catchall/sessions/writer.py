import os
import tempfile
from pathlib import Path, PureWindowsPath

from catchall.platforms.state import private_directory

from mitmproxy import io

from catchall import Problem
from catchall.analysis.query import matches
from catchall.analysis.records import summary


def export_session(control, a):
    windows = PureWindowsPath(a.name)
    if (not a.name.endswith(".mitm") or Path(a.name).name != a.name or a.name.startswith(".")
            or windows.name != a.name or windows.is_reserved() or ":" in a.name):
        raise Problem("INVALID_ARGUMENT", "仅接受不带目录的 .mitm 文件名。")
    offset = control.offset(a.after)
    flows = control.view.resolve("@all")[offset:]
    directory = control.state / "captures"
    count = 0
    try:
        private_directory(directory)
        with tempfile.NamedTemporaryFile(dir=directory, delete_on_close=False) as stream:
            writer = io.FlowWriter(stream)
            for flow in flows:
                if matches(summary(flow), a):
                    writer.add(flow)
                    count += 1
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            if os.name == "nt":
                os.rename(stream.name, directory / a.name)  # Windows refuses an existing target.
            else:
                os.link(stream.name, directory / a.name)
    except FileExistsError:
        raise Problem("FILE_EXISTS", "文件已存在，请使用新文件名。") from None
    except OSError:
        raise Problem("SAVE_FAILED", "无法保存抓包文件。") from None
    return dict(file="captures/" + a.name, count=count, redacted=False)
