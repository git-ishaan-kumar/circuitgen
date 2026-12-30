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
        assert window.welcome.isVisible()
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
        wait_until(lambda: not window.tasks.busy)
        assert window.workspace.diagnostics.details.isVisible()
        assert "Structure passed" in window.workspace.diagnostics.toggle.text()

        window._show_welcome()
        window.welcome.action.emit("Render")
        wait_until(lambda: not window.tasks.busy)
        assert window.workspace.preview.isVisible()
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
        assert reopened.workspace.isVisible()

        reopened._show_welcome()
        second.unlink()
        reopened.welcome.list.itemActivated.emit(reopened.welcome.list.item(1))
        wait_until(lambda: not reopened.tasks.busy)
        assert reopened.welcome.isVisible()
        assert "second.json" in reopened.statusBar().currentMessage()
        second.write_text("{broken", encoding="utf-8")
        reopened.welcome.list.itemActivated.emit(reopened.welcome.list.item(1))
        wait_until(lambda: not reopened.tasks.busy)
        assert reopened.document.path == first
        assert reopened.welcome.isVisible()

        def inaccessible(path, **kwargs):
            raise PermissionError(f"Access denied: {path.name}")

        with monkeypatch.context() as patch:
            patch.setattr("circuitgen.desktop.window.open_document", inaccessible)
            reopened.welcome.list.itemActivated.emit(reopened.welcome.list.item(1))
            wait_until(lambda: not reopened.tasks.busy)
        assert "Access denied" in reopened.statusBar().currentMessage()
        assert reopened.welcome.isVisible()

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
        assert window.view_menu.menuAction() in window.menuBar().actions()
        assert window.theme_action in window.view_menu.actions()
        window.theme_action.trigger()
        assert qt_app.palette().color(QPalette.ColorRole.Window).name() == "#ffffff"
        assert window.brand_mark.pixmap().toImage() != dark_icon
        assert window.windowIcon().cacheKey() == os_icon
        window.resize(window.minimumSize())
        qt_app.processEvents()
        assert not window.welcome_page.horizontalScrollBar().isVisible()
        assert window.welcome.action_rows[0].isVisible()
        assert not window.save_action.isEnabled()
        assert window.new_action.isEnabled() and window.open_action.isEnabled()
        assert window.file_menu.menuAction() in window.menuBar().actions()
        assert window.file_menu.actions()[-1].text() == "&Quit"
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


def test_document_validation_precedes_render_and_save(monkeypatch, tmp_path):
    from circuitgen.desktop import document

    def unexpected_render(*args, **kwargs):
        pytest.fail("Invalid inputs must not reach layout")

    monkeypatch.setattr(document, "render", unexpected_render)
    path = tmp_path / "source.json"
    path.write_text("original", encoding="utf-8")
    for source, message in [
        ('{\n  broken', "line 2"),
        ('{"components": [], "components": []}', "Duplicate JSON field"),
        (EXAMPLE.read_text(encoding="utf-8").replace("V1.p", "V1.x"), "Unknown terminal"),
    ]:
        result = document.check_document(path, source, draw=True)
        assert not result.validation.valid
        assert message in result.validation.errors[0]
        assert result.validation.electrical_report is None
        assert not result.svg
        assert not document.save_document(path, source, overwrite=True).validation.valid
        assert path.read_text(encoding="utf-8") == "original"


def test_save_preserves_input_and_allows_erc_findings(tmp_path):
    from circuitgen.desktop.document import save_document

    source = EXAMPLE.with_name("erc_issues.json").read_text(encoding="utf-8").replace("330Ω", "4k7")
    path = tmp_path / "circuit.json"
    result = save_document(path, source, overwrite=False)
    assert result.validation.electrical_report.errors
    assert path.read_bytes() == source.encode("utf-8")
    with pytest.raises(FileExistsError):
        save_document(path, source + " ", overwrite=False)
    assert open_document(path).netlist == result.netlist


