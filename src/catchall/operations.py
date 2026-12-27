"""Queries shared by CLI and MCP. Keep launcher and mutation logic outside."""
from . import Problem
from .analysis.query import execute, matches
from .analysis.records import summary
from .analysis.statistics import compare
from .control.client import request
from .sessions.reader import read


def query(a, argv, state):
    if a.permission or a.op == "start":
        raise Problem("UNSUPPORTED_CAPABILITY", "查询入口只接受只读操作。")
    if a.op == "compare":
        def filtered(path):
            return [row for row in map(summary, read(path)) if matches(row, a)]
        data = compare(filtered(a.before), filtered(a.second), a)
    elif a.file:
        data = execute(read(a.file), a)
    else:
        return request(state, argv, a.timeout)
    return dict(ok=True, data=data)
