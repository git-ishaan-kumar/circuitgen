"""Focused desktop dialogs backed by the existing CircuitGen workflows."""
from dataclasses import replace
from functools import partial
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QColorDialog, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout,
)

from circuitgen import CircuitError, SchematicStyle, edit, export_netlist, list_providers, load_netlist
from circuitgen.ai import PROVIDER_DISPLAY_NAMES
from circuitgen._netlist_json import format_json
from circuitgen.tui.services.config import ConfigService
from circuitgen.tui.services.credentials import CredentialService, InsecureBackendError
from circuitgen.tui.services.models import ModelService, ProviderError

from .iconography import set_lucide_icon
from .tasks import TaskRunner


class SchematicDialog(QDialog):
    def __init__(self, parent, svg: str) -> None:
        super().__init__(parent)
        self.setWindowTitle("Schematic")
        self.resize(700, 460)
        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet("background: white;")
        scroll.setWidget(self.preview)
        layout.addWidget(scroll)
        self.set_svg(svg)

    def set_svg(self, svg: str) -> None:
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        size = renderer.defaultSize()
        size.scale(960, 640, Qt.AspectRatioMode.KeepAspectRatio)
        pixmap = QPixmap(size)
        pixmap.fill(Qt.GlobalColor.white)
        painter = QPainter(pixmap)
        try:
            renderer.render(painter)
        finally:
            painter.end()
        self.preview.setPixmap(pixmap)


def edit_file(path: Path, instruction: str):
    data = load_netlist(path)
    config = ConfigService.load()
    if not config.default_provider or not config.explicit_model:
        raise CircuitError("Choose a provider and model in Settings.")
    key, _ = CredentialService.resolve_key(config.default_provider)
    return edit(data, instruction, provider=config.default_provider,
                model=config.explicit_model, api_key=key, timeout=config.request_timeout)


