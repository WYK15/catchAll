from mitmproxy import io

from catchall import Problem


def read(path):
    try:
        with path.open("rb") as stream:
            yield from io.FlowReader(stream).stream()
    except Exception:
        raise Problem("INVALID_SESSION_FILE", "无法读取 .mitm 文件。") from None
