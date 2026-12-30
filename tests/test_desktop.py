"""Headless checks for the optional Qt desktop shell."""
import os
from pathlib import Path
import subprocess
import sys
from threading import Event, get_ident

import pytest

from circuitgen.desktop.document import open_document

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "led.json"


def test_desktop_reports_missing_qt():
    result = subprocess.run(
        [sys.executable, "-c",
         "import sys; sys.modules['PySide6'] = None; "
         "import circuitgen.cli; from circuitgen.desktop import main; sys.exit(main())"],
        capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 1
    assert "pip install circuitgen[desktop]" in result.stderr


def test_document_load_uses_engine():
    document = open_document(EXAMPLE)
    assert document.path == EXAMPLE
    assert document.validation.valid
    assert document.validation.electrical_report.ok
    assert len(document.netlist["components"]) == 3


@pytest.fixture(scope="module")
def application():
    if os.environ.get("CIRCUITGEN_REQUIRE_QT"):
        import PySide6.QtWidgets
    else:
        pytest.importorskip("PySide6.QtWidgets")
    from circuitgen.desktop.app import create_application

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("QT_QPA_PLATFORM", "offscreen")
        app = create_application([])
        assert create_application([]) is app
        yield app


@pytest.fixture
def qt_app(application, monkeypatch, tmp_path):
    monkeypatch.setenv("CIRCUITGEN_CONFIG_DIR", str(tmp_path / "config"))
    return application


def wait_until(predicate):
    from PySide6.QtTest import QTest

    for _ in range(300):
        if predicate():
            return
        QTest.qWait(10)
    pytest.fail("Qt operation did not finish")


def test_desktop_event_loop(qt_app):
    from PySide6.QtCore import QTimer
    from circuitgen.desktop.app import run

    QTimer.singleShot(0, qt_app.quit)
    assert run([]) == 0


def test_window_opens_netlist_and_preserves_it_on_error(qt_app, tmp_path):
    from circuitgen.desktop.window import MainWindow

    window = MainWindow()
    window.show()
    try:
        assert window.isVisible()
        assert not qt_app.windowIcon().isNull()
        assert not window.windowIcon().isNull()
        assert window.document_title.text() == "No netlist open"
        assert window.open_file(EXAMPLE)
        wait_until(lambda: not window.tasks.busy)
        assert window.document.path == EXAMPLE
        assert window.document_title.text() == EXAMPLE.name
        assert "3 components" in window.summary.text()
        document = window.document
        assert window.open_file(tmp_path / "missing.json")
        wait_until(lambda: not window.tasks.busy)
        assert window.document is document
        assert "missing.json" in window.statusBar().currentMessage()
    finally:
        window.tasks.shutdown()
        window.close()
    assert not window.isVisible()


def test_worker_runs_off_thread_and_blocks_close_while_busy(qt_app):
    from circuitgen.desktop.window import MainWindow

    window = MainWindow()
    received = []
    worker_threads = []
    release = Event()

    def operation():
        worker_threads.append(get_ident())
        if not release.wait(5):
            raise RuntimeError("Test did not release the worker")
        return 42

    window.tasks.succeeded.disconnect(window._show_document)
    window.tasks.succeeded.connect(lambda value: received.append((value, get_ident())))
    window.show()
    try:
        assert window.tasks.start(operation)
        assert not window.tasks.start(operation)
        assert not window.close()
        assert window.isVisible()
        assert not window.open_button.isEnabled()
        release.set()
        wait_until(lambda: not window.tasks.busy)
        assert worker_threads and worker_threads[0] != get_ident()
        assert received == [(42, get_ident())]
    finally:
        release.set()
        window.tasks.shutdown()
        window.close()

def test_welcome_actions(qt_app, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from circuitgen.desktop.dialogs import HelpDialog, OperationDialog, SettingsDialog
    from circuitgen.desktop.window import MainWindow

    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(EXAMPLE), ""))
    window = MainWindow()
    window.show()
    try:
        assert window.pages.currentWidget() is window.welcome
        assert window.welcome.empty.isVisible()
        for action, dialog_type in (
            ("Generate", OperationDialog), ("Settings", SettingsDialog), ("Help", HelpDialog),
        ):
            window.welcome.action.emit(action)
            dialog = window.dialogs[action]
            assert isinstance(dialog, dialog_type)
            window.welcome.action.emit(action)
            assert window.dialogs[action] is dialog
            dialog.close()
            assert action not in window.dialogs

        window.welcome.action.emit("Edit")
        wait_until(lambda: "Edit" in window.dialogs and not window.tasks.busy)
        assert window.dialogs["Edit"].source == EXAMPLE
        window.dialogs["Edit"].close()

        window._show_welcome()
        window.welcome.action.emit("Validate")
        wait_until(lambda: "Validate" in window.dialogs and not window.tasks.busy)
        assert "Netlist structure is valid" in window.dialogs["Validate"].viewer.toPlainText()
        window.dialogs["Validate"].close()

        window._show_welcome()
        window.welcome.action.emit("Render")
        wait_until(lambda: "Schematic" in window.dialogs and not window.tasks.busy)
        assert window.dialogs["Schematic"].preview.isVisible()
    finally:
        from PySide6.QtCore import QCoreApplication, QEvent

        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_recents_persist_reorder_and_reopen(qt_app, tmp_path, monkeypatch):
    from circuitgen.desktop.window import MainWindow

    first, second = (tmp_path / name for name in ("first.json", "second.json"))
    for path in (first, second):
        path.write_bytes(EXAMPLE.read_bytes())
    window = MainWindow()
    try:
        for path in (first, second, first):
            assert window.open_file(path)
            wait_until(lambda: not window.tasks.busy)
        assert [p for p, _ in window.recents.entries()] == [first, second]
    finally:
        window.close()

    reopened = MainWindow()
    reopened.show()
    try:
        assert reopened.welcome.list.count() == 2
        item = reopened.welcome.list.item(0)
        from PySide6.QtCore import Qt

        assert "3 components" in item.data(Qt.ItemDataRole.AccessibleTextRole)
        reopened.welcome.list.itemWidget(item).click()
        wait_until(lambda: not reopened.tasks.busy)
        assert reopened.document.path == first
        assert reopened.pages.currentWidget() is not reopened.welcome

        reopened._show_welcome()
        second.unlink()
        reopened.welcome.list.itemActivated.emit(reopened.welcome.list.item(1))
        wait_until(lambda: not reopened.tasks.busy)
        assert reopened.pages.currentWidget() is reopened.welcome
        assert "second.json" in reopened.statusBar().currentMessage()
        second.write_text("{broken", encoding="utf-8")
        reopened.welcome.list.itemActivated.emit(reopened.welcome.list.item(1))
        wait_until(lambda: not reopened.tasks.busy)
        assert reopened.document.path == first
        assert reopened.pages.currentWidget() is reopened.welcome

        def inaccessible(path):
            raise PermissionError(f"Access denied: {path.name}")

        with monkeypatch.context() as patch:
            patch.setattr("circuitgen.desktop.window.open_document", inaccessible)
            reopened.welcome.list.itemActivated.emit(reopened.welcome.list.item(1))
            wait_until(lambda: not reopened.tasks.busy)
        assert "Access denied" in reopened.statusBar().currentMessage()
        assert reopened.pages.currentWidget() is reopened.welcome

        reopened.welcome.list.setCurrentRow(1)
        reopened.welcome.remove_shortcut.activated.emit()
        assert [p for p, _ in reopened.recents.entries()] == [first]
        assert second.exists()
        reopened.welcome.clear.click()
        assert reopened.welcome.empty.isVisible()
        assert not reopened.recents.entries()
        assert first.exists()
    finally:
        reopened.close()


