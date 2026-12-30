"""Optional Qt desktop entry point."""
from __future__ import annotations

import sys


def main() -> int:
    try:
        import PySide6
    except ModuleNotFoundError as exc:
        if exc.name != "PySide6":
            raise
        print("Install desktop support with: python -m pip install circuitgen[desktop]",
              file=sys.stderr)
        return 1
    from .app import run

    return run(sys.argv)
