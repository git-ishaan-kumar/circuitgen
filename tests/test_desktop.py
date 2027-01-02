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



@pytest.mark.parametrize("action,reopens", [
    ("remind_later", True), ("close", True), ("dismiss_prompt", False), ("save_settings", False),
])
def test_first_launch_provider_setup(qt_app, monkeypatch, action, reopens):
    from PySide6.QtCore import QTimer
    from circuitgen.desktop.app import run
    from circuitgen.desktop.dialogs import FirstRunProviderDialog
    from circuitgen.tui.services.config import AppConfig, ConfigService
    from circuitgen.tui.services.credentials import CredentialService

    saved = []
    monkeypatch.setattr(ConfigService, "load", lambda: AppConfig())
    monkeypatch.setattr(ConfigService, "save", saved.append)
    monkeypatch.setattr(CredentialService, "resolve_key", lambda provider: (None, "none"))
    monkeypatch.setattr(CredentialService, "is_secure_backend_available", lambda: False)
    seen = []

    def inspect_launch(first):
        try:
            dialog = next((widget for widget in qt_app.topLevelWidgets()
                           if isinstance(widget, FirstRunProviderDialog) and widget.isVisible()), None)
            seen.append(dialog is not None)
            if dialog is not None:
                seen.append((dialog.windowTitle(), [
                    dialog.save_row.itemAt(i).widget().text() for i in range(1, 4)
                ]))
                if first and action == "save_settings":
                    dialog.provider.setCurrentIndex(dialog.provider.findData("openai"))
                    dialog.model.setCurrentText("gpt-test")
                if first and action != "close":
                    getattr(dialog, action).click()
                else:
                    dialog.close()
        finally:
            qt_app.quit()

    for first in (True, False):
        QTimer.singleShot(0, lambda first=first: inspect_launch(first))
        assert run([]) == 0

    expected = ("Configure provider", ["Remind me later", "Don't remind me again", "Save settings"])
    assert seen == ([True, expected, True, expected] if reopens else [True, expected, False])
    if action == "save_settings":
        assert len(saved) == 1
        assert saved[0].default_provider == "openai"
        assert saved[0].explicit_model == "gpt-test"
    else:
        assert saved == []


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
    from PySide6.QtCore import QRunnable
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
        assert type(window.tasks._task) is QRunnable
        assert not window.tasks.start(operation)
        assert not window.close()
        assert window.isVisible()
        assert not window.open_action.isEnabled()
        release.set()
        wait_until(lambda: not window.tasks.busy)
        assert worker_threads and worker_threads[0] != get_ident()
        assert received == [(42, get_ident())]
        assert window.tasks._task is None
    finally:
        release.set()
        window.tasks.shutdown()
        window.close()

def opened_editor(welcome):
    wait_until(lambda: any(editor.isVisible() and not editor.tasks.busy for editor in welcome.editors))
    return next(editor for editor in welcome.editors if editor.isVisible() and not editor.tasks.busy)


def test_welcome_actions(qt_app, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from circuitgen.desktop.ai_workflows import GenerationDialog
    from circuitgen.desktop.dialogs import SettingsDialog
    from circuitgen.desktop.help_window import HelpLauncher
    from circuitgen.desktop.window import MainWindow

    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(EXAMPLE), ""))
    window = MainWindow()
    window.show()
    try:
        assert window.welcome.isVisible()
        assert window.welcome.empty.isVisible()
        for action, dialog_type in (
            ("Generate", GenerationDialog), ("Settings", SettingsDialog), ("Help", HelpLauncher),
        ):
            window.welcome.action.emit(action)
            dialog = window.dialogs[action]
            assert isinstance(dialog, dialog_type)
            if action == "Settings":
                assert dialog.windowTitle() == "Configure provider"
            window.welcome.action.emit(action)
            assert window.dialogs[action] is dialog
            dialog.close()
            assert action not in window.dialogs

        window.welcome.action.emit("Edit")
        editor = opened_editor(window)
        assert editor.workspace.ai_edit_action.isChecked()
        assert editor.workspace.ai_panel_slot.isVisible()
        assert editor.ai_panel.instruction.hasFocus()
        assert editor.close()
        wait_until(lambda: any(
            candidate.isVisible() and candidate is not window
            for candidate in qt_app.topLevelWidgets() if isinstance(candidate, type(window))
        ))

        for action in ("Validate", "Render", "Open"):
            if action == "Open":
                window.welcome.open_netlist.click()
            else:
                window.welcome.action.emit(action)
            choice = window.dialogs[f"{action} input"]
            assert choice.open_file.isVisible() and choice.paste_json.isVisible()
            choice.open_file.click()
            editor = opened_editor(window)
            if action == "Validate":
                assert editor.workspace.diagnostics.details.isVisible()
                assert "Structure passed" in editor.workspace.diagnostics.toggle.text()
            else:
                assert editor.workspace.preview.isVisible()
            assert editor.close()
    finally:
        from PySide6.QtCore import QCoreApplication, QEvent

        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_welcome_new_circuit_and_open_cancellation(qt_app, monkeypatch):
    import json

    from PySide6.QtWidgets import QFileDialog
    from circuitgen.desktop.window import MainWindow

    window = MainWindow()
    window.show()
    try:
        monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: ("", ""))
        window.welcome.open_netlist.click()
        window.dialogs["Open input"].reject()
        window.welcome.open_netlist.click()
        window.dialogs["Open input"].open_file.click()
        window.welcome.open_netlist.click()
        window.dialogs["Open input"].paste_json.click()
        window.dialogs["Open JSON"].reject()
        assert not window.editors
        assert window.welcome.isVisible()

        window.welcome.new_circuit.click()
        editor = opened_editor(window)
        assert editor.path is None
        assert editor.document is None
        assert json.loads(editor.workspace.editor.source()) == {"components": [], "nets": []}
        assert editor.workspace.preview.source is None
        assert "Checks pending" in editor.workspace.diagnostics.toggle.text()
        assert editor.close()
    finally:
        window.close()