class OperationDialog(QDialog):
    def __init__(self, parent, *, source: Path | None = None) -> None:
        super().__init__(parent)
        self.source = source
        self.result = None
        self.setWindowTitle("Edit" if source else "Generate")
        self.resize(640, 450)
        layout = QVBoxLayout(self)
        label = QLabel(f"Describe the changes to {source.name}" if source else "Describe your circuit")
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        layout.addWidget(label)
        self.prompt = QPlainTextEdit()
        self.prompt.setMaximumHeight(85)
        layout.addWidget(self.prompt)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText("The proposed netlist will appear here.")
        layout.addWidget(self.output, 1)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.configure = QPushButton("Open provider settings")
        self.configure.setVisible(False)
        self.configure.clicked.connect(self._open_settings)
        layout.addWidget(self.configure)
        buttons = QHBoxLayout()
        self.submit = QPushButton("Propose edit" if source else "Generate")
        self.submit.setProperty("variant", "primary")
        set_lucide_icon(self.submit, "pencil" if source else "sparkles", primary=True)
        self.submit.clicked.connect(self._submit)
        self.save = QPushButton("Save netlist...")
        set_lucide_icon(self.save, "save")
        self.save.setEnabled(False)
        self.save.clicked.connect(self._save)
        buttons.addWidget(self.submit)
        buttons.addWidget(self.save)
        if not source:
            self.preview_button = QPushButton("Preview schematic")
            set_lucide_icon(self.preview_button, "eye")
            self.preview_button.setEnabled(False)
            self.preview_button.clicked.connect(self._preview)
            buttons.addWidget(self.preview_button)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.tasks = TaskRunner(self)
        self.tasks.succeeded.connect(self._show_result)
        self.tasks.failed.connect(self.status.setText)
        self.tasks.busy_changed.connect(self._busy)

    def _submit(self) -> None:
        instruction = self.prompt.toPlainText().strip()
        if not instruction:
            self.status.setText("Enter a description first.")
            return
        config = ConfigService.load()
        if not config.default_provider or not config.explicit_model:
            self._show_configuration_prompt("Choose a provider and model in Settings before using AI.")
            return
        key, _ = CredentialService.resolve_key(config.default_provider)
        if not key:
            self._show_configuration_prompt(
                f"Add an API key for {config.default_provider} in Settings, or set its environment variable."
            )
            return
        self.configure.hide()
        operation = (partial(edit_file, self.source, instruction) if self.source else
                     partial(ConfigService.load().generate, instruction, output=None, output_format="svg"))
        self.result = None
        self.output.clear()
        self.status.setText("Waiting for the provider...")
        self.tasks.start(operation)

    def _show_configuration_prompt(self, message: str) -> None:
        self.status.setText(message)
        self.configure.show()

    def _open_settings(self) -> None:
        parent = self.parentWidget()
        if parent is not None and hasattr(parent, "_show_dialog"):
            parent._show_dialog("Settings", lambda: SettingsDialog(parent))

    def _show_result(self, result) -> None:
        self.result = result
        self.output.setPlainText(format_json(result.netlist))
        if self.source:
            self.status.setText(f"{len(result.changes)} changes. Review the proposal before saving.\n"
                                f"{result.electrical_report.format_text().splitlines()[0]}")
        else:
            self.status.setText("Review the generated netlist before saving.")

    def _busy(self, busy: bool) -> None:
        self.submit.setDisabled(busy)
        self.save.setEnabled(not busy and self.result is not None)
        if not self.source:
            self.preview_button.setEnabled(not busy and self.result is not None)

    def _preview(self) -> None:
        if self.result is None:
            return
        svg = self.result.svg
        self.parentWidget().show_schematic(svg)

    def _save(self) -> None:
        filename, _ = QFileDialog.getSaveFileName(self, "Save netlist", "circuit.json", "JSON files (*.json)")
        if not filename:
            return
        path = Path(filename)
        if not path.suffix:
            path = path.with_suffix(".json")
        try:
            if self.source and (path.resolve() == self.source.resolve() or
                                (path.exists() and path.samefile(self.source))):
                self.status.setText("Choose a different file to preserve the original netlist.")
                return
            export_netlist(self.result.netlist, output=path, output_format="json")
        except (CircuitError, ValueError, OSError) as exc:
            self.status.setText(str(exc))
            return
        self.status.setText(f"Saved {path.name}")
        self.parentWidget().open_editor(path)

    def done(self, result: int) -> None:
        if self.tasks.busy:
            self.status.setText("Wait for the current operation to finish.")
            return
        self.tasks.shutdown()
        super().done(result)


