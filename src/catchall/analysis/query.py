from fnmatch import fnmatchcase

from catchall import Problem

from .records import content, detail, render, summary
from .statistics import analyze, failed, page


def matches(row, opts):
    return (
        (not opts.host or fnmatchcase(row["host"].lower(), opts.host.lower()))
        and (not opts.path or fnmatchcase(row.get("path", ""), opts.path))
        and (not opts.method or opts.method.upper() == row.get("method"))
        and (not opts.status or opts.status == row.get("status"))
        and (not opts.type or opts.type == row["type"])
        and (not opts.pending or row["pending"])
        and (not opts.error or failed(row))
        and (opts.min_duration is None or (row["duration_ms"] or 0) >= opts.min_duration)
        and (opts.since is None or row["start"] >= opts.since)
        and (opts.until is None or row["start"] <= opts.until)
    )


def search(f, row, opts, stats):
    if row["type"] != "http":
        return
    for field in opts.scope:
        value = (row["scheme"] + "://" + row["host"] + row["path"] + "?" +
                 render(content(f, "request.query"))) if field == "url" else content(f, field)
        if value is None:
            stats["skipped_fields"] += 1
            continue
        text = render(value)
        index = text.lower().find(opts.term.lower())
        if index >= 0:
            yield dict(id=row["id"], field=field, offset=index,
                       snippet=text[max(index-60, 0):index+140])


def execute(flows, opts):
    stats = {"skipped_fields": 0}

    def results():
        for f in flows:
            if opts.op == "get" and f.id != opts.id:
                continue
            row = summary(f)
            if opts.group == "connections" and row["type"] == "http":
                continue
            if opts.op == "get":
                yield detail(f, row, opts.include, opts.max_bytes)
                return
            if not matches(row, opts):
                continue
            if opts.op == "search":
                yield from search(f, row, opts, stats)
            elif opts.op != "wait" or opts.until_state == "seen" or row["complete"]:
                yield row

    if opts.op == "get":
        item = next(results(), None)
        if item is None:
            raise Problem("FLOW_NOT_FOUND", "未找到该记录。")
        return item
    if opts.op == "wait":
        return next(results(), None)
    if opts.group in ("analyze", "session"):
        return analyze(list(results()), opts)
    data = page(results(), opts)
    if opts.op == "search":
        data.update(stats)
    if opts.fields:
        data["items"] = [{k: r[k] for k in opts.fields if k in r} for r in data["items"]]
    return data
