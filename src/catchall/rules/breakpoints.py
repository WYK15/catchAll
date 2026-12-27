"""Translate the breakpoint form into native mitmproxy HTTP flow filters."""
import json
import re
from ipaddress import IPv6Address


def pattern(text, wildcard):
    return wildcard.join(re.escape(part) for part in re.split(r"\*+", text))


def build_breakpoints(items):
    if not isinstance(items, list) or len(items) > 32:
        raise ValueError("最多支持 32 条断点规则。")
    rules, expressions = [], []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("断点规则格式有误。")
        rule = {}
        for key in ("method", "protocol", "host", "port", "path", "query"):
            value = item.get(key, "")
            if not isinstance(value, str) or len(value) > 2048 or any(ord(c) < 32 for c in value):
                raise ValueError("断点字段过长或含有控制字符。")
            rule[key] = value.strip()
        for key in ("enabled", "request", "response"):
            if not isinstance(item.get(key), bool):
                raise ValueError("请选择断点阶段和启用状态。")
            rule[key] = item[key]
        if not (rule["request"] or rule["response"]):
            raise ValueError("请至少勾选请求或响应。")
        method, protocol = rule["method"], rule["protocol"]
        if method not in ("", "GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "CONNECT", "TRACE"):
            raise ValueError("请求方法无效。")
        if protocol not in ("", "http", "https"):
            raise ValueError("协议必须为 HTTP 或 HTTPS。")
        host, port, path = rule["host"], rule["port"], rule["path"]
        if ":" in host:
            try:
                host = rule["host"] = str(IPv6Address(host.removeprefix("[").removesuffix("]")))
            except ValueError as error:
                raise ValueError("Host 只填主机名或 IP，端口请单独填写。") from error
        elif host and not re.fullmatch(r"[\w.*-]+", host):
            raise ValueError("Host 只填主机名或 IP，协议和端口请单独填写。")
        if port and (not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535):
            raise ValueError("端口范围为 1 到 65535。")
        if port:
            port = rule["port"] = str(int(port))
        if path and (not path.startswith("/") or "?" in path or "#" in path):
            raise ValueError("Path 以 / 开头，查询参数请填在 Query 中。")
        query = rule["query"] = rule["query"].removeprefix("?")
        terms = ["~http", "!~websocket"]
        if rule["request"] != rule["response"]:
            terms.append("~q" if rule["request"] else "~s")
        if method:
            terms.append(f"~m ^{method}$")
        if host:
            terms.append("~d " + json.dumps("^(?i:" + pattern(host, ".*") + ")$", ensure_ascii=False))
        if protocol or port or path or query:
            prefixes = []
            for scheme in ([protocol] if protocol else ["http", "https"]):
                authority = r"[^/?#]+"
                if port:
                    # pretty_url omits the default port, including explicitly supplied defaults.
                    authority = r"(?:\[[^\]]+\]|[^/:?#]+)"
                    if (scheme, port) not in (("http", "80"), ("https", "443")):
                        authority += ":" + port
                prefixes.append(scheme + "://" + authority)
            path_re = pattern(path, "[^?]*") if path else "/[^?]*"
            query_re = r"\?" + pattern(query, ".*") if query else r"(?:\?.*)?"
            url = "^(?:" + "|".join(prefixes) + ")(?-i:" + path_re + query_re + ")$"
            terms.append("~u " + json.dumps(url, ensure_ascii=False))
        rules.append(rule)
        if rule["enabled"]:
            expressions.append("( " + " & ".join(terms) + " )")
    return rules, " | ".join(expressions)
