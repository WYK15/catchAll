import json
import asyncio
import time

from catchall import Problem
from catchall.platforms.ipc import connect, exists


def request(state, argv, timeout, body=None):
    return asyncio.run(exchange(state, argv, timeout, body))


async def exchange(state, argv, timeout, body):
    connected = False
    try:
        async with asyncio.timeout(timeout + 10):
            reader, writer = await connect(state)
            connected = True
            try:
                writer.write(json.dumps(dict(version=1, args=argv, body=body)).encode() + b"\n")
                await writer.drain()
                # Replies can exceed StreamReader's 64 KiB line limit.
                reply = bytearray()
                while chunk := await reader.read(65536):
                    reply.extend(chunk)
                    if reply.endswith(b"\n"):
                        return json.loads(reply)
                raise ConnectionError
            finally:
                writer.close()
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
        if not exists(state):
            return
        time.sleep(.05)
    raise Problem("SERVICE_TIMEOUT", "已请求停止，未确认退出。")
