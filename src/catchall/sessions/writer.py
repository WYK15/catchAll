import os
import tempfile
from pathlib import Path

from mitmproxy import io

from catchall import Problem
from catchall.analysis.query import matches
from catchall.analysis.records import summary


def export_session(control, a):
    if not a.name.endswith(".mitm") or Path(a.name).name != a.name or a.name.startswith("."):
        raise Problem("INVALID_ARGUMENT", "仅接受不带目录的 .mitm 文件名。")
    offset = control.offset(a.after)
    flows = control.view.resolve("@all")[offset:]
    directory = control.state / "captures"
    count = 0
    try:
        directory.mkdir(mode=0o700, exist_ok=True)
        if directory.is_symlink():
            raise Problem("INVALID_ARGUMENT", "保存目录不能是符号链接。")
        with tempfile.NamedTemporaryFile(dir=directory) as stream:
            writer = io.FlowWriter(stream)
            for flow in flows:
                if matches(summary(flow), a):
                    writer.add(flow)
                    count += 1
            stream.flush()
            os.fsync(stream.fileno())
            os.link(stream.name, directory / a.name)
    except FileExistsError:
        raise Problem("FILE_EXISTS", "文件已存在，请使用新文件名。") from None
    except OSError:
        raise Problem("SAVE_FAILED", "无法保存抓包文件。") from None
    return dict(file="captures/" + a.name, count=count, redacted=False)
