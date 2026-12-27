from copy import deepcopy

from mitmproxy import http

from catchall import Problem
from catchall.analysis.records import safe_path
from catchall.engine.replay import replay_flow
from catchall.protocol.commands import RULES
from catchall.sessions.writer import export_session

from .audit import audit


def modify(data, a):
    rules = data["rules"]
    index = getattr(a, "index", None)
    if index is not None and not 1 <= index <= len(rules):
        raise Problem("INVALID_ARGUMENT", "规则序号越界。")
    if a.op == "remove":
        del rules[index-1]
    elif a.op in ("enable", "disable"):
        target = data if index is None else rules[index-1]
        target["enabled"] = a.op == "enable"
    elif a.op == "mode":
        data["mode"] = a.mode
    else:
        if a.op == "add":
            rule = {"enabled": True}
            if a.group == "ssl":
                rule["match"] = "host"
            if a.group == "breakpoints":
                rule.update(request=True, response=False)
            rules.append(rule)
        else:
            rule = rules[index-1]
        for field in ("host", "port", "match", "exclude", "method", "protocol", "path", "query"):
            value = getattr(a, field, None)
            if value is not None:
                key = "keyword" if a.group == "ssl" and field == "host" else field
                rule[key] = value
        if getattr(a, "stage", None):
            rule.update(request=a.stage != "response", response=a.stage != "request")


def rule_group(control, a):
    if not control.log:
        raise Problem("UNSUPPORTED_CAPABILITY", "规则管理需要完整抓包台。")
    settings = {"ssl": control.log.ssl, "block": control.log.blocks}.get(a.group)

    def read():
        if settings is None:
            return control.desk.breakpoints({"action": "get"})
        return dict(settings.config, version=settings.version)

    def revision(data):
        return f"{control.instance}:{a.group}:{data['version']}"

    data = deepcopy(read())
    if a.op != "list":
        if a.version != revision(data) or data.get("manual"):
            raise Problem("VERSION_CONFLICT", "规则已改变或正在使用手写断点，请重新查看。")
        modify(data, a)
        try:
            if settings is None:
                control.desk.breakpoints(dict(data, action="set"))
            else:
                settings.update(data)
                control.log.reconnect()
        except ValueError as e:
            raise Problem("RULE_REJECTED", str(e)) from None
        data = deepcopy(read())
    data["version"] = revision(data)
    for i, rule in enumerate(data["rules"], 1):
        rule["index"] = i
        if rule.get("query"):
            rule["query"] = "[redacted]"
        if rule.get("path"):
            rule["path"] = safe_path(rule["path"])
    return data


def traffic(control, a, body):
    f = control.view.get_by_id(a.id)
    if not isinstance(f, http.HTTPFlow):
        raise Problem("FLOW_NOT_FOUND", "未找到 HTTP 请求。")
    host = f.request.host.lower()
    if host not in control.traffic_hosts or a.host.lower() != host or f.request.pretty_host.lower() != host:
        raise Problem("PERMISSION_DENIED", "目标主机与启动授权或当前请求不一致。")
    if a.op == "replay":
        if f.intercepted or not (f.response or f.error) or (control.log and not control.log.recording()):
            raise Problem("FLOW_STATE", "请在录制开启时选择已结束的请求。")
        try:
            return dict(original_id=f.id, replay_id=replay_flow(control.master, f))
        except ValueError:
            raise Problem("FLOW_STATE", "引擎不允许重放该记录。") from None
    stage = "response" if f.response else "request"
    if not f.intercepted or stage != a.stage:
        raise Problem("FLOW_STATE", "请求未暂停或暂停阶段已改变。")
    if a.op == "edit":
        if stage != "request" or not isinstance(body, str) or len(body.encode()) > 8192:
            raise Problem("INVALID_ARGUMENT", "仅支持修改暂停中的请求正文，最多 8192 字节。")
        f.backup()
        f.request.content = body.encode()
    else:
        f.resume()
    control.view.update([f])
    return dict(id=f.id, pending=f.intercepted, stage=stage)


def apply(control, a, body):
    if a.group in RULES:
        return rule_group(control, a)
    if a.permission == "traffic":
        return traffic(control, a, body)
    if a.op == "save":
        return export_session(control, a)
    if a.op in ("stop", "clear"):
        if a.session != control.session:
            raise Problem("MARK_EXPIRED", "当前会话已改变，请重新查看 status。")
        if a.op == "stop":
            return dict(stop_requested=True)
        if any(f.intercepted for f in control.view.resolve("@all")):
            raise Problem("FLOW_STATE", "请先处理暂停中的记录。")
        control.view.clear()
        control.master.events.clear()
        return dict(session_id=control.session)
    if a.permission == "capture" and control.log:
        control.log.options.update(desk_recording=a.op == "resume")
        return dict(recording=control.log.recording())
    raise Problem("UNSUPPORTED_CAPABILITY", "当前启动模式不支持该操作。")


def perform(control, a, body):
    if not a.permission:
        return rule_group(control, a)
    name = a.group if a.group == a.op else f"{a.group}.{a.op}"
    try:
        if not a.confirm or a.permission not in control.permissions:
            raise Problem("PERMISSION_DENIED", "未开放对应权限或未确认本次操作。")
        audit(control, name, "requested")
        result = apply(control, a, body)
    except Problem as e:
        audit(control, name, e.code)
        raise
    except Exception:
        audit(control, name, "failed")
        raise
    audit(control, name, "ok")
    return result
