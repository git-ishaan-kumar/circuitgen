"""Entry point for the standalone graphical application."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from circuitgen.desktop import main
from circuitgen.desktop.app import create_application
from circuitgen.desktop.window import MainWindow


def smoke(output: Path, netlist: Path) -> int:
    """Exercise the packaged Qt platform, branding, and offline workspace."""
    from PySide6.QtCore import QTimer, qVersion

    app = create_application(sys.argv[:1])
    window = MainWindow()
    window.show()

    def verify(busy: bool) -> None:
        if busy:
            return
        document = window.document
        if not (window.isVisible() and not app.windowIcon().isNull() and document
                and document.validation.valid and document.svg
                and window.workspace.preview.source == document.source):
            app.exit(1)
            return
        output.write_text(json.dumps({
            "version": app.applicationVersion(),
            "qt": qVersion(),
            "platform": app.platformName(),
        }), encoding="utf-8")
        app.exit(0)

    def open_netlist() -> None:
        if not window.open_file(netlist):
            app.exit(1)

    window.tasks.busy_changed.connect(verify)
    QTimer.singleShot(0, open_netlist)
    QTimer.singleShot(45_000, lambda: app.exit(1))
    try:
        return app.exec()
    finally:
        window.tasks.shutdown()


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--bundle-smoke":
        sys.exit(smoke(Path(sys.argv[2]), Path(sys.argv[3])))
    sys.exit(main())
