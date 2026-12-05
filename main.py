"""Entry point for the CSV Inspector application."""

import sys

from csv_inspector.app import run


def main() -> int:
    """Launch the CSV Inspector application.

    Returns the application exit code.
    """
    return run()


if __name__ == "__main__":
    sys.exit(main())