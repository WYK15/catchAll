"""Shared read-only operations. No file or service access here."""
from collections import Counter, defaultdict
from fnmatch import fnmatchcase
from itertools import islice

from . import Problem
from .records import summary, content, detail, render


def failed(row):
    return row["error"] or (row.get("status") or 0) >= 400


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


def overview(rows):
    return dict(total=len(rows), types=dict(Counter(r["type"] for r in rows)),
                pending=sum(r["pending"] for r in rows), errors=sum(failed(r) for r in rows),
                blocked=sum(r["blocked"] for r in rows),
                first=min((r["start"] for r in rows), default=None),
                last=max((r["start"] for r in rows), default=None))


def groups(rows, hosts=False):
    grouped = defaultdict(list)
    for r in rows:
        if hosts:
            key = (r["host"],)
        elif r["type"] == "http":
            key = (r["host"], r["port"], r["scheme"], r["method"], r["path"])
        else:
            continue
        grouped[key].append(r)
    result = {}
    for key, items in grouped.items():
        times = [r["duration_ms"] for r in items if r["duration_ms"] is not None]
        result[key] = dict(zip(("host", "port", "scheme", "method", "path"), key),
                           count=len(items), errors=sum(failed(r) for r in items),
                           status_codes=dict(Counter(r["status"] for r in items if r.get("status"))),
                           response_bytes=sum(r.get("response_bytes") or 0 for r in items),
                           connection_bytes=sum(r.get("bytes") or 0 for r in items),
                           avg_duration_ms=round(sum(times)/len(times), 2) if times else None,
                           sample_flow_ids=[r["id"] for r in items[:3]])
    return result


def page(rows, opts):
    items = list(islice(rows, opts.cursor, opts.cursor + opts.limit + 1))
    more = len(items) > opts.limit
    return dict(items=items[:opts.limit], next_cursor=opts.cursor + opts.limit if more else None)


def compare(before, after, opts):
    left, right = groups(before), groups(after)
    changes = []
    for key in sorted(left.keys() | right.keys()):
        a, b = left.get(key), right.get(key)
        if a and b and all(a[k] == b[k] for k in a if k != "sample_flow_ids"):
            continue
        changes.append(dict(change="added" if not a else "removed" if not b else "changed",
                            before=a, after=b))
    return dict(before=overview(before), after=overview(after), **page(changes, opts))


def analyze(rows, opts):
    op = opts.op
    if op in ("summary", "info"):
        return overview(rows)
    if op == "errors":
        return page(filter(failed, rows), opts)
    if op == "slow":
        timed = (r for r in rows if r["duration_ms"] is not None and r["type"] == "http")
        return page(sorted(timed, key=lambda r: -r["duration_ms"]), opts)
    items = groups(rows, op == "hosts").values()
    if op == "duplicates":
        items = (r for r in items if r["count"] > 1)
    return page(sorted(items, key=lambda r: -r["count"]), opts)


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
