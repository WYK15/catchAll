"""Local catchAll inspection and control tools."""
from pathlib import Path

__version__ = "0.1.0-rc.1"
DEFAULT_STATE = Path.home() / "Library/Application Support/MacPacketLab"


class Problem(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
