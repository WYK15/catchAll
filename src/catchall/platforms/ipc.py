"""Single local transport selected by the host, with no TCP fallback."""
import os

if os.name == "nt":
    from .windows import connect, exists, listen
else:
    from .unix import connect, exists, listen

__all__ = ["connect", "exists", "listen"]
