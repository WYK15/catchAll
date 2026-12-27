from mcp import types

from catchall import Problem
from catchall.analysis.records import FIELDS

TEXT = dict(type="string", minLength=1, maxLength=2048)
FILE = dict(TEXT, description="A .mitm basename in the configured capture directory.")
PAGE = dict(limit=dict(type="integer", minimum=1, maximum=200, default=20),
            cursor=dict(type="integer", minimum=0, maximum=10**9))
FILTERS = dict(host=TEXT, path=TEXT, method=TEXT, since=TEXT, until=TEXT,
               type=dict(enum=["http", "tls", "quic", "tcp", "udp", "dns"]),
               status=dict(type="integer", minimum=100, maximum=599),
               min_duration=dict(type="integer", minimum=0, description="Inclusive milliseconds"),
               pending=dict(type="boolean"), error=dict(type="boolean"))
MODES = ["summary", "hosts", "endpoints", "errors", "slow", "duplicates"]


def selection(fields):
    return dict(type="array", items=dict(enum=list(fields)), minItems=1, uniqueItems=True)


def tools(live, files):
    """Keep launch-only paths and all mutating actions out of the tool schemas."""
    def tool(name, description, properties, *required):
        schema = dict(type="object", properties=properties, required=list(required),
                      additionalProperties=False)
        return types.Tool(name="catchall_" + name, description=description, inputSchema=schema,
                          annotations=types.ToolAnnotations(readOnlyHint=True, openWorldHint=False))

    source = {"file": FILE} if files else {}
    required = [] if live else ["file"]
    filters = {**source, **FILTERS}
    if live:
        filters["after"] = dict(TEXT, description="Live capture mark. Cannot be combined with file.")
        yield tool("status", "Check recording, counts and desk capabilities. Desk grants do not apply to MCP.", {})
        yield tool("capture_mark", "Get a live position before a phone action without clearing records.", {})
        yield tool("wait_for_flow", "Wait for one live match. Use after to exclude earlier traffic.",
                   dict(FILTERS, after=TEXT, timeout=dict(type="integer", minimum=0, maximum=600, default=60),
                        until_state=dict(enum=["seen", "complete"], default="complete")))
    yield tool("list_flows", "Page through HTTP and connection summaries. Use type=http for requests.",
               dict(filters, **PAGE), *required)
    yield tool("list_connections", "Page through non-HTTP connection summaries.",
               dict(filters, **PAGE), *required)
    yield tool("get_flow", "Read one flow by ID. Request only necessary redacted fields.",
               dict(source, id=TEXT, include=selection((*FIELDS, "request", "response", "timing")),
                    max_bytes=dict(type="integer", minimum=1, maximum=65536, default=8192)), "id", *required)
    yield tool("search_flows", "Find a literal in redacted HTTP fields. Returns snippets and skipped_fields.",
               dict(filters, term=TEXT, scope=selection(("url", *FIELDS)), **PAGE), "term", *required)
    yield tool("analyze", "Summarize, group, or rank records. Omit pagination for summary.",
               dict(filters, mode=dict(enum=MODES), **PAGE), "mode", *required)
    if files:
        yield tool("session_info", "Count records and inspect the time range in one saved file.",
                   dict(file=FILE), "file")
        yield tool("compare_sessions", "Compare HTTP endpoint aggregates with the baseline first.",
                   dict(FILTERS, before=FILE, after=FILE, **PAGE), "before", "after")


# All command words are constants or schema-validated enum values. No raw command tool.
COMMANDS = {
    "catchall_status": ["status"],
    "catchall_capture_mark": ["capture", "mark"],
    "catchall_wait_for_flow": ["flows", "wait"],
    "catchall_list_flows": ["flows", "list"],
    "catchall_list_connections": ["connections", "list"],
    "catchall_get_flow": ["flows", "get"],
    "catchall_search_flows": ["flows", "search"],
    "catchall_analyze": ["analyze"],
    "catchall_session_info": ["session", "info"],
    "catchall_compare_sessions": ["session", "compare"],
}


def capture_path(root, name):
    if (root is None or not name.endswith(".mitm") or name.startswith(".")
            or "/" in name or "\\" in name or "\x00" in name or ":" in name):
        raise Problem("INVALID_ARGUMENT", "请提供授权目录下的 .mitm 文件名。")
    path = root / name
    if path.is_symlink() or not path.is_file() or path.resolve().parent != root:
        raise Problem("INVALID_SESSION_FILE", "文件不存在或不是授权目录中的普通文件。")
    return str(path)


def arguments(name, params, root):
    argv = COMMANDS[name].copy()
    values = params.copy()
    positional = []
    if name == "catchall_compare_sessions":
        positional = [capture_path(root, values.pop(k)) for k in ("before", "after")]
    elif name == "catchall_session_info":
        positional = [capture_path(root, values.pop("file"))]
    elif "file" in values:
        values["file"] = capture_path(root, values["file"])
    if name == "catchall_analyze":
        argv.append(values.pop("mode"))
    for key in ("id", "term"):
        if key in values:
            positional.append(values.pop(key))
    for key, value in values.items():
        option = "--in" if key == "scope" else "--" + key.replace("_", "-")
        if isinstance(value, bool):
            if value:
                argv.append(option)
        else:
            arg = ",".join(value) if isinstance(value, list) else str(value)
            argv.append(f"{option}={arg}")
    if positional:
        argv.extend(["--", *positional])
    return argv
