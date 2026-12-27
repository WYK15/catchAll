import json
import os
from datetime import datetime, timezone

from catchall import Problem
from catchall.platforms.state import check_link


def audit(control, action, result):
    event = dict(time=datetime.now(timezone.utc).isoformat(), instance=control.instance,
                 action=action, result=result)
    path = control.state / "agent-operations.jsonl"
    try:
        check_link(path)
        fd = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "a") as stream:
            stream.write(json.dumps(event) + "\n")
    except OSError:
        raise Problem("AUDIT_FAILED", "操作日志不可写，请检查状态目录并核对实际状态。") from None