def test_welcome_theme_and_small_window(qt_app):
    from PySide6.QtGui import QPalette
    from circuitgen.desktop.window import MainWindow

    window = MainWindow()
    window.show()
    try:
        dark_icon = window.brand_mark.pixmap().toImage()
        os_icon = window.windowIcon().cacheKey()
        assert qt_app.palette().color(QPalette.ColorRole.Window).name() == "#111111"
        window.menuBar().actions()[1].menu().actions()[0].trigger()
        assert qt_app.palette().color(QPalette.ColorRole.Window).name() == "#ffffff"
        assert window.brand_mark.pixmap().toImage() != dark_icon
        assert window.windowIcon().cacheKey() == os_icon
        window.resize(window.minimumSize())
        qt_app.processEvents()
        assert not window.centralWidget().horizontalScrollBar().isVisible()
        assert window.welcome.action_rows[0].isVisible()
        assert [action.text() for action in window.menuBar().actions()[0].menu().actions()] == ["&Quit"]
        assert window.theme_action.text() == "Switch to dark theme"
        assert not window.theme_action.isCheckable()
        assert not window.welcome.clear.isEnabled()
        from circuitgen import __version__
        from PySide6.QtWidgets import QLabel

        assert f"v{__version__}" in [label.text() for label in window.statusBar().findChildren(QLabel)]
    finally:
        window._set_dark_theme(True)
        window.close()

def test_generate_and_edit_dialog_use_engine_and_save(qt_app, tmp_path, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QFileDialog
    from circuitgen import render
    from circuitgen.desktop.window import MainWindow
    from circuitgen.tui.services.config import AppConfig, ConfigService

    document = open_document(EXAMPLE)
    data = document.netlist
    proposal = SimpleNamespace(netlist=data, changes=(), svg=render(data),
                               electrical_report=document.validation.electrical_report)
    generate = Mock(return_value=proposal)
    edit = Mock(return_value=proposal)
    monkeypatch.setattr(AppConfig, "generate", generate)
    monkeypatch.setattr("circuitgen.desktop.dialogs.edit", edit)
    monkeypatch.setattr("circuitgen.desktop.dialogs.CredentialService.resolve_key",
                        lambda provider: ("test-key", "test"))
    monkeypatch.setattr(ConfigService, "load", lambda: AppConfig(
        default_provider="gemini", explicit_model="test-model"
    ))
    source = tmp_path / "original.json"
    source.write_bytes(EXAMPLE.read_bytes())
    output = tmp_path / "edited.json"
    window = MainWindow()
    window.show()
    try:
        window.welcome.action.emit("Generate")
        dialog = window.dialogs["Generate"]
        dialog.prompt.setPlainText("A battery and LED circuit")
        dialog.submit.click()
        wait_until(lambda: not dialog.tasks.busy)
        generate.assert_called_once()
        assert dialog.preview_button.isEnabled()
        dialog.preview_button.click()
        assert not window.dialogs["Schematic"].preview.pixmap().isNull()
        window.dialogs["Schematic"].close()
        dialog.close()

        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), ""))
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(source), ""))
        window.welcome.action.emit("Edit")
        wait_until(lambda: not window.tasks.busy)
        dialog = window.dialogs["Edit"]
        dialog.prompt.setPlainText("Change the resistor value")
        dialog.submit.click()
        wait_until(lambda: not dialog.tasks.busy)
        edit.assert_called_once()
        assert dialog.save.isEnabled()
        dialog.save.click()
        assert "preserve the original" in dialog.status.text()
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(output), ""))
        dialog.save.click()
        wait_until(lambda: not window.tasks.busy)
        assert window.document.path == output
        assert source.read_bytes() == EXAMPLE.read_bytes()
    finally:
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
