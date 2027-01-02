"""Optional Qt desktop entry point."""
from __future__ import annotations

import sys


def main() -> int:
    try:
        import PySide6
    except ModuleNotFoundError as exc:
        if exc.name != "PySide6":
            raise
        message = "Install desktop support with: python -m pip install circuitgen[desktop]"
        if sys.platform == "win32" and sys.stderr is None:
            from ctypes import windll

            windll.user32.MessageBoxW(None, message, "CircuitGen", 0x10)
        else:
            print(message, file=sys.stderr)
        return 1
    from .app import run

    return run(sys.argv)