def test_open_and_save_accept_utf8_bom(tmp_path):
    from circuitgen.desktop.document import save_document

    source = EXAMPLE.read_text(encoding="utf-8")
    path = tmp_path / "bom.json"
    path.write_bytes(b"\xef\xbb\xbf" + source.encode("utf-8"))
    document = open_document(path)
    assert document.validation.valid
    assert document.source == source
    # The BOM on disk is not an external edit; saving writes plain UTF-8.
    edited = source.replace("360", "470")
    save_document(path, edited, overwrite=True, original=document.source)
    assert path.read_bytes() == edited.encode("utf-8")


@pytest.mark.parametrize("moved", [False, True], ids=["deleted", "moved"])
def test_save_after_file_deleted_or_moved_is_clear(tmp_path, moved):
    from circuitgen.desktop.document import save_document

    source = EXAMPLE.read_text(encoding="utf-8")
    path = tmp_path / "circuit.json"
    path.write_text(source, encoding="utf-8")
    document = open_document(path)
    if moved:
        path.rename(tmp_path / "elsewhere.json")
    else:
        path.unlink()
    with pytest.raises(ValueError, match="deleted or moved.*Save as"):
        save_document(path, source.replace("360", "470"), overwrite=True, original=document.source)
    assert not path.exists()


def test_save_after_external_non_utf8_edit_is_clear(tmp_path):
    from circuitgen.desktop.document import save_document

    source = EXAMPLE.read_text(encoding="utf-8")
    path = tmp_path / "circuit.json"
    path.write_text(source, encoding="utf-8")
    document = open_document(path)
    external = b'{"components": "\xff"}'
    path.write_bytes(external)
    with pytest.raises(ValueError, match="changed on disk.*no longer valid UTF-8.*Save as"):
        save_document(path, source.replace("360", "470"), overwrite=True, original=document.source)
    assert path.read_bytes() == external


@pytest.fixture
def window(qt_app):
    from circuitgen.desktop.window import MainWindow

    window = MainWindow()
    window.show()
    try:
        yield window
    finally:
        window.tasks.shutdown()
        window.workspace.editor.document().setModified(False)
        window.close()
        window.deleteLater()
        qt_app.processEvents()


def test_welcome_validate_opens_diagnostics_without_layout(window, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from circuitgen.desktop import document

    example = EXAMPLE.with_name("erc_issues.json")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(example), ""))
    monkeypatch.setattr(document, "render", lambda *_: pytest.fail("Unexpected layout"))
    window.welcome.action.emit("Validate")
    wait_until(lambda: not window.tasks.busy)
    workspace = window.workspace
    checks = workspace.diagnostics
    assert window.path == example
    assert workspace.editor.source() == example.read_text(encoding="utf-8")
    assert workspace.preview.source is None
    assert checks.details.isVisible()
    assert "Structure passed" in checks.toggle.text()
    assert "1 error" in checks.toggle.text()
    assert "CONFLICTING_VOLTAGE_SOURCES" in checks.details.toPlainText()
    assert "V1, V2" in checks.details.toPlainText()
    assert "Warning" in checks.details.toPlainText()
    checks.toggle.click()
    assert not checks.details.isVisible()
    window.validate_action.trigger()
    wait_until(lambda: not window.tasks.busy)
    assert checks.details.isVisible()


