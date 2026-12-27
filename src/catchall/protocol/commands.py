"""CLI declarations shared by the client and the socket server."""
import argparse

RULES = ("ssl", "block", "breakpoints")
ACTIONS = "list add update remove enable disable"
PERMISSIONS = ("capture", "save", *RULES, "traffic", "clear", "stop")


def configure(p, group, op):
    """Return True if no query options should be added."""
    p.set_defaults(permission=None)
    if op == "start":
        p.add_argument("--endpoint")
        p.add_argument("--browser", action=argparse.BooleanOptionalAction, help="打开本机配对页")
        p.add_argument("--standalone", action="store_true", help="独立模式，默认仅转发演示地址")
        scope = p.add_mutually_exclusive_group()
        scope.add_argument("--host", action="append", default=[], help="独立模式额外转发的域名或 IPv4，可重复指定")
        scope.add_argument("--all", action="store_true", help="独立模式转发全部 IPv4，并尝试解密 HTTPS")
        p.add_argument("--allow", choices=PERMISSIONS, action="append", default=[])
        p.add_argument("--traffic-host", action="append", default=[], help="允许编辑、放行或重放的完整主机名")
        p.add_argument("--confirm", action="store_true")
        return True
    if group in RULES:
        if op == "list":
            return True
        p.add_argument("--version", required=True, help="使用同组 list 返回的 version")
        if op in ("update", "remove"):
            p.add_argument("--index", required=True, type=int, help="从 1 开始")
        elif op in ("enable", "disable"):
            p.add_argument("--index", type=int, help="不指定则修改整组")
        if op in ("add", "update"):
            p.add_argument("--host", required=op == "add" and group != "breakpoints")
            p.add_argument("--port")
            if group == "ssl":
                p.add_argument("--match", choices=["host", "keyword"])
                p.add_argument("--exclude", action=argparse.BooleanOptionalAction)
            else:
                p.add_argument("--protocol", choices=["", "http", "https"])
                p.add_argument("--path")
                p.add_argument("--query")
            if group == "breakpoints":
                p.add_argument("--method", type=str.upper)
                p.add_argument("--stage", choices=["request", "response", "both"])
        if op == "mode":
            p.add_argument("mode", choices=["drop", "403"])
        permission = group
    elif op in ("pause", "resume") and group == "capture":
        permission = "capture"
    elif op in ("stop", "clear"):
        permission = op
        p.add_argument("--session", required=True, help="当前 status 的 session_id")
    elif op in ("edit", "resume", "replay"):
        permission = "traffic"
        p.add_argument("id")
        p.add_argument("--host", required=True)
        if op != "replay":
            p.add_argument("--stage", required=True, choices=["request"] if op == "edit" else ["request", "response"])
        if op == "edit":
            p.add_argument("--body-stdin", required=True, action="store_true", help="用标准输入替换暂停的请求正文")
    elif op == "save":
        permission = "save"
        p.add_argument("name", help="状态目录 captures 下的新 .mitm 文件名")
    else:
        return False
    p.set_defaults(permission=permission)
    p.add_argument("--confirm", action="store_true", help="确认执行本次已授权操作")
    return op != "save"