@pytest.mark.parametrize("action", ["Render", "Validate", "Open"])
def test_welcome_paste_json_uses_workspace_and_clipboard(qt_app, action):
    from PySide6.QtWidgets import QApplication
    from circuitgen.desktop.dialogs import JsonInputDialog
    from circuitgen.desktop.window import MainWindow

    source = EXAMPLE.read_text(encoding="utf-8")
    window = MainWindow()
    window.show()
    try:
        if action == "Open":
            window.welcome.open_netlist.click()
        else:
            window.welcome.action.emit(action)
        choice = window.dialogs[f"{action} input"]
        choice.paste_json.click()
        dialog = window.dialogs[f"{action} JSON"]
        assert isinstance(dialog, JsonInputDialog)
        assert dialog.windowTitle() == f"{action} netlist"
        assert not dialog.submit.isEnabled()
        QApplication.clipboard().setText(source)
        dialog.paste.click()
        assert dialog.source.toPlainText() == source
        assert dialog.submit.isEnabled()
        dialog.submit.click()

        editor = opened_editor(window)
        wait_until(lambda: not editor.tasks.busy)
        assert editor.path is None
        assert editor._saved_source is None
        assert editor.workspace.editor.document().isModified()
        assert editor.workspace.editor.source() == source
        assert editor.document is not None and editor.document.validation.valid
        if action != "Validate":
            assert editor.document.svg
            assert editor.workspace.preview.source == source
        else:
            assert not editor.document.svg
            assert editor.workspace.diagnostics.details.isVisible()
    finally:
        for editor in tuple(window.editors):
            editor._discard_approved = True
        window.close()
        from PySide6.QtCore import QCoreApplication, QEvent

        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.mark.parametrize("action", ["Render", "Validate", "Open"])
def test_pasted_malformed_json_stays_editable_in_workspace(qt_app, action):
    from circuitgen.desktop.window import MainWindow

    invalid_source = '{"components": ['
    window = MainWindow()
    window.show()
    try:
        window.welcome.action.emit(action)
        window.dialogs[f"{action} input"].paste_json.click()
        dialog = window.dialogs[f"{action} JSON"]
        dialog.source.setPlainText(invalid_source)
        dialog.submit.click()
        editor = opened_editor(window)
        wait_until(lambda: not editor.tasks.busy)
        assert editor.workspace.editor.source() == invalid_source
        assert editor.workspace.diagnostics.details.isVisible()
        assert "line 1" in editor.workspace.diagnostics.details.toPlainText().lower()
        assert "Structure invalid" in editor.statusBar().currentMessage()
    finally:
        for editor in tuple(window.editors):
            editor._discard_approved = True
        window.close()
        from PySide6.QtCore import QCoreApplication, QEvent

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
        for editor in tuple(window.editors):
            editor._discard_approved = True
        window.close()
        from PySide6.QtCore import QCoreApplication, QEvent

        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    reopened = MainWindow()
    reopened.show()
    try:
        assert reopened.welcome.list.count() == 2
        item = reopened.welcome.list.item(0)
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QPushButton

        assert "3 components" in item.data(Qt.ItemDataRole.AccessibleTextRole)
        row = reopened.welcome.list.itemWidget(item).findChild(QPushButton, "recentCircuitRow")
        assert row is not None
        existing_windows = set(qt_app.topLevelWidgets())
        row.click()
        editor = opened_editor(reopened)
        assert editor.document.path == first
        assert editor.workspace.isVisible()
        assert editor.close()

        def replacement_welcome():
            return next((candidate for candidate in qt_app.topLevelWidgets()
                         if isinstance(candidate, MainWindow) and candidate not in existing_windows
                         and candidate.isVisible() and candidate.welcome.isVisible()), None)

        wait_until(replacement_welcome)
        reopened = replacement_welcome()

        second.unlink()
        reopened.welcome.list.itemActivated.emit(reopened.welcome.list.item(1))
        wait_until(lambda: not reopened.editors)
        assert reopened.welcome.isVisible()
        assert "second.json" in reopened.statusBar().currentMessage()
        second.write_text("{broken", encoding="utf-8")
        reopened.welcome.list.itemActivated.emit(reopened.welcome.list.item(1))
        wait_until(lambda: not reopened.editors)
        assert not reopened.editors
        assert reopened.welcome.isVisible()

        def inaccessible(path, **kwargs):
            raise PermissionError(f"Access denied: {path.name}")

        with monkeypatch.context() as patch:
            patch.setattr("circuitgen.desktop.window.open_document", inaccessible)
            reopened.welcome.list.itemActivated.emit(reopened.welcome.list.item(1))
            wait_until(lambda: not reopened.editors)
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


def test_desktop_settings_manage_provider_and_secure_credentials(qt_app, monkeypatch):
    from unittest.mock import Mock

    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QLineEdit
    from circuitgen.ai import list_providers
    from circuitgen.tui.services.config import AppConfig, ConfigService
    from circuitgen.tui.services.credentials import CredentialService, VerificationResult
    from circuitgen.desktop.dialogs import SettingsDialog

    initial = AppConfig(default_provider="openai", explicit_model="gpt-test")
    saved_configs = []
    save_key = Mock()
    verify_key = Mock(return_value=VerificationResult(True, "verified", "Connection verified."))
    discover = Mock(return_value=["gpt-test", "gpt-other"])
    open_url = Mock()
    monkeypatch.setattr(ConfigService, "load", lambda: initial)
    monkeypatch.setattr(ConfigService, "save", lambda config: saved_configs.append(config))
    monkeypatch.setattr(CredentialService, "resolve_key", lambda provider: (None, "none"))
    monkeypatch.setattr(CredentialService, "is_secure_backend_available", lambda: True)
    monkeypatch.setattr(CredentialService, "save_key", save_key)
    monkeypatch.setattr(CredentialService, "verify_key", verify_key)
    monkeypatch.setattr("circuitgen.desktop.dialogs.ModelService.discover_models", discover)
    monkeypatch.setattr(QDesktopServices, "openUrl", open_url)

    dialog = SettingsDialog(None)
    try:
        assert dialog.save_settings.property("variant") == "primary"
        assert dialog.provider.currentData() == "openai"
        assert dialog.provider.count() == len(list_providers()) + 1
        assert dialog.model.currentText() == "gpt-test"
        assert dialog.api_key.echoMode() == QLineEdit.EchoMode.Password
        dialog.show_key.click()
        assert dialog.api_key.echoMode() == QLineEdit.EchoMode.Normal
        dialog.show_key.click()
        assert dialog.api_key.echoMode() == QLineEdit.EchoMode.Password

        qt_app.clipboard().setText(" test-secret-key ")
        dialog.paste_key.click()
        assert dialog.api_key.text() == "test-secret-key"
        dialog.save_key.click()
        save_key.assert_called_once_with("openai", "test-secret-key")
        assert dialog.api_key.text() == ""
        monkeypatch.setattr(CredentialService, "resolve_key", lambda provider: ("test-secret-key", "keyring"))

        dialog.get_key.click()
        open_url.assert_called_once()
        dialog.load_models.click()
        wait_until(lambda: not dialog.tasks.busy)
        assert dialog.model.count() == 2
        assert dialog.model.itemText(1) == "gpt-other"

        dialog.test_connection.click()
        wait_until(lambda: not dialog.tasks.busy)
        verify_key.assert_called_once_with("openai", "test-secret-key")
        assert dialog.status.text() == "Connection verified."

        dialog.model.setCurrentText("gpt-other")
        dialog.save_settings.click()
        assert len(saved_configs) == 1
        assert saved_configs[0].default_provider == "openai"
        assert saved_configs[0].explicit_model == "gpt-other"
        assert "test-secret-key" not in repr(saved_configs[0].to_dict())
    finally:
        dialog.close()


