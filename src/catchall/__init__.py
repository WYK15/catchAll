"""Local catchAll inspection and control tools."""
from .platforms.state import default_state

__version__ = "0.1.0-rc.2"
DEFAULT_STATE = default_state()


class Problem(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
