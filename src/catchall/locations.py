"""Persistent host and URL rules for the capture desk."""
import re
from fnmatch import fnmatchcase

from .rule_store import load_rules, save_rules


def normalize(item, ssl):
    if not isinstance(item, dict) or not isinstance(item.get("enabled"), bool):
        raise ValueError("规则格式有误。")
    rule = {"enabled": item["enabled"]}
    for key in ("keyword", "port") if ssl else ("host", "port", "protocol", "path", "query"):
        value = item.get(key, "")
        if not isinstance(value, str) or len(value) > 2048 or any(ord(c) < 32 for c in value):
            raise ValueError("字段过长或包含控制字符。")
        rule[key] = value.strip()
    field = "keyword" if ssl else "host"
    host = rule[field] = rule[field].lower()
    if not re.fullmatch(r"[a-z0-9._*?-]{1,253}", host):
        raise ValueError("请输入域名或 IPv4，支持 * 和 ?，端口请单独填写。")
    port = rule["port"]
    if port:
        if not re.fullmatch("[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
            raise ValueError("端口范围为 1 到 65535。")
        rule["port"] = str(int(port))
    if ssl:
        rule["exclude"] = item.get("exclude", False)
        rule["match"] = item.get("match", "keyword")
        if not isinstance(rule["exclude"], bool) or rule["match"] not in ("keyword", "host"):
            raise ValueError("SSL 匹配方式有误。")
        if rule["match"] == "keyword" and host != "*" and ("*" in host or "?" in host):
            raise ValueError("通配符请使用 Host 匹配方式。")
    else:
        if rule["protocol"] not in ("", "http", "https"):
            raise ValueError("协议必须为 HTTP 或 HTTPS。")
        if rule["path"] and (not rule["path"].startswith("/") or "#" in rule["path"]):
            raise ValueError("Path 以 / 开头，查询参数请填在 Query 中。")
    return rule


def matches(pattern, value):
    # Only * and ? are metacharacters, including in paths with literal brackets.
    return fnmatchcase(value, pattern.replace("[", "[[]"))


class Locations:
    def __init__(self, path, *, ssl=False):
        self.path = path
        self.ssl = ssl
        self.version = 0
        data = load_rules(path, [])
        if isinstance(data, list):
            data = {"rules": data}
        self.update(data, persist=False)

    def update(self, data, *, persist=True):
        if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
            raise ValueError("规则格式有误。")
        if persist and data.get("version") != self.version:
            raise ValueError("规则已在其他窗口更新，请重新编辑。")
        enabled = data.get("enabled", True)
        mode = data.get("mode", "drop")
        if not isinstance(enabled, bool) or mode not in ("drop", "403"):
            raise ValueError("启用状态或阻断方式有误。")
        rules = []
        seen = set()
        for item in data["rules"]:
            rule = normalize(item, self.ssl)
            key = tuple(value for name, value in rule.items() if name != "enabled")
            if key in seen:
                raise ValueError("该规则已存在。")
            seen.add(key)
            rules.append(rule)
        config = {"enabled": enabled, "rules": rules}
        if not self.ssl:
            config["mode"] = mode
        if persist:
            save_rules(self.path, config)
            self.version += 1
        self.config = config
        self.active = [rule for rule in rules if enabled and rule["enabled"]]

    def candidates(self, host, address, port):
        names = ((host or "").lower(), address.lower())
        for rule in self.active:
            if rule["port"] and rule["port"] != str(port):
                continue
            if rule.get("match") == "keyword":
                if rule["keyword"] == "*" or any(rule["keyword"] in name for name in names):
                    yield rule
            elif any(name and matches(rule.get("keyword") or rule["host"], name) for name in names):
                yield rule

    def decrypt(self, host, address, port):
        included = False
        for rule in self.candidates(host, address, port):
            if rule["exclude"]:
                return False
            included = True
        return included

    def blocked(self, host, address, port, protocol, target=None):
        path, _, query = (target or "").partition("?")
        for rule in self.candidates(host, address, port):
            if rule["protocol"] and rule["protocol"] != protocol:
                continue
            if target is None and (rule["path"] or rule["query"]):
                continue
            if rule["path"] and not matches(rule["path"], path):
                continue
            if rule["query"] and not matches(rule["query"], query):
                continue
            return rule
