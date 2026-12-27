"""CLI entry point independent of the macOS desk launcher."""
import sys

from catchall import DEFAULT_STATE
from catchall.cli.main import main


def entrypoint():
    return main(sys.argv[1:], DEFAULT_STATE)


if __name__ == "__main__":
    sys.exit(entrypoint())
