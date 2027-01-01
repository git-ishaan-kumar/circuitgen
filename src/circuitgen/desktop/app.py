"""Qt application lifecycle and platform appearance."""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from circuitgen import __version__

from .dialogs import FirstRunProviderDialog
from .theme import application_icon, apply_theme
from .window import MainWindow


def create_application(argv: list[str]) -> QApplication:
    existing = QApplication.instance()
    if existing is not None:
        if not isinstance(existing, QApplication):
            raise RuntimeError("The desktop requires a QApplication.")
        return existing

    if sys.platform == "win32":
        from ctypes import windll

        windll.shell32.SetCurrentProcessExplicitAppUserModelID("CircuitGen.Desktop")

    app = QApplication(argv)
    apply_theme(app)
    app.setWindowIcon(application_icon())
    app.setApplicationName("CircuitGen")
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(True)
    return app


def run(argv: list[str]) -> int:
    app = create_application(argv)
    window = MainWindow()
    app.aboutToQuit.connect(window.tasks.shutdown)
    window.show()
    try:
        preferences = window.recents.settings
        if not preferences.value(FirstRunProviderDialog.dismissed_key, False, type=bool):
            window._show_dialog("Provider setup", lambda: FirstRunProviderDialog(window, preferences))
        return app.exec()
    finally:
        window.tasks.shutdown()
