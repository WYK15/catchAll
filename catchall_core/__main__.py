"""CLI entry point independent of the macOS desk launcher."""
import sys

from catchall_core import DEFAULT_STATE
from catchall_core.cli import main


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], DEFAULT_STATE))
