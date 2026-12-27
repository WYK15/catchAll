from collections import Counter, defaultdict
from itertools import islice


def failed(row):
    return row["error"] or (row.get("status") or 0) >= 400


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