class SettingsDialog(QDialog):
    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.config = ConfigService.load()
        self.resize(620, 500)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.provider = QComboBox()
        self.provider.addItem("Choose a provider", "")
        for provider_id in list_providers():
            self.provider.addItem(PROVIDER_DISPLAY_NAMES[provider_id], provider_id)
        selected = self.provider.findData(self.config.default_provider)
        self.provider.setCurrentIndex(max(0, selected))
        self.provider.currentIndexChanged.connect(self._provider_changed)
        form.addRow("Provider", self.provider)

        model_row = QHBoxLayout()
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.model.setCurrentText(self.config.explicit_model or "")
        self.model.setPlaceholderText("Choose or enter a model ID")
        model_row.addWidget(self.model, 1)
        self.load_models = QPushButton("Load models")
        self.load_models.clicked.connect(self._load_models)
        model_row.addWidget(self.load_models)
        form.addRow("Model", model_row)

        self.credential_status = QLabel()
        self.credential_status.setWordWrap(True)
        form.addRow("API key status", self.credential_status)
        key_row = QHBoxLayout()
        self.api_key = QLineEdit()
        self.api_key.setPlaceholderText("Paste API key")
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setClearButtonEnabled(True)
        key_row.addWidget(self.api_key, 1)
        self.paste_key = QPushButton("Paste")
        self.paste_key.clicked.connect(self._paste_key)
        key_row.addWidget(self.paste_key)
        self.show_key = QPushButton("Show")
        self.show_key.setCheckable(True)
        self.show_key.toggled.connect(self._toggle_key_visibility)
        key_row.addWidget(self.show_key)
        form.addRow("API key", key_row)

        credential_actions = QHBoxLayout()
        self.save_key = QPushButton("Save securely")
        self.save_key.clicked.connect(self._save_key)
        credential_actions.addWidget(self.save_key)
        self.session_key = QPushButton("Use for this session")
        self.session_key.clicked.connect(self._use_session_key)
        credential_actions.addWidget(self.session_key)
        self.remove_key = QPushButton("Remove saved key")
        self.remove_key.clicked.connect(self._remove_key)
        credential_actions.addWidget(self.remove_key)
        self.get_key = QPushButton("Get API key")
        self.get_key.clicked.connect(self._open_key_page)
        credential_actions.addWidget(self.get_key)
        layout.addLayout(credential_actions)

        self.test_connection = QPushButton("Test connection")
        self.test_connection.clicked.connect(self._test_connection)
        layout.addWidget(self.test_connection)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addStretch(1)

        self.save_settings = QPushButton("Save settings")
        self.save_settings.clicked.connect(self._save)
        layout.addWidget(self.save_settings)

        self.tasks = TaskRunner(self)
        self.tasks.succeeded.connect(self._task_succeeded)
        self.tasks.failed.connect(self.status.setText)
        self.tasks.busy_changed.connect(self._busy_changed)
        self._refresh_credential_status()

    def _provider_id(self) -> str:
        return str(self.provider.currentData() or "")

    def _provider_changed(self) -> None:
        provider = self._provider_id()
        self.model.setCurrentText(
            self.config.explicit_model if provider == self.config.default_provider else ""
        )
        self.status.clear()
        self._refresh_credential_status()

    def _refresh_credential_status(self) -> None:
        provider = self._provider_id()
        if not provider:
            self.credential_status.setText("Choose a provider to configure credentials.")
            self.save_key.setEnabled(False)
            self.session_key.setEnabled(False)
            self.remove_key.setEnabled(False)
            self.get_key.setEnabled(False)
            self.test_connection.setEnabled(False)
            self.load_models.setEnabled(False)
            return

        source = CredentialService.resolve_key(provider)[1]
        env_name = CredentialService.get_provider_env_var(provider)
        secure = CredentialService.is_secure_backend_available()
        descriptions = {
            "environment": f"Using {env_name} from the environment. It takes precedence over saved keys.",
            "keyring": "API key is stored in the operating system credential store.",
            "session": "API key is stored in memory for this application session only.",
            "none": ("No API key configured. Enter one to save securely or use for this session."
                     if secure else f"Secure credential storage is unavailable ({CredentialService.get_backend_name()}). "
                     f"Use a session-only key or set {env_name} in your environment."),
        }
        self.credential_status.setText(descriptions[source])
        self.save_key.setEnabled(secure)
        self.session_key.setEnabled(True)
        # Keep removal available when an environment key takes precedence so a
        # previously saved CircuitGen key can still be removed from the store.
        self.remove_key.setEnabled(source in ("keyring", "session") or (source == "environment" and secure))
        self.get_key.setEnabled(True)
        self.test_connection.setEnabled(True)
        self.load_models.setEnabled(True)
        self.save_key.setToolTip("Save only to the operating system credential store.")

    def _paste_key(self) -> None:
        text = QApplication.clipboard().text()
        if text:
            self.api_key.setText(text.strip())
            self.status.setText("API key pasted. Choose secure storage or session-only use.")
        else:
            self.status.setText("The clipboard does not contain text to paste.")

    def _toggle_key_visibility(self, visible: bool) -> None:
        self.api_key.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self.show_key.setText("Hide" if visible else "Show")

    def _save_key(self) -> None:
        provider, key = self._provider_id(), self.api_key.text().strip()
        if not provider or not key:
            self.status.setText("Choose a provider and enter an API key first.")
            return
        try:
            CredentialService.save_key(provider, key)
        except (InsecureBackendError, ValueError, RuntimeError) as exc:
            # CredentialService returns sanitized storage errors; never include the key.
            self.status.setText(str(exc))
            return
        self.api_key.clear()
        self.status.setText("API key saved in the operating system credential store.")
        self._refresh_credential_status()

    def _use_session_key(self) -> None:
        provider, key = self._provider_id(), self.api_key.text().strip()
        if not provider or not key:
            self.status.setText("Choose a provider and enter an API key first.")
            return
        try:
            CredentialService.save_session_key(provider, key)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        self.api_key.clear()
        self.status.setText("API key will remain available until CircuitGen closes.")
        self._refresh_credential_status()

    def _remove_key(self) -> None:
        provider = self._provider_id()
        if not provider:
            return
        if CredentialService.delete_key(provider):
            self.status.setText("CircuitGen's saved credential was removed.")
        else:
            self.status.setText("No saved CircuitGen credential could be removed.")
        self._refresh_credential_status()

    def _open_key_page(self) -> None:
        provider = self._provider_id()
        if provider:
            QDesktopServices.openUrl(QUrl(CredentialService.get_provider_url(provider)))

    def _request_key(self) -> tuple[str, str] | None:
        provider = self._provider_id()
        if not provider:
            self.status.setText("Choose a provider first.")
            return None
        entered = self.api_key.text().strip()
        key = entered or CredentialService.resolve_key(provider)[0]
        if not key:
            self.status.setText("Add an API key or set the provider's environment variable first.")
            return None
        return provider, key

    def _test_connection(self) -> None:
        request = self._request_key()
        if request:
            provider, key = request
            self.status.setText("Testing provider authentication…")
            self.tasks.start(partial(CredentialService.verify_key, provider, key))

    def _load_models(self) -> None:
        request = self._request_key()
        if request:
            provider, key = request
            self.status.setText("Loading models available to this key…")
            self.tasks.start(partial(_discover_provider_models, provider, key))

    def _task_succeeded(self, result) -> None:
        if isinstance(result, tuple) and len(result) == 2:
            models, error = result
            if error:
                self.status.setText(error)
            elif models:
                current = self.model.currentText().strip()
                self.model.clear()
                self.model.addItems(models)
                self.model.setCurrentText(current if current in models else "")
                self.status.setText(f"Loaded {len(models)} models. Confirm your account can access the chosen model.")
            else:
                self.status.setText("The provider returned no models.")
            return
        self.status.setText(result.message)

    def _busy_changed(self, busy: bool) -> None:
        for control in (self.provider, self.model, self.load_models, self.api_key, self.paste_key,
                        self.show_key, self.save_key, self.session_key, self.remove_key,
                        self.get_key, self.test_connection, self.save_settings):
            control.setEnabled(not busy)
        if not busy:
            self._refresh_credential_status()

    def done(self, result: int) -> None:
        if self.tasks.busy:
            self.status.setText("Wait for the provider check to finish before closing Settings.")
            return
        self.tasks.shutdown()
        super().done(result)

    def _save(self) -> None:
        provider = self._provider_id()
        model = self.model.currentText().strip()
        if provider and model:
            valid, message = ModelService.validate_model_id(model.removeprefix("models/") if provider == "gemini" else model)
            if not valid:
                self.status.setText(message)
                return
            if provider == "gemini":
                model = model.removeprefix("models/")
        updated = replace(self.config, default_provider=provider, explicit_model=model or None,
                          model_mode="manual")
        try:
            ConfigService.save(updated)
        except OSError as exc:
            QMessageBox.warning(self, "Could not save settings", str(exc))
            return
        self.accept()