def test_desktop_settings_offer_session_credentials_without_secure_backend(qt_app, monkeypatch):
    from circuitgen.tui.services.config import AppConfig, ConfigService
    from circuitgen.tui.services.credentials import CredentialService
    from circuitgen.desktop.dialogs import SettingsDialog

    initial = AppConfig(default_provider="gemini", explicit_model="gemini-test")
    saved_configs = []
    monkeypatch.setattr(ConfigService, "load", lambda: initial)
    monkeypatch.setattr(ConfigService, "save", lambda config: saved_configs.append(config))
    monkeypatch.setattr(CredentialService, "is_secure_backend_available", lambda: False)
    monkeypatch.setattr(CredentialService, "get_backend_name", lambda: "Unavailable")
    CredentialService._session_keys.clear()
    dialog = SettingsDialog(None)
    try:
        assert not dialog.save_key.isEnabled()
        assert dialog.session_key.isEnabled()
        assert "session-only" in dialog.credential_status.text()
        dialog.api_key.setText("temporary-key")
        dialog.session_key.click()
        assert CredentialService.resolve_key("gemini") == ("temporary-key", "session")
        assert dialog.api_key.text() == ""
        dialog.save_settings.click()
        assert saved_configs and "temporary-key" not in repr(saved_configs[0].to_dict())
        dialog._refresh_credential_status()
        assert "this application session only" in dialog.credential_status.text()
        dialog.remove_key.click()
        assert CredentialService.resolve_key("gemini") == (None, "none")
    finally:
        CredentialService._session_keys.clear()
        dialog.close()


def test_dialog_layouts_and_button_variants(qt_app, monkeypatch):
    from circuitgen import SchematicStyle
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QColorDialog
    from circuitgen.desktop.dialogs import (
        CustomizationDialog, HelpDialog, JsonInputChoiceDialog, JsonInputDialog, SettingsDialog,
    )

    settings = SettingsDialog(None)
    settings.resize(560, 405)
    settings.show()
    qt_app.processEvents()
    try:
        assert settings.credential_status.wordWrap()
        assert settings.provider.geometry().left() == settings.api_key.geometry().left()
        assert settings.provider.geometry().left() == settings.model.geometry().left()
        assert settings.provider.geometry().right() == settings.load_models.geometry().right()
        assert settings.provider.geometry().right() == settings.show_key.geometry().right()
        assert settings.save_key.width() > settings.session_key.width()
        assert settings.save_key.text() == "Save key"
        assert settings.save_key.property("variant") == "secondary"
        assert settings.load_models.x() - settings.model.geometry().right() > 1
        assert settings.paste_key.text() == settings.show_key.text() == ""
        assert not settings.paste_key.icon().isNull()
        assert not settings.show_key.icon().isNull()
        assert settings.remove_key.width() == settings.get_key.width()
        assert settings.save_settings.height() == settings.save_key.height()
        for control in (settings.credential_status, settings.test_connection, settings.save_settings):
            assert control.geometry().bottom() <= settings.height()
        assert settings.save_settings.property("variant") == "primary"
        assert settings.remove_key.property("variant") == "destructive"
    finally:
        settings.tasks.shutdown()
        settings.close()

    customization = CustomizationDialog(None, SchematicStyle())
    help_dialog = HelpDialog(None)
    choice = JsonInputChoiceDialog(None, "Render")
    source = JsonInputDialog(None, "Validate")
    try:
        color_calls = []
        monkeypatch.setattr(
            QColorDialog, "getColor",
            lambda initial, parent, title, options: (
                color_calls.append(options) or QColor("#334455")
            ),
        )
        customization._pick_color(customization.colors["wire_color"], "Wire color")
        assert customization.colors["wire_color"].text() == "#334455"
        assert color_calls == [QColorDialog.ColorDialogOption.DontUseNativeDialog]
        assert customization.ids.isChecked()
        customization.ids.setChecked(False)
        assert not customization.ids.isChecked()
        assert customization.values.isChecked()
        assert help_dialog.windowTitle() == "Desktop Guide"
        assert choice.open_file.property("variant") == "primary"
        assert choice.paste_json.property("variant") == "secondary"
        assert choice.open_file.height() == choice.paste_json.height()
        assert source.submit.text() == "Validate"
        assert source.submit.property("variant") == "primary"
        assert source.submit.icon().isNull()
    finally:
        for dialog in (customization, help_dialog, choice, source):
            dialog.close()


def test_ai_operation_prompts_for_provider_configuration(qt_app, monkeypatch):
    from unittest.mock import Mock

    from circuitgen.tui.services.config import AppConfig, ConfigService
    from circuitgen.tui.services.credentials import CredentialService
    from circuitgen.desktop.ai_workflows import GenerationDialog

    monkeypatch.setattr(ConfigService, "load", lambda: AppConfig())
    resolve = Mock(return_value=(None, "none"))
    monkeypatch.setattr(CredentialService, "resolve_key", resolve)
    dialog = GenerationDialog(None)
    try:
        dialog.description.setPlainText("A simple LED circuit")
        dialog.generate.click()
        assert not dialog.tasks.busy
        assert "provider and model" in dialog.status.text()
        resolve.assert_not_called()
    finally:
        dialog.close()


