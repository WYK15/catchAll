"""User-only, local, byte-mode named pipes on the CPython 3.12 IOCP loop."""
import asyncio
from asyncio.windows_utils import PipeHandle
import hashlib
import os

import pywintypes
import win32con
import win32file
import win32pipe
import win32security

from .security import attributes, user_sid

FIRST_INSTANCE = 0x00080000
REJECT_REMOTE_CLIENTS = 0x8
SECURITY_SQOS_PRESENT = 0x00100000


def address(state):
    key = hashlib.sha256(os.path.normcase(str(state)).encode()).hexdigest()[:32]
    return rf"\\.\pipe\catchall-{key}"


def exists(state):
    try:
        win32pipe.WaitNamedPipe(address(state), 1)
        return True
    except pywintypes.error as error:
        return error.winerror != 2


def streams(pipe, callback=None):
    # asyncio.start_serving_pipe cannot set a DACL or reject remote clients.
    # Isolate the two CPython IOCP hooks here and in Listener.accept.
    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader, callback)
    loop = asyncio.get_running_loop()
    transport = loop._make_duplex_pipe_transport(pipe, protocol)
    return reader, asyncio.StreamWriter(transport, protocol, reader, loop) if not callback else None


async def connect(state):
    while True:
        try:
            handle = win32file.CreateFile(
                address(state), win32con.GENERIC_READ | win32con.GENERIC_WRITE, 0, None,
                win32con.OPEN_EXISTING, win32con.FILE_FLAG_OVERLAPPED | SECURITY_SQOS_PRESENT, None)
            break
        except pywintypes.error as error:
            if error.winerror == 5:
                raise PermissionError from error
            if error.winerror != 231:  # ERROR_PIPE_BUSY
                raise OSError from error
            await asyncio.sleep(.02)
    try:
        owner = win32security.GetSecurityInfo(
            handle, win32security.SE_KERNEL_OBJECT, win32security.OWNER_SECURITY_INFORMATION)
        if owner.GetSecurityDescriptorOwner() != user_sid():
            raise PermissionError
    except pywintypes.error as error:
        raise PermissionError from error
    return streams(PipeHandle(int(handle.Detach())))


class Listener:
    def __init__(self, name, callback):
        self.name = name
        self.callback = callback
        self.pending = self.create(first=True)
        self.task = asyncio.create_task(self.accept())

    def create(self, first=False):
        flags = win32pipe.PIPE_ACCESS_DUPLEX | win32con.FILE_FLAG_OVERLAPPED
        if first:
            flags |= FIRST_INSTANCE
        try:
            handle = win32pipe.CreateNamedPipe(
                self.name, flags, REJECT_REMOTE_CLIENTS, 255, 65536, 65536, 0, attributes())
        except pywintypes.error as error:
            raise OSError from error
        return PipeHandle(int(handle.Detach()))

    async def accept(self):
        loop = asyncio.get_running_loop()
        while True:
            try:
                await loop._proactor.accept_pipe(self.pending)
            except ConnectionError:
                self.pending.close()
                self.pending = self.create()
                continue
            pipe, self.pending = self.pending, self.create()
            streams(pipe, self.callback)

    def close(self):
        self.task.cancel()
        self.pending.close()


async def listen(state, handle):
    return Listener(address(state), handle)