def _discover_provider_models(provider: str, key: str) -> tuple[list[str], str]:
    try:
        return ModelService.discover_models(provider, key), ""
    except ProviderError as exc:
        return [], str(exc)


class HelpDialog(QDialog):
    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.setWindowTitle("CircuitGen Help")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Find installation guides, netlist examples, and command reference."))
        for label, page in (("Getting Started", "getting-started"), ("Examples", "examples"),
                            ("Command Line", "command-line")):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, path=page: QDesktopServices.openUrl(
                QUrl(f"https://ishaan-kumar0.github.io/circuitgen/docs/{path}")
            ))
            layout.addWidget(button)

class CustomizationDialog(QDialog):
    """Edit the shared schematic appearance options for one editor."""

    def __init__(self, parent, style: SchematicStyle, foreground: str | None = None,
                 optimize: bool = False) -> None:
        from PySide6.QtWidgets import QCheckBox, QDialogButtonBox, QFrame

        super().__init__(parent)
        self.setWindowTitle("Customization")
        self.schematic_style = style
        self.foreground = foreground
        self.optimize = optimize
        layout = QFormLayout(self)
        def section(text: str, *, divider: bool = True) -> None:
            if divider:
                layout.addRow(QFrame())
            heading = QLabel(text)
            layout.addRow(heading)

        section("BACKGROUND", divider=False)
        self.background = QComboBox()
        for label, mode in (("Transparent", "transparent"), ("White", "white"),
                            ("Black", "black"), ("Custom", "custom")):
            self.background.addItem(label, mode)
        custom = style.background.startswith("#")
        self.background.setCurrentIndex(self.background.findData("custom" if custom else style.background))
        layout.addRow("Background mode", self.background)
        custom_row, self.custom = self._color_row("Custom background color", style.background if custom else "#ffffff")
        custom_row.setEnabled(custom)
        self.background.currentIndexChanged.connect(
            lambda: custom_row.setEnabled(self.background.currentData() == "custom")
        )
        layout.addRow("Custom background color", custom_row)

        section("COLOR SETTINGS")
        self.colors = {}
        for name, label in (("foreground", "Base foreground"), ("component_color", "Component color"),
                            ("wire_color", "Wire color"), ("text_color", "Text color")):
            value = foreground if name == "foreground" else getattr(style, name)
            row, self.colors[name] = self._color_row(label, value)
            layout.addRow(label, row)

        section("DISPLAY OPTIONS")
        self.ids = QCheckBox("Show component IDs")
        self.ids.setChecked(style.show_component_ids)
        self.values = QCheckBox("Show component values")
        self.values.setChecked(style.show_component_values)
        self.optimize_layout = QCheckBox("Optimize layout")
        self.optimize_layout.setChecked(optimize)
        for checkbox in (self.ids, self.values, self.optimize_layout):
            layout.addRow(checkbox)
        self.error = QLabel()
        self.error.setWordWrap(True)
        layout.addRow(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Apply |
                                   QDialogButtonBox.StandardButton.Cancel |
                                   QDialogButtonBox.StandardButton.RestoreDefaults)
        apply = buttons.button(QDialogButtonBox.StandardButton.Apply)
        apply.setText("Apply && Render")
        apply.clicked.connect(self._apply)
        reset = buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults)
        reset.setText("Reset Settings")
        reset.clicked.connect(self._reset)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _color_row(self, label: str, value: str | None):
        from PySide6.QtWidgets import QWidget

        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        field = QLineEdit(value or "")
        field.setAccessibleName(label)
        field.setPlaceholderText("Default")
        layout.addWidget(field, 1)
        picker = QPushButton("Choose?")
        picker.setAccessibleName(f"Choose {label.lower()}")
        picker.clicked.connect(lambda: self._pick_color(field, label))
        layout.addWidget(picker)
        return row, field

    def _pick_color(self, field: QLineEdit, label: str) -> None:
        initial = QColor(field.text())
        color = QColorDialog.getColor(initial if initial.isValid() else QColor("#000000"), self, label)
        if color.isValid():
            field.setText(color.name())

    def _reset(self) -> None:
        self.background.setCurrentIndex(0)
        self.custom.setText("#ffffff")
        for field in self.colors.values():
            field.clear()
        self.ids.setChecked(True)
        self.values.setChecked(True)
        self.optimize_layout.setChecked(False)
        self.error.clear()

    def _apply(self) -> None:
        background = self.background.currentData()
        colors = {name: field.text().strip() or None for name, field in self.colors.items()}
        foreground = colors.pop("foreground")
        try:
            if foreground:
                try:
                    SchematicStyle(text_color=foreground)
                except ValueError:
                    raise ValueError("Base foreground must be a six-digit hex color, such as #336699.") from None
            self.schematic_style = SchematicStyle(
                background=self.custom.text().strip() if background == "custom" else background,
                show_component_ids=self.ids.isChecked(), show_component_values=self.values.isChecked(),
                **colors,
            )
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.foreground = foreground
        self.optimize = self.optimize_layout.isChecked()
        self.accept()