def test_generate_opens_unsaved_circuit_in_workspace(qt_app, monkeypatch):
    from unittest.mock import Mock

    from circuitgen import render
    from circuitgen.desktop.ai_workflows import GenerationDialog
    from circuitgen.desktop.window import MainWindow
    from circuitgen.tui.services.config import AppConfig, ConfigService
    from circuitgen.tui.services.credentials import CredentialService

    document = open_document(EXAMPLE)
    result = type("Generated", (), {"netlist": document.netlist, "svg": render(document.netlist)})()
    generate = Mock(return_value=result)
    monkeypatch.setattr(AppConfig, "generate", generate)
    monkeypatch.setattr(ConfigService, "load", lambda: AppConfig(
        default_provider="gemini", explicit_model="test-model"
    ))
    monkeypatch.setattr(CredentialService, "resolve_key", lambda provider: ("mock-key", "session"))
    window = MainWindow()
    window.show()
    try:
        window.welcome.action.emit("Generate")
        dialog = window.dialogs["Generate"]
        assert isinstance(dialog, GenerationDialog)
        assert dialog.provider_name.text()
        assert dialog.provider_model.text() == "test-model"
        assert "secure credential store" not in (
            dialog.provider_name.text() + dialog.provider_model.text()
        ).lower()
        assert dialog.description.objectName() == "generationDescriptionInput"
        assert not dialog.generate.isEnabled()
        dialog.description.setPlainText("   \n \t")
        assert not dialog.generate.isEnabled()
        dialog.description.setPlainText("A battery and LED circuit")
        assert dialog.generate.isEnabled()
        dialog.generate.click()
        wait_until(lambda: not dialog.tasks.busy)
        generate.assert_called_once()
        editor = opened_editor(window)
        assert editor.path is None
        assert editor.document is not None and editor.document.validation.valid
        assert editor.workspace.editor.document().isModified()
        assert editor.workspace.preview.source == editor.workspace.editor.source()
        assert "components" in editor.summary.text()
        assert editor._saved_source is None
    finally:
        for editor in tuple(window.editors):
            editor._discard_approved = True
        window.close()
        from PySide6.QtCore import QCoreApplication, QEvent

        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_generation_failure_and_cancel_keep_description_and_open_no_workspace(qt_app, monkeypatch):
    from threading import Event

    from circuitgen import CircuitError
    from circuitgen.desktop.window import MainWindow
    from circuitgen.tui.services.config import AppConfig, ConfigService
    from circuitgen.tui.services.credentials import CredentialService

    monkeypatch.setattr(ConfigService, "load", lambda: AppConfig(
        default_provider="openai", explicit_model="test-model"
    ))
    monkeypatch.setattr(CredentialService, "resolve_key", lambda provider: ("mock-key", "session"))
    window = MainWindow()
    window.show()
    try:
        window.welcome.action.emit("Generate")
        dialog = window.dialogs["Generate"]
        dialog.description.setPlainText("Keep this description")

        monkeypatch.setattr(AppConfig, "generate", lambda *args, **kwargs: (_ for _ in ()).throw(
            CircuitError("Provider request failed; check the provider and try again.")))
        dialog.generate.click()
        wait_until(lambda: not dialog.tasks.busy)
        assert "check the provider" in dialog.status.text()
        assert dialog.description.toPlainText() == "Keep this description"
        assert not window.editors

        release = Event()
        started = Event()

        def slow_generate(*args, **kwargs):
            started.set()
            assert release.wait(5)
            raise CircuitError("cancelled request completed")

        monkeypatch.setattr(AppConfig, "generate", slow_generate)
        dialog.generate.click()
        assert started.wait(2)
        dialog._progress.cancel.click()
        assert not dialog._progress.isVisible()
        release.set()
        wait_until(lambda: not dialog.tasks.busy)
        assert "discarded" in dialog.status.text()
        assert dialog.description.toPlainText() == "Keep this description"
        assert not window.editors
    finally:
        for editor in tuple(window.editors):
            editor._discard_approved = True
        window.close()
        from PySide6.QtCore import QCoreApplication, QEvent

        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_ai_edit_propose_reject_apply_and_undo_use_unsaved_editor_source(qt_app, tmp_path, monkeypatch):
    from copy import deepcopy
    from types import SimpleNamespace
    from unittest.mock import Mock

    from PySide6.QtWidgets import QFileDialog
    from circuitgen import validate
    from circuitgen._netlist_json import format_json
    from circuitgen.desktop.window import MainWindow
    from circuitgen.tui.services.config import AppConfig, ConfigService
    from circuitgen.tui.services.credentials import CredentialService

    source_path = tmp_path / "original.json"
    source_path.write_bytes(EXAMPLE.read_bytes())
    original = open_document(EXAMPLE)
    candidate = deepcopy(original.netlist)
    candidate["components"][0]["value"] = "AI proposal value"
    checked = validate(candidate)
    change = SimpleNamespace(entity="component", reference=candidate["components"][0]["id"],
                             before=original.netlist["components"][0],
                             after=candidate["components"][0])
    proposal = SimpleNamespace(netlist=candidate, changes=(change,), electrical_report=checked.electrical_report)
    edit = Mock(return_value=proposal)
    monkeypatch.setattr("circuitgen.desktop.ai_workflows.edit", edit)
    monkeypatch.setattr(ConfigService, "load", lambda: AppConfig(
        default_provider="openai", explicit_model="test-model"
    ))
    monkeypatch.setattr(CredentialService, "resolve_key", lambda provider: ("mock-key", "session"))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source_path), ""))
    window = MainWindow()
    window.show()
    try:
        window.welcome.action.emit("Edit")
        editor = opened_editor(window)
        panel = editor.ai_panel
        assert editor.workspace.ai_edit_action.isChecked()
        editor.workspace.ai_edit_action.trigger()
        assert not editor.workspace.ai_panel_slot.isVisible()
        editor.workspace.ai_edit_action.trigger()
        assert editor.workspace.ai_panel_slot.isVisible()
        current = editor.workspace.editor.source().replace("360", "470")
        editor.workspace.editor.replace_source(current)
        panel.instruction.setPlainText("Change the first component value")
        panel.propose.click()
        wait_until(lambda: not panel.tasks.busy)
        edit.assert_called_once()
        assert edit.call_args.args[0] == current
        assert panel._mode == "review"
        assert editor.workspace.editor.source() == current
        assert editor.workspace.preview.source == format_json(candidate)
        assert "updated" in panel.change_summary.text()
        assert "+" in panel.diff.toPlainText() or "-" in panel.diff.toPlainText()

        panel.reject_proposal.click()
        assert panel._mode == "instruction"
        assert panel.instruction.toPlainText() == "Change the first component value"
        assert editor.workspace.editor.source() == current
        assert editor.workspace.preview.source == original.source

        panel.propose.click()
        wait_until(lambda: not panel.tasks.busy)
        panel.apply_proposal.click()
        assert editor.workspace.editor.source() == format_json(candidate)
        assert editor.workspace.preview.source == editor.workspace.editor.source()
        assert editor.workspace.editor.document().isModified()
        assert source_path.read_bytes() == EXAMPLE.read_bytes()
        assert panel.undo_ai.isEnabled()
        panel.undo_ai.click()
        wait_until(lambda: not editor.tasks.busy)
        assert editor.workspace.editor.source() == current
        assert source_path.read_bytes() == EXAMPLE.read_bytes()
    finally:
        for editor in tuple(window.editors):
            editor._discard_approved = True
        window.close()
        from PySide6.QtCore import QCoreApplication, QEvent

        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_ai_edit_invalid_source_and_stale_proposal_are_not_applied(qt_app, monkeypatch):
    from threading import Event
    from types import SimpleNamespace
    from copy import deepcopy

    from PySide6.QtWidgets import QFileDialog
    from circuitgen import validate
    from circuitgen.desktop.window import MainWindow
    from circuitgen.tui.services.config import AppConfig, ConfigService
    from circuitgen.tui.services.credentials import CredentialService

    release = Event()
    started = Event()
    source = open_document(EXAMPLE)
    candidate = deepcopy(source.netlist)
    candidate["components"][0]["value"] = "changed"
    proposal = SimpleNamespace(netlist=candidate, changes=(),
                               electrical_report=validate(candidate).electrical_report)

    def slow_edit(*args, **kwargs):
        started.set()
        assert release.wait(5)
        return proposal

    monkeypatch.setattr("circuitgen.desktop.ai_workflows.edit", slow_edit)
    monkeypatch.setattr(ConfigService, "load", lambda: AppConfig(default_provider="openai", explicit_model="test"))
    monkeypatch.setattr(CredentialService, "resolve_key", lambda provider: ("mock", "session"))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(EXAMPLE), ""))
    window = MainWindow()
    window.show()
    try:
        window.welcome.action.emit("Edit")
        editor = opened_editor(window)
        panel = editor.ai_panel
        panel.instruction.setPlainText("Change a value")
        editor.workspace.editor.replace_source("{")
        panel.propose.click()
        assert "line" in panel.status.text() or "Expecting" in panel.status.text()
        assert not panel.tasks.busy
        editor.workspace.editor.undo()

        panel.propose.click()
        assert started.wait(2)
        changed = editor.workspace.editor.source().replace("360", "470")
        editor.workspace.editor.replace_source(changed)
        release.set()
        wait_until(lambda: not panel.tasks.busy)
        assert panel._mode == "instruction"
        assert "changed" in panel.status.text()
        assert editor.workspace.editor.source() == changed
    finally:
        release.set()
        for editor in tuple(window.editors):
            editor._discard_approved = True
        window.close()
        from PySide6.QtCore import QCoreApplication, QEvent

        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_help_topics_are_well_formed():
    from circuitgen.desktop.help_topics import HELP_TOPICS

    assert HELP_TOPICS
    ids = [topic.id for topic in HELP_TOPICS]
    assert len(ids) == len(set(ids))
    for topic in HELP_TOPICS:
        assert topic.id.strip() == topic.id and topic.id
        assert topic.title.strip()
        assert topic.body.strip()
        assert all(keyword.strip() for keyword in topic.keywords)
    # The topics the help window promises in the documentation.
    assert {"getting-started", "components", "exports", "keyboard-shortcuts",
            "command-line", "about"} <= set(ids)