def test_workspace_preview_format_undo_and_shortcuts(window, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QFileDialog

    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(EXAMPLE), ""))
    window.welcome.action.emit("Render")
    wait_until(lambda: not window.tasks.busy)
    workspace = window.workspace
    editor = workspace.editor
    preview = workspace.preview
    original = EXAMPLE.read_text(encoding="utf-8")
    assert preview.isVisible() and preview.source == original
    assert window.document.validation.model.nets["SUPPLY"] == ("V1.p", "R1.a")
    assert "R1" in window.document.svg
    initial = preview.transform().m11()
    workspace.zoom_in.trigger()
    assert preview.transform().m11() > initial
    workspace.fit.trigger()
    assert preview.transform().m11() == pytest.approx(initial)
    workspace.hide_editor.trigger()
    assert not editor.isVisible()
    workspace.hide_editor.trigger()
    assert editor.isVisible()
    window._set_dark_theme(False)
    assert preview.source == original and not editor.document().isModified()
    window._set_dark_theme(True)

    ctrl = Qt.KeyboardModifier.ControlModifier
    QTest.keyClick(editor, Qt.Key.Key_F, ctrl | Qt.KeyboardModifier.ShiftModifier)
    assert editor.source() != original
    assert editor.document().isModified()
    assert workspace.stale.isVisible()
    assert not workspace.diagnostics.toggle.isEnabled()
    assert "*" in window.windowTitle()
    editor.undo()
    assert editor.source() == original
    assert not editor.document().isModified()
    assert not workspace.stale.isVisible()
    editor.replace_source(original.replace("360 Ω", "470 Ω"))
    QTest.keyClick(editor, Qt.Key.Key_Return, ctrl)
    wait_until(lambda: not window.tasks.busy)
    assert preview.source == editor.source()
    assert "470" in window.document.svg
    assert not workspace.stale.isVisible()
    assert editor.document().isModified()


def test_undo_back_to_checked_source_restores_diagnostics_and_summary(window):
    assert window.open_file(EXAMPLE)
    wait_until(lambda: not window.tasks.busy)
    workspace = window.workspace
    editor = workspace.editor
    original = editor.source()
    assert workspace.diagnostics.toggle.isEnabled()
    assert "Structure passed" in workspace.diagnostics.toggle.text()
    assert "3 components" in window.summary.text()

    editor.replace_source(original.replace("360", "470"))
    assert not workspace.diagnostics.toggle.isEnabled()
    assert window.summary.text() == ""
    assert workspace.stale.isVisible()

    editor.undo()
    assert editor.source() == original
    assert workspace.diagnostics.toggle.isEnabled()
    assert "Structure passed" in workspace.diagnostics.toggle.text()
    assert "3 components" in window.summary.text()
    assert not workspace.stale.isVisible()

    editor.redo()
    assert not workspace.diagnostics.toggle.isEnabled()
    assert window.summary.text() == ""
    editor.undo()
    assert workspace.diagnostics.toggle.isEnabled()
    assert "3 components" in window.summary.text()


def test_format_with_hidden_editor_keeps_focus_out_of_hidden_pane(window, qt_app):
    assert window.open_file(EXAMPLE)
    wait_until(lambda: not window.tasks.busy)
    workspace = window.workspace
    workspace.hide_editor.trigger()
    assert not workspace.editor.isVisible()
    workspace.preview.setFocus()
    qt_app.processEvents()
    assert qt_app.focusWidget() is workspace.preview

    window.format_action.trigger()
    qt_app.processEvents()
    assert not workspace.editor.isVisible()
    assert qt_app.focusWidget() is not workspace.editor
    assert workspace.editor.source() != EXAMPLE.read_text(encoding="utf-8")


def test_preview_zoom_ignores_zero_delta_and_clamps_by_direction(window, qt_app):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent

    preview = window.workspace.preview
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
           '<rect width="10" height="10"/></svg>')
    assert preview.show_schematic("source", svg)
    fitted = preview.transform().m11()
    assert preview._fit

    # Zero vertical delta (e.g. a horizontal wheel) changes nothing.
    event = QWheelEvent(
        QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(120, 0),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase, False,
    )
    preview.wheelEvent(event)
    assert not event.isAccepted()
    assert preview._fit
    assert preview.transform().m11() == fitted
    preview.zoom(1.0)
    assert preview._fit
    assert preview.transform().m11() == fitted

    # Fit can land beyond the manual range; zooming must not reverse.
    preview.resetTransform()
    preview.scale(20, 20)
    preview.zoom(1.25)
    assert preview.transform().m11() == pytest.approx(20)
    preview.zoom(0.8)
    assert preview.transform().m11() == pytest.approx(16)

    preview.resetTransform()
    preview.scale(0.01, 0.01)
    preview.zoom(0.8)
    assert preview.transform().m11() == pytest.approx(0.01)
    preview.zoom(1.25)
    assert preview.transform().m11() == pytest.approx(0.0125)


