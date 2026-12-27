"""Project live and saved flows into the same bounded, redacted representation."""
import json
import re
import zlib
from urllib.parse import parse_qsl

from mitmproxy import http

from catchall import Problem

PRIVATE = re.compile(
    r"auth|cookie|pass|secret|token|session|credential|signature|key(?!word)|csrf|jwt|"
    r"email|phone|mobile|address|身份证|密码|手机号|验证码|^code$|^sid$", re.I)
TOKEN = re.compile(r"(?i)\b(?:bearer|basic)\s+\S+|\b[\w.+-]{1,100}@[\w.-]{1,200}\.\w+|[\w-]{28,}|\d{11,}")
MASK = "[redacted]"
MAX_BODY = 1024 * 1024
FIELDS = ("request.headers", "request.body", "response.headers", "response.body", "request.query")


def clean(value):
    if isinstance(value, dict):
        return {TOKEN.sub(MASK, k): MASK if PRIVATE.search(k) else clean(v)
                for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, str):
        if re.search(r"(?i)(?:auth\w*|cookie|pass\w*|secret|token|session|api[-_]?key|signature)[\x22'\s]*[:=]", value):
            return MASK
        return TOKEN.sub(MASK, value)
    return value


def safe_path(path):
    parts = path.split("?", 1)[0].split("/")
    return "/".join(MASK if i and PRIVATE.search(parts[i-1]) else clean(p)
                    for i, p in enumerate(parts))


def summary(f):
    start = f.timestamp_start
    end = f.response.timestamp_end if isinstance(f, http.HTTPFlow) and f.response else None
    row = dict(id=f.id, start=start, pending=f.intercepted, error=bool(f.error),
               blocked="desk_block" in f.metadata,
               duration_ms=round((end-start)*1000, 2) if end is not None else None)
    if isinstance(f, http.HTTPFlow):
        req, res = f.request, f.response
        row.update(type="http", host=req.pretty_host, port=req.port, scheme=req.scheme,
                   method=req.method, path=safe_path(req.path),
                   status=res.status_code if res else None,
                   response_bytes=len(res.raw_content or b"") if res else None,
                   complete=bool(f.error or (res and res.timestamp_end is not None)))
    else:
        ip, port = f.server_conn.address or ("", None)
        kind = f.type
        if "catchall_bytes" in f.metadata:
            kind = "quic" if f.type == "udp" else "tls"
        row.update(type=kind, host=f.client_conn.sni or ip, ip=ip, port=port,
                   bytes=f.metadata.get("catchall_bytes"),
                   complete=f.client_conn.timestamp_end is not None,
                   visibility=next((s for s in ("透传", "已解密", "握手中", "解析失败", "连接失败")
                                    if s in f.comment), None))
        if f.client_conn.timestamp_end is not None:
            row["duration_ms"] = round((f.client_conn.timestamp_end-start)*1000, 2)
    return row


def body(msg):
    raw = msg.raw_content
    if raw is None or len(raw) > MAX_BODY:
        return None
    if not raw:
        return ""
    try:
        encoding = msg.headers.get("content-encoding", "identity").lower()
        if encoding in ("gzip", "deflate"):
            decoder = zlib.decompressobj(31 if encoding == "gzip" else 15)
            raw = decoder.decompress(raw, MAX_BODY + 1)
            if not decoder.eof or decoder.unused_data or len(raw) > MAX_BODY:
                return None
        elif encoding != "identity":
            return None
        text = raw.decode("utf-8")
        mime = msg.headers.get("content-type", "").split(";")[0].lower()
        if mime == "application/x-www-form-urlencoded":
            return clean(dict(parse_qsl(text, keep_blank_values=True)))
        if text.lstrip().startswith(("{", "[")):
            return clean(json.loads(text, parse_constant=reject_constant))
        if mime == "text/plain" and not re.search(r"[:=]|\x00", text):
            return clean(text)
    except (ValueError, RecursionError, zlib.error):
        pass
    return None


def reject_constant(_):
    raise ValueError


def content(f, field):
    side, part = field.split(".")
    msg = getattr(f, side)
    if msg is None:
        return None
    if part == "query":
        return clean(dict(msg.query))
    if part == "headers":
        allowed = {"content-type", "content-length", "accept", "content-encoding", "cache-control"}
        return {k: clean(v) if k.lower() in allowed else MASK for k, v in msg.headers.items()}
    return body(msg)


def render(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, allow_nan=False)


def detail(f, row, fields, cap):
    if set(fields) - {"timing"} and row["type"] != "http":
        raise Problem("CONTENT_ENCRYPTED", "连接记录没有 HTTP 内容，请查询对应的 HTTP 请求。")
    for field in fields:
        if field == "timing":
            timing = {"start": row["start"], "duration_ms": row["duration_ms"]}
            if isinstance(f, http.HTTPFlow):
                timing["request_end"] = f.request.timestamp_end
                if f.response:
                    timing["response_start"] = f.response.timestamp_start
                    timing["response_end"] = f.response.timestamp_end
            row[field] = timing
            continue
        value = content(f, field)
        if value is None:
            row.setdefault("unavailable", {})[field] = "BODY_UNAVAILABLE"
            continue
        raw = render(value).encode("utf8", "replace")
        if len(raw) > cap:
            row.setdefault("truncated", []).append(field)
            value = raw[:cap].decode("utf8", "ignore")
        row[field] = value
    return row