def test_help_search_matches_title_body_and_keywords():
    from circuitgen.desktop.help_topics import HELP_TOPICS, search_topics

    def ids(query):
        return [topic.id for topic in search_topics(query)]

    # Title match.
    assert "keyboard-shortcuts" in ids("keyboard")
    # Body-only match (SPICE is not in the exports title).
    assert ids("spice") == ["exports"]
    # Keyword match (ERC appears in the body too, but "offline" is a keyword).
    assert "open-render-validate" in ids("offline")
    # Every term must match, across different fields of the same topic.
    assert ids("saving spice") == ["exports"]
    assert ids("spice zzz-not-a-term") == []
    # Results keep the curated topic order.
    assert ids("netlist") == [
        "getting-started", "generate-edit", "open-render-validate", "netlists",
        "exports", "command-line", "troubleshooting", "about",
    ]


def test_help_search_is_case_insensitive_and_empty_query_returns_all():
    from circuitgen.desktop.help_topics import HELP_TOPICS, search_topics

    assert search_topics("KICAD") == search_topics("kicad")
    assert search_topics("KeYbOaRd") == search_topics("keyboard")
    assert search_topics("") == HELP_TOPICS
    assert search_topics("   \t ") == HELP_TOPICS


def test_help_search_no_results_and_custom_topics():
    from circuitgen.desktop.help_topics import HelpTopic, search_topics

    assert search_topics("zzz-no-such-topic") == ()
    topics = (
        HelpTopic("a", "Alpha", "First body.", ("one",)),
        HelpTopic("b", "Beta", "Second body.", ("two",)),
    )
    assert search_topics("", topics) == topics
    assert [t.id for t in search_topics("BODY", topics)] == ["a", "b"]
    assert [t.id for t in search_topics("two", topics)] == ["b"]
    assert search_topics("alpha two", topics) == ()


def test_help_shortcuts_and_documentation_links(qt_app, monkeypatch):
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QPushButton
    from circuitgen._help_resources import DOCUMENTATION_URL
    from circuitgen.desktop.window import MainWindow

    urls = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: urls.append(url.toString()))
    window = MainWindow()
    window.show()
    try:
        for label, heading in (
            ("Getting started", "Getting started"), ("Keyboard shortcuts", "Keyboard shortcuts"),
            ("Troubleshooting", "Troubleshooting"),
        ):
            window.help_action.trigger()
            launcher = window.dialogs["Help"]
            assert launcher.windowTitle() == "Help"
            next(b for b in launcher.findChildren(QPushButton) if b.text() == label).click()
            guide = window.dialogs["Desktop Guide"]
            assert guide.topic_title.text() == heading
            assert guide.search.isVisible()
            guide.close()

        window.help_action.trigger()
        launcher = window.dialogs["Help"]
        next(b for b in launcher.findChildren(QPushButton) if b.text() == "Documentation").click()
        assert urls == [DOCUMENTATION_URL]
        next(b for b in launcher.findChildren(QPushButton) if b.text() == "Examples").click()
        gallery = window.dialogs["Examples"]
        cards = gallery.findChildren(QPushButton, "exampleCard")
        import json

        catalog = json.loads((gallery._assets / "catalog.json").read_text(encoding="utf-8"))
        assert [card.text() for card in cards] == [item["name"] for item in catalog]
        assert all(not card.icon().isNull() for card in cards)
        cards[0].click()
        editor = opened_editor(window)
        assert editor.path is None
        assert editor.document.svg
        assert "360" in editor.workspace.editor.source()
    finally:
        for editor in tuple(window.editors):
            editor._discard_approved = True
        window.close()