def test_format_rejects_nested_lone_surrogate_without_rewriting_source(window):
    window.new_document()
    editor = window.workspace.editor
    source = r'{"components":[{"id":"D1","type":"led","pins":["\ud800"]}],"nets":[]}'
    editor.replace_source(source)
    window.format_action.trigger()
    wait_until(lambda: not window.tasks.busy)
    assert editor.source() == source
    checks = window.workspace.diagnostics
    assert "Structure failed" in checks.toggle.text()
    assert "lone surrogate" in checks.details.toPlainText()


def test_workspace_bad_json_is_editable_and_safe_to_display(window, tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{\n  broken\n}", encoding="utf-8")
    assert window.open_file(path)
    wait_until(lambda: not window.tasks.busy)
    editor = window.workspace.editor
    checks = window.workspace.diagnostics
    assert editor.textCursor().blockNumber() == 1
    assert "line 2" in checks.details.toPlainText()
    assert "skipped" in checks.toggle.text()
    editor.replace_source(EXAMPLE.read_text(encoding="utf-8").replace("V1.p", "<b>foo</b>"))
    window.validate_action.trigger()
    wait_until(lambda: not window.tasks.busy)
    assert "<b>foo</b>" in checks.details.toPlainText()
    assert "Structure failed" in checks.toggle.text()
    assert window.workspace.preview.source is None


def test_render_error_keeps_validation_and_editor(window, monkeypatch):
    from circuitgen import NetlistRenderError

    def fail_layout(data):
        raise NetlistRenderError("No route found", data)

    monkeypatch.setattr("circuitgen.desktop.document.render", fail_layout)
    assert window.open_file(EXAMPLE)
    wait_until(lambda: not window.tasks.busy)
    view = window.workspace
    assert view.editor.source() == EXAMPLE.read_text(encoding="utf-8")
    assert view.preview.source is None
    assert "Structure passed" in view.diagnostics.toggle.text()
    assert "No route found" in view.diagnostics.details.toPlainText()
    assert window.save_action.isEnabled()


def test_edit_during_render_discards_late_result(window, monkeypatch):
    from circuitgen import render

    release = Event()

    def slow_render(data):
        if not release.wait(5):
            raise RuntimeError("Worker not released")
        return render(data)

    monkeypatch.setattr("circuitgen.desktop.document.render", slow_render)
    window.new_action.trigger()
    workspace = window.workspace
    source = EXAMPLE.read_text(encoding="utf-8")
    workspace.editor.replace_source(source)
    window.render_action.trigger()
    try:
        assert window.tasks.busy and not workspace.editor.isReadOnly()
        assert not window.save_action.isEnabled()
        workspace.editor.replace_source(source.replace("360", "470"))
    finally:
        release.set()
    wait_until(lambda: not window.tasks.busy)
    assert "470" in workspace.editor.source()
    assert workspace.preview.source is None
    assert not workspace.diagnostics.toggle.isEnabled()
    assert "changed" in window.statusBar().currentMessage()


def test_save_as_and_save_before_open(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    target = tmp_path / "saved.json"
    monkeypatch.setattr(QFileDialog, "exec", lambda self: True)
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda self: [str(target)])
    window.new_action.trigger()
    editor = window.workspace.editor
    source = EXAMPLE.read_text(encoding="utf-8").replace("red", "red\u00a0🔌")
    editor.replace_source(source)
    window.save_as_action.trigger()
    wait_until(lambda: not window.tasks.busy)
    assert window.path == target
    assert target.read_bytes() == source.encode("utf-8")
    assert not editor.document().isModified()
    assert window.workspace.preview.source is None
    editor.replace_source(source.replace("360", "470"))
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Save)
    window.open_file(EXAMPLE)
    wait_until(lambda: not window.tasks.busy)
    assert "470" in target.read_text(encoding="utf-8")
    assert window.path == EXAMPLE
    assert "360" in editor.source()
    assert not editor.document().isUndoAvailable()


