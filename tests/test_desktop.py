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


@pytest.fixture
def qt_app(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    if os.environ.get("CIRCUITGEN_REQUIRE_QT"):
        import PySide6.QtWidgets
    else:
        pytest.importorskip("PySide6.QtWidgets")
    from circuitgen.desktop.app import create_application

    app = create_application([])
    assert create_application([]) is app
    return app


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
    window.validate_button.click()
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
    window.open_button.click()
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
    window.new_button.click()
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
    assert window.open_file(path, draw=False)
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