def test_help_window_search_filter_and_empty_state(qt_app):
    from PySide6.QtCore import QCoreApplication, QEvent, Qt
    from circuitgen import __version__
    from circuitgen.desktop.help_topics import HELP_TOPICS
    from circuitgen.desktop.window import MainWindow

    window = MainWindow()
    window.show()
    try:
        # Help menu: F1 shortcut action and About entry.
        help_menu = next(action.menu() for action in window.menuBar().actions()
                         if action.text() == "&Help")
        assert [action.text() for action in help_menu.actions()] == [
            "&CircuitGen Help", "&About CircuitGen",
        ]
        assert window.help_action.shortcut().toString() == "F1"

        window.help_action.trigger()
        from PySide6.QtWidgets import QPushButton

        launcher = window.dialogs["Help"]
        next(b for b in launcher.findChildren(QPushButton) if b.text() == "Getting started").click()
        dialog = window.dialogs["Desktop Guide"]
        assert dialog.isVisible()
        assert dialog.topic_list.count() == len(HELP_TOPICS)
        assert dialog.topic_title.text() == HELP_TOPICS[0].title
        assert dialog.topic_pages.currentWidget() is dialog.topic_list

        # Live search filters by body text, case-insensitively.
        dialog.search.setText("SPICE")
        assert [dialog.topic_list.item(row).text()
                for row in range(dialog.topic_list.count())] == ["Saving and exporting"]
        assert dialog.topic_title.text() == "Saving and exporting"
        assert "KiCad" in dialog.viewer.toPlainText()

        # Selecting a topic shows its content.
        dialog.search.clear()
        assert dialog.topic_list.count() == len(HELP_TOPICS)
        assert dialog.select_topic("about")
        assert dialog.topic_title.text() == "About CircuitGen"
        assert __version__ in dialog.viewer.toPlainText()
        assert "{version}" not in dialog.viewer.toPlainText()
        assert not dialog.select_topic("no-such-topic")

        # No results: empty state replaces the list, clearing restores it.
        dialog.search.setText("zzz-no-such-topic")
        assert dialog.topic_list.count() == 0
        assert dialog.topic_pages.currentWidget() is dialog.empty_label
        assert dialog.empty_label.isVisible()
        assert "No help topics match" in dialog.empty_label.text()
        assert dialog.topic_title.text() == "No results"
        dialog.search.clear()
        assert dialog.topic_list.count() == len(HELP_TOPICS)
        assert dialog.topic_pages.currentWidget() is dialog.topic_list
        dialog.close()
        assert "Desktop Guide" not in window.dialogs

        # About opens help on the about topic, even after a stale search.
        window.about_action.trigger()
        dialog = window.dialogs["Desktop Guide"]
        dialog.search.setText("spice")
        window.about_action.trigger()
        assert window.dialogs["Desktop Guide"] is dialog
        assert dialog.search.text() == ""
        assert dialog.topic_title.text() == "About CircuitGen"
        current = dialog.topic_list.currentItem()
        assert current.data(Qt.ItemDataRole.UserRole) == "about"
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
        window._renamed = False
        window.close()
        window.deleteLater()
        qt_app.processEvents()


def test_welcome_validate_opens_diagnostics_without_layout(window, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from circuitgen.desktop import document

    example = EXAMPLE.with_name("erc_issues.json")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(example), ""))
    monkeypatch.setattr(document, "render", lambda *_: pytest.fail("Unexpected layout"))
    assert window.open_file(example, action="Validate")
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
    assert window.open_file(EXAMPLE, action="Render")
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
    workspace.zoom_reset_button.click()
    assert preview.transform().m11() == pytest.approx(1.0)
    assert not preview._fit
    assert workspace.zoom_label.text() == "100%"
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

    def fail_layout(data, **options):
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

    def slow_render(data, **options):
        if not release.wait(5):
            raise RuntimeError("Worker not released")
        return render(data, **options)

    monkeypatch.setattr("circuitgen.desktop.document.render", slow_render)
    window.new_document()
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
    window.new_document()
    editor = window.workspace.editor
    source = EXAMPLE.read_text(encoding="utf-8").replace("red", "red\u00a0🔌")
    editor.replace_source(source)
    window._export("json", "json")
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
    assert window.open_file(path, action="Recent")
    wait_until(lambda: not window.tasks.busy)
    assert window.workspace.isVisible()
    assert "470" in editor.source()
    assert window.workspace.preview.source == editor.source()

def test_editor_windows_keep_unsaved_work_and_return_to_welcome(window, monkeypatch):
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

    window.new_action.trigger()
    first = opened_editor(window)
    assert first.document_title.text() == "untitled.json"
    assert not window.isVisible()
    assert not window.circuit_menu.menuAction().isVisible()
    assert not window.save_action.isVisible()
    assert first.circuit_menu.menuAction().isVisible()
    first.workspace.editor.replace_source(EXAMPLE.read_text(encoding="utf-8"))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(EXAMPLE), ""))
    first.open_action.trigger()
    wait_until(lambda: len(window.editors) == 2 and any(w.path == EXAMPLE for w in window.editors))
    second = next(w for w in window.editors if w is not first)
    assert second.workspace.isVisible()
    assert first.workspace.editor.document().isModified()
    assert second.close()
    assert not window.isVisible() and first.isVisible() and first in window.editors
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Cancel)
    assert not first.close()
    assert first.workspace.editor.document().isModified()
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Discard)
    assert first.close()
    assert first in window._closing_editors.values()
    wait_until(lambda: not window.editors and any(
        candidate.isVisible() and candidate is not window
        for candidate in QApplication.topLevelWidgets() if isinstance(candidate, type(window))
    ))
    from PySide6.QtCore import QCoreApplication, QEvent

    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert id(first) not in window._closing_editors
    welcome = next(candidate for candidate in QApplication.topLevelWidgets()
                   if isinstance(candidate, type(window)) and candidate is not window and candidate.isVisible())
    assert welcome.welcome.isVisible() and welcome.editors == set()