def test_cancel_or_failed_save_never_discards_edits(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    answer = QMessageBox.StandardButton
    window.new_document()
    editor = window.workspace.editor
    editor.replace_source(EXAMPLE.read_text(encoding="utf-8"))
    monkeypatch.setattr(QMessageBox, "question", lambda *_: answer.Cancel)
    assert not window.close()
    assert not window.open_file(EXAMPLE)
    monkeypatch.setattr(QMessageBox, "question", lambda *_: answer.Save)
    monkeypatch.setattr(QFileDialog, "exec", lambda self: False)
    assert not window.close()
    assert editor.document().isModified()
    monkeypatch.setattr(QFileDialog, "exec", lambda self: True)
    missing = tmp_path / "missing" / "draft.json"
    monkeypatch.setattr(QFileDialog, "selectedFiles", lambda self: [str(missing)])
    window.open_file(EXAMPLE)
    wait_until(lambda: not window.tasks.busy)
    assert window.path is None and editor.document().isModified()
    editor.replace_source("{")
    assert not window.close()
    wait_until(lambda: not window.tasks.busy)
    assert editor.source() == "{" and not missing.exists()
    assert window.isVisible()
    monkeypatch.setattr(QMessageBox, "question", lambda *_: answer.Discard)
    assert window.close()


def test_save_does_not_replace_external_edits(window, tmp_path):
    file = tmp_path / "led.json"
    source = EXAMPLE.read_text(encoding="utf-8")
    file.write_text(source, encoding="utf-8")
    assert window.open_file(file)
    wait_until(lambda: not window.tasks.busy)
    editor = window.workspace.editor
    editor.replace_source(source.replace("360", "470"))
    window.validate_action.trigger()
    wait_until(lambda: not window.tasks.busy)
    external = source.replace("360", "220")
    file.write_text(external, encoding="utf-8")
    window.save_action.trigger()
    wait_until(lambda: not window.tasks.busy)
    assert "changed on disk" in window.statusBar().currentMessage()
    assert file.read_text(encoding="utf-8") == external
    assert editor.document().isModified()
    assert "470" in editor.source()


def test_save_on_close_preserves_unicode_and_formatting(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    path = tmp_path / "led.json"
    source = EXAMPLE.read_text(encoding="utf-8").replace("red", "red\u2029LED")
    path.write_text(source, encoding="utf-8")
    assert window.open_file(path, action="Validate")
    wait_until(lambda: not window.tasks.busy)
    editor = window.workspace.editor
    window.format_action.trigger()
    assert editor.document().isModified()
    expected = editor.source()
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Save)
    assert not window.close()
    wait_until(lambda: not window.isVisible())
    assert path.read_text(encoding="utf-8") == expected
    assert open_document(path).netlist["components"][2]["value"] == "red\u2029LED"


def test_return_to_welcome_protects_edits_and_reopens_saved_circuit(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    path = tmp_path / "resistor.json"
    path.write_bytes(EXAMPLE.read_bytes())
    assert window.open_file(path)
    wait_until(lambda: not window.tasks.busy)
    editor = window.workspace.editor
    editor.replace_source(editor.source().replace("360", "470"))
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Cancel)
    window.welcome_action.trigger()
    assert window.workspace.isVisible() and editor.document().isModified()
    assert path.read_bytes() == EXAMPLE.read_bytes()
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Save)
    window.welcome_action.trigger()
    wait_until(lambda: not window.tasks.busy)
    assert window.welcome.isVisible() and not window.save_action.isEnabled()
    assert window.welcome.list.count() == 1
    window.welcome.list.itemActivated.emit(window.welcome.list.item(0))
    wait_until(lambda: not window.tasks.busy)
    assert window.workspace.isVisible()
    assert "470" in editor.source()
    assert window.workspace.preview.source == editor.source()
