import json
import os
import socket
import time

from catchall import Problem
from catchall.platforms.unix import address, check_directory


def request(state, argv, timeout, body=None):
    if os.name != "posix":
        raise Problem("UNSUPPORTED_CAPABILITY", "当前平台仅支持离线查询。")
    connected = False
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(timeout + 10)
            path = address(state)
            check_directory(path.parent)
            if path.is_symlink():
                raise PermissionError
            client.connect(str(path))
            connected = True
            client.sendall(json.dumps(dict(version=1, args=argv, body=body)).encode() + b"\n")
            with client.makefile("rb") as reply:
                return json.loads(reply.readline())
    except PermissionError:
        raise Problem("PERMISSION_DENIED", "本地查询接口目录或权限异常。") from None
    except TimeoutError:
        raise Problem("SERVICE_TIMEOUT", "控制服务响应超时，请核对结果，勿自动重试写操作。") from None
    except (OSError, ValueError):
        if connected:
            raise Problem("RESULT_UNKNOWN", "连接中断，请核对结果，勿自动重试写操作。") from None
        raise Problem("SERVICE_NOT_RUNNING", "无法连接抓包台，请检查启动状态和 --state-dir。") from None


def wait_for_stop(state):
    for _ in range(100):
        if not address(state).exists():
            return
        time.sleep(.05)
    raise Problem("SERVICE_TIMEOUT", "已请求停止，未确认退出。")