def test_ai_edit_provider_failure_and_invalid_proposal_preserve_circuit(qt_app, monkeypatch):
    from types import SimpleNamespace

    from PySide6.QtWidgets import QFileDialog
    from circuitgen import CircuitError
    from circuitgen.desktop.window import MainWindow
    from circuitgen.tui.services.config import AppConfig, ConfigService
    from circuitgen.tui.services.credentials import CredentialService

    original_source = EXAMPLE.read_text(encoding="utf-8")
    monkeypatch.setattr(ConfigService, "load", lambda: AppConfig(
        default_provider="openai", explicit_model="test-model"
    ))
    monkeypatch.setattr(CredentialService, "resolve_key", lambda provider: ("mock-key", "session"))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(EXAMPLE), ""))
    window = MainWindow()
    window.show()
    try:
        window.welcome.action.emit("Edit")
        editor = opened_editor(window)
        panel = editor.ai_panel
        panel.instruction.setPlainText("Change a component")

        def provider_failure(*args, **kwargs):
            raise CircuitError("Provider request failed. Check your model and connection.")

        monkeypatch.setattr("circuitgen.desktop.ai_workflows.edit", provider_failure)
        panel.propose.click()
        wait_until(lambda: not panel.tasks.busy)
        assert "Check your model" in panel.status.text()
        assert panel.instruction.toPlainText() == "Change a component"
        assert editor.workspace.editor.source() == original_source
        assert editor.workspace.preview.source == original_source

        invalid = SimpleNamespace(netlist={"components": [{"id": "bad"}], "nets": []},
                                  changes=(), electrical_report=None)
        monkeypatch.setattr("circuitgen.desktop.ai_workflows.edit", lambda *args, **kwargs: invalid)
        panel.propose.click()
        wait_until(lambda: not panel.tasks.busy)
        assert "failed structural validation" in panel.status.text()
        assert panel.instruction.toPlainText() == "Change a component"
        assert editor.workspace.editor.source() == original_source
        assert editor.workspace.preview.source == original_source
    finally:
        for editor in tuple(window.editors):
            editor._discard_approved = True
        window.close()
        from PySide6.QtCore import QCoreApplication, QEvent

        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
def test_deferred_welcome_reopen_is_cancelled_when_root_is_destroyed(qt_app):
    from PySide6.QtCore import QCoreApplication, QEvent, QTimer
    from circuitgen.desktop.window import MainWindow

    root = MainWindow()
    called = []
    root._reopen_welcome = lambda: called.append(True)
    QTimer.singleShot(0, root, root._reopen_welcome)
    root.deleteLater()
    QCoreApplication.sendPostedEvents(root, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()
    assert called == []


def test_title_rename_confirm_escape_and_collision(window, tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    monkeypatch.chdir(tmp_path)
    window.new_document()
    QTest.mouseDClick(window.document_title, Qt.MouseButton.LeftButton)
    assert window.title_input.isVisible()
    assert window.title_input.selectedText() == "untitled"
    assert window.title_suffix.isVisible() and window.title_suffix.text() == ".json"
    window.title_input.setText("bad/name")
    QTest.keyClick(window.title_input, Qt.Key.Key_Return)
    assert window.title_input.isVisible()
    (tmp_path / "taken.json").write_bytes(EXAMPLE.read_bytes())
    window.title_input.setText("taken")
    QTest.keyClick(window.title_input, Qt.Key.Key_Return)
    assert window.title_input.isVisible()
    QTest.keyClick(window.title_input, Qt.Key.Key_Escape)
    assert window.document_title.text() == "untitled.json"
    QTest.mouseDClick(window.document_title, Qt.MouseButton.LeftButton)
    window.title_input.setText("led-demo")
    QTest.keyClick(window.title_input, Qt.Key.Key_Return)
    assert window.document_title.text() == "led-demo.json"
    assert window.path is None and not (tmp_path / "led-demo.json").exists()

    assert window.open_file(tmp_path / "taken.json")
    wait_until(lambda: not window.tasks.busy)
    window.title_input.setText("new-title")
    window._confirm_name()
    assert "new-title.json" in window.document_title.text()
    assert window.path == tmp_path / "taken.json"
    assert window.path.read_bytes() == EXAMPLE.read_bytes()
    # Cancel only the pending Save As name before the fixture closes the editor.
    window.title_input.setText("taken")
    window._confirm_name()


def test_export_formats_and_transparent_preview(window, tmp_path):
    from PySide6.QtWidgets import QToolButton
    from circuitgen import SchematicStyle, SpiceOptions
    from circuitgen.desktop.exports import export_source

    assert window.open_file(EXAMPLE)
    wait_until(lambda: not window.tasks.busy)
    toolbar = window.workspace.toolbar
    assert [toolbar.itemAt(i).widget().text() for i in range(toolbar.count())
            if isinstance(toolbar.itemAt(i).widget(), QToolButton)] == [
            "Customization", "AI Edit", "Save", "Render",
    ]
    assert [action.text() for action in window.export_menu.actions() if not action.isSeparator()] == [
        "SCHEMATIC", "SVG\t.svg", "PNG\t.png", "PDF\t.pdf", "KiCad\t.kicad_sch",
        "NETLIST", "JSON\t.json", "SPICE\t.cir", "BILL OF MATERIALS", "CSV\t.csv", "JSON\t.json",
    ]
    assert window.schematic_style.background == "transparent"
    for menu in (window.file_menu, window.view_menu, window.circuit_menu):
        assert all(action.icon().isNull() for action in menu.actions())
    from PIL import Image

    source = EXAMPLE.read_text(encoding="utf-8")
    for image_format in ("svg", "png", "pdf"):
        target = tmp_path / f"default.{image_format}"
        export_source(source, target, image_format, SchematicStyle(), overwrite=False)
    svg = (tmp_path / "default.svg").read_text(encoding="utf-8")
    assert '<rect width="100%" height="100%"' not in svg and "#000000" in svg
    with Image.open(tmp_path / "default.png") as image:
        assert image.mode == "RGBA" and image.getchannel("A").getextrema() == (0, 255)
        assert (0, 0, 0, 255) in {color for _, color in image.getcolors(image.width * image.height)}
    assert b"/SMask" in (tmp_path / "default.pdf").read_bytes()
    target = tmp_path / "opaque.png"
    export_source(source, target, "png", SchematicStyle(background="white"), overwrite=False)
    with Image.open(target) as image:
        assert image.convert("RGBA").getchannel("A").getextrema() == (255, 255)
    for dark in (True, False):
        window._set_dark_theme(dark)
        assert window.workspace.preview.backgroundBrush().color().name() == "#ffffff"
    window._apply_customization(SchematicStyle(component_color="#123456"))
    wait_until(lambda: not window.tasks.busy)
    assert "#123456" in window.document.svg
    source = EXAMPLE.read_text(encoding="utf-8")
    for name, extension in (("svg", "svg"), ("png", "png"), ("pdf", "pdf"),
                            ("kicad", "kicad_sch"), ("json", "json"),
                            ("bom-csv", "csv"), ("bom-json", "json")):
        path = tmp_path / f"{name}.{extension}"
        export_source(source, path, name, window.schematic_style, overwrite=False)
        assert path.stat().st_size
    spice = tmp_path / "filter.cir"
    rc = EXAMPLE.with_name("rc_low_pass.json").read_text(encoding="utf-8")
    export_source(rc, spice, "spice", window.schematic_style, overwrite=False,
                  spice=SpiceOptions(reference_net="RETURN", ac_phase_degrees={"V1": 0.0}))
    assert spice.read_text(encoding="utf-8").strip().endswith(".end")


# Adapted from TheElephantCoder's desktop export regressions in PR #111.
@pytest.mark.parametrize("suffix", ["csv", "json"])
def test_bom_dropdown_export(window, tmp_path, monkeypatch, suffix):
    from PySide6.QtWidgets import QFileDialog
    from circuitgen import bom, bom_csv, bom_json
    from circuitgen._netlist_json import parse_json

    assert window.open_file(EXAMPLE)
    wait_until(lambda: not window.tasks.busy)
    source = window.workspace.editor.source().replace("360", "470")
    window.workspace.editor.replace_source(source)
    actions = [a for a in window.export_menu.actions() if a.text() == f"{suffix.upper()}\t.{suffix}"]
    actions[-1].trigger()
    dialog = window.dialogs["BOM"]
    assert dialog.export_button.text() == f"Export {suffix.upper()}"
    dialog.series.setCurrentText("E24")
    expected = bom(parse_json(source), series="E24")
    assert dialog.result == expected
    assert any("470" in table.item(row, 3).text()
               for _, _, _, table in dialog.sections for row in range(table.rowCount()))
    target = tmp_path / "report"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: (str(target), ""))
    dialog.export_button.click()
    wait_until(lambda: not dialog.tasks.busy)
    encoded = (bom_csv if suffix == "csv" else bom_json)(expected)
    assert target.with_suffix(f".{suffix}").read_text(encoding="utf-8") == encoded.replace("\r\n", "\n")
    assert window.path == EXAMPLE

    changed = source.replace("470", "510")
    window.workspace.editor.replace_source(changed)
    dialog.export_button.click()
    assert dialog.result == bom(parse_json(changed), series="E24")
    assert "Review" in dialog.status.text()
    assert target.with_suffix(f".{suffix}").read_text(encoding="utf-8") == encoded.replace("\r\n", "\n")

    window.workspace.editor.replace_source("{")
    dialog.export_button.click()
    assert dialog.result is None
    assert not dialog.export_button.isEnabled()
    assert dialog.status.text()
    assert all(table.rowCount() == 0 for _, _, _, table in dialog.sections)
    dialog.reject()
    window.workspace.editor.replace_source(EXAMPLE.read_text(encoding="utf-8"))


def test_bom_worker_failure_blocks_close_and_can_retry(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    entered, release = Event(), Event()
    assert window.open_file(EXAMPLE)
    wait_until(lambda: not window.tasks.busy)
    window._export("bom-csv", "csv")
    dialog = window.dialogs["BOM"]
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **kw: (str(tmp_path / "report.csv"), ""))

    def fail(*args, **kwargs):
        entered.set()
        if not release.wait(5):
            raise OSError("Test did not release worker")
        raise OSError("Destination is unavailable")

    with monkeypatch.context() as patch:
        patch.setattr("circuitgen.desktop.dialogs.save_bom", fail)
        dialog.export_button.click()
        try:
            wait_until(entered.is_set)
            assert not dialog.close()
            assert not window.close()
        finally:
            release.set()
        wait_until(lambda: not dialog.tasks.busy)
    assert "Destination is unavailable" in dialog.status.text()
    assert dialog.export_button.isEnabled()
    dialog.export_button.click()
    wait_until(lambda: not dialog.tasks.busy)
    assert (tmp_path / "report.csv").is_file()
    dialog.reject()


def test_customization_controls(window):
    from circuitgen import SchematicStyle
    from circuitgen.desktop.dialogs import CustomizationDialog

    dialog = CustomizationDialog(window, SchematicStyle())
    assert dialog.background.currentText() == "Transparent"
    assert not dialog.custom.isEnabled()
    assert all(field.placeholderText() == "Default" for field in dialog.colors.values())
    dialog.background.setCurrentIndex(dialog.background.findData("custom"))
    dialog.custom.setText("#234567")
    dialog.colors["foreground"].setText("#123456")
    dialog.colors["wire_color"].setText("#abcdef")
    dialog.ids.setChecked(False)
    dialog.optimize_layout.setChecked(True)
    dialog._apply()
    assert dialog.schematic_style == SchematicStyle(
        background="#234567", wire_color="#abcdef", show_component_ids=False,
    )
    assert dialog.foreground == "#123456" and dialog.optimize
    dialog._reset()
    dialog._apply()
    assert dialog.schematic_style == SchematicStyle()
    assert dialog.foreground is None and not dialog.optimize


def test_recent_circuit_scroll_and_open_footer(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QFileDialog, QFrame

    recents = window.welcome
    entries = [(tmp_path / f"circuit-{i}.json", "3 components, 3 nets") for i in range(20)]
    recents.refresh(entries[:1])
    QApplication.processEvents()
    assert not recents.list.verticalScrollBar().isVisible()
    recents.refresh(entries)
    QApplication.processEvents()
    assert recents.list.verticalScrollBar().isVisible()
    assert recents.open.isVisible() and recents.clear.isVisible()
    entry = recents.list.itemWidget(recents.list.item(0))
    assert entry.findChild(QFrame, "welcomeDivider") is not None
    for dark, red in ((True, "#f09292"), (False, "#a32e35")):
        window._set_dark_theme(dark)
        assert f"QPushButton#clearRecents:hover:enabled {{ color: {red};" in QApplication.instance().styleSheet()
    window._set_dark_theme(True)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(EXAMPLE), ""))
    recents.open.click()
    editor = opened_editor(window)
    assert editor.path == EXAMPLE
    assert editor.close()
    wait_until(lambda: any(
        candidate.isVisible() and candidate is not window
        for candidate in QApplication.topLevelWidgets() if isinstance(candidate, type(window))
    ))
