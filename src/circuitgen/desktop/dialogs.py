"""Focused desktop dialogs backed by the existing CircuitGen workflows."""
from dataclasses import replace
from functools import partial
from pathlib import Path
from PySide6.QtCore import QByteArray, QSettings, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QColorDialog, QComboBox, QDialog, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy,
    QHeaderView, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from circuitgen import CircuitError, SchematicStyle, bom, list_providers
from circuitgen.ai import PROVIDER_DISPLAY_NAMES
from circuitgen.tui.services.config import ConfigService
from circuitgen.tui.services.credentials import CredentialService, InsecureBackendError
from circuitgen.tui.services.models import ModelService, ProviderError

from .exports import bom_destination, check_destination, save_bom
from circuitgen._netlist_json import parse_json

from .iconography import set_lucide_icon
from .tasks import TaskRunner


def choose_export_destination(parent, title, suggested, suffix, source, normalize):
    """Validate the final filename before confirming replacement."""
    filename, _ = QFileDialog.getSaveFileName(
        parent, title, str(suggested), f"{suffix.upper()} files (*.{suffix})",
        options=QFileDialog.Option.DontConfirmOverwrite,
    )
    if not filename:
        return None
    destination = normalize(filename)
    check_destination(destination, source)
    overwrite = destination.exists()
    if overwrite and ConfigService.load().overwrite_confirmation:
        buttons = QMessageBox.StandardButton
        if QMessageBox.question(parent, "Replace file?", f"Replace {destination.name}?",
                                buttons.Yes | buttons.No, buttons.No) != buttons.Yes:
            return None
    return destination, overwrite


class BomDialog(QDialog):
    """Playground-style report and single-format export, adapted from PR #111."""

    def __init__(self, parent, output_format, snapshot, name):
        super().__init__(parent)
        self.setWindowTitle("Bill of materials")
        self.setObjectName("bomDialog")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.resize(760, 550)
        self.output_format = output_format
        self.snapshot = snapshot
        self.name = name
        self.result = None
        self.report_snapshot = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        heading = QLabel("Bill of materials")
        font = heading.font()
        font.setPointSizeF(font.pointSizeF() + 3)
        font.setBold(True)
        heading.setFont(font)
        layout.addWidget(heading)
        controls = QFormLayout()
        self.series = QComboBox()
        self.series.setAccessibleName("Preferred values")
        for series in ("None", "E6", "E12", "E24", "E96"):
            self.series.addItem(series)
        controls.addRow("Preferred values", self.series)
        layout.addLayout(controls)
        self.note = QLabel("Suggestions leave the circuit unchanged. Check suitability separately.")
        self.note.setWordWrap(True)
        self.note.setProperty("muted", True)
        layout.addWidget(self.note)

        scroll = QScrollArea()
        scroll.setObjectName("bomScroll")
        scroll.setWidgetResizable(True)
        content = QWidget()
        sections = QVBoxLayout(content)
        sections.setContentsMargins(0, 0, 4, 0)
        sections.setSpacing(8)
        self.sections = []
        for category, label in (("items", "Parts"), ("unknown", "Unknown physical status"),
                                ("excluded", "Excluded components")):
            title = QLabel()
            title.setObjectName("bomSection")
            table = QTableWidget(0, 5)
            table.setAccessibleName(label)
            table.setHorizontalHeaderLabels(("References", "Type", "Qty", "Values", "Details"))
            table.verticalHeader().hide()
            table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            table.setWordWrap(True)
            header = table.horizontalHeader()
            header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
            header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            sections.addWidget(title)
            sections.addWidget(table)
            self.sections.append((category, label, title, table))
        sections.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setProperty("muted", True)
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        close = QPushButton("Close")
        close.setProperty("variant", "secondary")
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        actions.addStretch()
        self.export_button = QPushButton(f"Export {output_format.upper()}")
        self.export_button.setProperty("variant", "primary")
        set_lucide_icon(self.export_button, "download", primary=True)
        self.export_button.clicked.connect(self._export)
        actions.addWidget(self.export_button)
        layout.addLayout(actions)

        self.tasks = TaskRunner(self)
        self.tasks.succeeded.connect(lambda path: self.status.setText(f"Exported {path}"))
        self.tasks.failed.connect(self.status.setText)
        self.tasks.busy_changed.connect(self._set_busy)
        self.series.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def _set_busy(self, busy):
        self.series.setDisabled(busy)
        self.export_button.setEnabled(not busy and self.result is not None)

    def refresh(self):
        self.result = None
        self.report_snapshot = self.snapshot()
        self.status.clear()
        series = self.series.currentText()
        self.note.setVisible(series != "None")
        try:
            self.result = bom(parse_json(self.report_snapshot[1]),
                              series=None if series == "None" else series)
        except (CircuitError, ValueError) as exc:
            self.status.setText(str(exc))
        for category, label, title, table in self.sections:
            rows = getattr(self.result, category) if self.result is not None else ()
            title.setText(f"{label} ({sum(row.quantity for row in rows)})")
            table.setRowCount(len(rows))
            for index, row in enumerate(rows):
                suggestion = row.suggestion
                details = (f"{suggestion.value} {row.unit} ({suggestion.deviation_percent}%)"
                           if suggestion else (row.reason or "").replace("_", " ") or "—")
                values = (", ".join(part.reference for part in row.components), row.kind,
                          row.quantity, ", ".join(part.value for part in row.components), details)
                for column, value in enumerate(values):
                    item = QTableWidgetItem()
                    item.setData(Qt.ItemDataRole.DisplayRole, value)
                    item.setToolTip(str(value))
                    table.setItem(index, column, item)
            table.resizeRowsToContents()
            table.setMinimumHeight(min(230, table.horizontalHeader().sizeHint().height()
                                       + sum(table.rowHeight(i) for i in range(len(rows))) + 4))
            table.setVisible(bool(rows))
        self._set_busy(self.tasks.busy)

    def _export(self):
        if self.tasks.busy or self.result is None:
            return
        if self.report_snapshot != self.snapshot():
            self.refresh()
            if self.result is not None:
                self.status.setText("The netlist changed. Review the updated bill of materials before exporting.")
            return
        source, _ = self.report_snapshot
        suffix = self.output_format
        base = source or Path(self.name)
        try:
            choice = choose_export_destination(
                self, f"Export bill of materials as {suffix.upper()}",
                base.with_name(f"{Path(self.name).stem}-bom.{suffix}"), suffix, source,
                lambda filename: bom_destination(filename, suffix),
            )
        except (CircuitError, OSError, ValueError) as exc:
            self.status.setText(str(exc))
            return
        if choice is None:
            return
        if self.report_snapshot != self.snapshot():
            self.refresh()
            if self.result is not None:
                self.status.setText("The netlist changed. Review the updated bill of materials before exporting.")
            return
        path, overwrite = choice
        self.tasks.start(partial(save_bom, self.result, path, suffix, overwrite=overwrite, source=source))

    def done(self, result):
        if self.tasks.busy:
            self.status.setText("Wait for the export to finish before closing.")
            return
        self.tasks.shutdown()
        super().done(result)


class SchematicDialog(QDialog):
    def __init__(self, parent, svg: str) -> None:
        super().__init__(parent)
        self.setObjectName("schematicDialog")
        self.setWindowTitle("Schematic")
        self.resize(700, 460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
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


class JsonInputChoiceDialog(QDialog):
    """Choose the existing file workflow or the new paste workflow."""

    open_file_requested = Signal()
    paste_requested = Signal()

    def __init__(self, parent, operation: str) -> None:
        super().__init__(parent)
        self.operation = operation
        self.setObjectName("jsonInputChoiceDialog")
        self.setWindowTitle(f"{operation} netlist")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)
        heading = QLabel(f"{operation} a circuit")
        heading.setObjectName("dialogHeading")
        font = heading.font()
        font.setPointSizeF(font.pointSizeF() + 2)
        font.setWeight(font.Weight.DemiBold)
        heading.setFont(font)
        layout.addWidget(heading)
        description = QLabel("Choose how you want to provide the JSON netlist.")
        description.setProperty("muted", True)
        description.setWordWrap(True)
        layout.addWidget(description)
        layout.addSpacing(8)
        source_actions = QHBoxLayout()
        source_actions.setSpacing(8)
        self.open_file = QPushButton("Open JSON file…")
        self.open_file.setProperty("variant", "primary")
        self.open_file.setMinimumHeight(38)
        self.open_file.clicked.connect(self._open_file)
        source_actions.addWidget(self.open_file, 1)
        self.paste_json = QPushButton("Paste JSON")
        self.paste_json.setProperty("variant", "secondary")
        self.paste_json.setMinimumHeight(38)
        self.paste_json.clicked.connect(self._paste_json)
        source_actions.addWidget(self.paste_json, 1)
        layout.addLayout(source_actions)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setProperty("variant", "secondary")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        layout.addSpacing(6)
        layout.addLayout(buttons)

    def _open_file(self) -> None:
        self.accept()
        self.open_file_requested.emit()

    def _paste_json(self) -> None:
        self.accept()
        self.paste_requested.emit()


class JsonInputDialog(QDialog):
    """Paste or type a netlist, then send it through the normal workspace checks."""

    source_submitted = Signal(str)

    def __init__(self, parent, operation: str) -> None:
        super().__init__(parent)
        self.operation = operation
        self.setObjectName("jsonInputDialog")
        self.setWindowTitle(f"{operation} netlist")
        self.setMinimumSize(520, 400)
        self.resize(620, 470)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(0)

        heading = QLabel(f"{operation} a circuit")
        heading.setObjectName("dialogHeading")
        font = heading.font()
        font.setPointSizeF(font.pointSizeF() + 2)
        font.setWeight(font.Weight.DemiBold)
        heading.setFont(font)
        layout.addWidget(heading)
        description = QLabel(
            "Paste or enter a JSON netlist. CircuitGen will "
            + ("render the schematic and run electrical checks." if operation == "Render"
               else "check the structure and electrical connections.")
        )
        description.setProperty("muted", True)
        description.setWordWrap(True)
        layout.addWidget(description)
        layout.addSpacing(18)

        row = QHBoxLayout()
        label = QLabel("Netlist JSON")
        label.setObjectName("dialogFieldLabel")
        row.addWidget(label)
        row.addStretch(1)
        self.paste = QPushButton("Paste from clipboard")
        self.paste.setObjectName("pasteJsonButton")
        self.paste.setProperty("variant", "secondary")
        self.paste.clicked.connect(self._paste_clipboard)
        row.addWidget(self.paste)
        layout.addLayout(row)
        layout.addSpacing(7)

        self.source = QPlainTextEdit()
        self.source.setObjectName("jsonInputText")
        self.source.setAccessibleName("JSON netlist")
        self.source.setPlaceholderText("Paste or type JSON netlist here…")
        self.source.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.source.textChanged.connect(self._update_enabled)
        layout.addWidget(self.source, 1)
        self.status = QLabel()
        self.status.setProperty("muted", True)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addSpacing(12)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setProperty("variant", "secondary")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.submit = QPushButton(operation)
        self.submit.setProperty("variant", "primary")
        self.submit.setMinimumHeight(36)
        self.submit.setEnabled(False)
        self.submit.clicked.connect(self._submit)
        buttons.addWidget(self.submit)
        layout.addLayout(buttons)

    def _paste_clipboard(self) -> None:
        text = QApplication.clipboard().text()
        if not text:
            self.status.setText("The clipboard does not contain text to paste.")
            return
        self.source.setPlainText(text)
        self.status.clear()
        self.source.setFocus()

    def _update_enabled(self) -> None:
        self.submit.setEnabled(bool(self.source.toPlainText().strip()))

    def _submit(self) -> None:
        source = self.source.toPlainText()
        if not source.strip():
            self.status.setText("Enter or paste a JSON netlist first.")
            return
        self.source_submitted.emit(source)
        self.accept()


class SettingsDialog(QDialog):
    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.setObjectName("settingsDialog")
        self.setWindowTitle("Configure provider")
        self.config = ConfigService.load()
        self.resize(680, 420)
        self.setMinimumWidth(600)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)
        form = QGridLayout()
        form.setColumnMinimumWidth(0, 104)
        form.setColumnStretch(1, 1)
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(10)
        layout.addLayout(form)
        self.provider = QComboBox()
        self.provider.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.provider.addItem("Choose a provider", "")
        for provider_id in list_providers():
            self.provider.addItem(PROVIDER_DISPLAY_NAMES[provider_id], provider_id)
        selected = self.provider.findData(self.config.default_provider)
        self.provider.setCurrentIndex(max(0, selected))
        self.provider.currentIndexChanged.connect(self._provider_changed)
        form.addWidget(QLabel("Provider"), 0, 0)
        form.addWidget(self.provider, 0, 1)

        model_row = QHBoxLayout()
        model_row.setSpacing(8)
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.model.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.model.setCurrentText(self.config.explicit_model or "")
        self.model.setPlaceholderText("Choose or enter a model ID")
        model_row.addWidget(self.model, 1)
        self.load_models = QPushButton("Load models")
        self.load_models.setProperty("variant", "secondary")
        self.load_models.clicked.connect(self._load_models)
        model_row.addWidget(self.load_models)
        form.addWidget(QLabel("Model"), 1, 0)
        form.addLayout(model_row, 1, 1)

        self.credential_status = QLabel()
        self.credential_status.setWordWrap(True)
        self.credential_status.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        form.addWidget(QLabel("API key status"), 2, 0, Qt.AlignmentFlag.AlignTop)
        form.addWidget(self.credential_status, 2, 1)
        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        self.api_key = QLineEdit()
        self.api_key.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.api_key.setPlaceholderText("Paste API key")
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setClearButtonEnabled(True)
        key_row.addWidget(self.api_key, 1)
        self.paste_key = QPushButton()
        self.paste_key.setProperty("iconOnly", True)
        self.paste_key.setToolTip("Paste API key from clipboard")
        self.paste_key.setAccessibleName(self.paste_key.toolTip())
        set_lucide_icon(self.paste_key, "clipboard-paste")
        self.paste_key.setProperty("variant", "secondary")
        self.paste_key.clicked.connect(self._paste_key)
        key_row.addWidget(self.paste_key)
        self.show_key = QPushButton()
        self.show_key.setProperty("iconOnly", True)
        self.show_key.setToolTip("Show API key")
        self.show_key.setAccessibleName(self.show_key.toolTip())
        set_lucide_icon(self.show_key, "eye")
        self.show_key.setProperty("variant", "secondary")
        self.show_key.setCheckable(True)
        self.show_key.toggled.connect(self._toggle_key_visibility)
        key_row.addWidget(self.show_key)
        form.addWidget(QLabel("API key"), 3, 0)
        form.addLayout(key_row, 3, 1)

        credential_actions = QGridLayout()
        credential_actions.setHorizontalSpacing(8)
        credential_actions.setVerticalSpacing(8)
        self.save_key = QPushButton("Save key")
        self.save_key.setProperty("variant", "secondary")
        self.save_key.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.save_key.clicked.connect(self._save_key)
        credential_actions.addWidget(self.save_key, 0, 0, 1, 2)
        self.session_key = QPushButton("Use for this session")
        self.session_key.setProperty("variant", "secondary")
        self.session_key.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.session_key.clicked.connect(self._use_session_key)
        credential_actions.addWidget(self.session_key, 1, 0)
        self.remove_key = QPushButton("Remove saved key")
        self.remove_key.setProperty("variant", "destructive")
        self.remove_key.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.remove_key.clicked.connect(self._remove_key)
        credential_actions.addWidget(self.remove_key, 1, 1)
        self.get_key = QPushButton("Get API key")
        self.get_key.setProperty("variant", "secondary")
        self.get_key.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.get_key.clicked.connect(self._open_key_page)
        credential_actions.addWidget(self.get_key, 2, 1)
        credential_actions.setColumnStretch(0, 1)
        credential_actions.setColumnStretch(1, 1)
        layout.addLayout(credential_actions)

        self.test_connection = QPushButton("Test connection")
        self.test_connection.setProperty("variant", "secondary")
        self.test_connection.clicked.connect(self._test_connection)
        credential_actions.addWidget(self.test_connection, 2, 0)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addSpacing(6)

        self.save_settings = QPushButton("Save settings")
        self.save_settings.setProperty("variant", "primary")
        self.save_settings.setMinimumWidth(130)
        self.save_settings.clicked.connect(self._save)
        self.save_row = QHBoxLayout()
        self.save_row.addStretch(1)
        self.save_row.addWidget(self.save_settings)
        layout.addLayout(self.save_row)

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
            "none": ("No API key configured. Enter a key to save it or use it for this session."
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
        self.show_key.setToolTip("Hide API key" if visible else "Show API key")
        self.show_key.setAccessibleName(self.show_key.toolTip())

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



class FirstRunProviderDialog(SettingsDialog):
    """Introduce provider setup using the regular configuration controls."""

    dismissed_key = "providerSetupDismissed"
    _dismiss_result = 2

    def __init__(self, parent, preferences: QSettings) -> None:
        super().__init__(parent)
        self.preferences = preferences
        intro = QVBoxLayout()
        intro.setSpacing(6)
        heading = QLabel("Welcome to CircuitGen")
        font = heading.font()
        font.setPointSizeF(font.pointSizeF() + 2)
        font.setWeight(font.Weight.DemiBold)
        heading.setFont(font)
        intro.addWidget(heading)
        description = QLabel(
            "Configure an AI provider to generate circuits from a description or edit netlists with AI. "
            "You can render and validate netlists without setting up a provider."
        )
        description.setWordWrap(True)
        description.setProperty("muted", True)
        intro.addWidget(description)
        self.layout().insertLayout(0, intro)
        self.save_row.setSpacing(10)
        self.remind_later = QPushButton("Remind me later")
        self.remind_later.setProperty("variant", "secondary")
        self.remind_later.clicked.connect(self.reject)
        self.save_row.insertWidget(1, self.remind_later)
        self.dismiss_prompt = QPushButton("Don't remind me again")
        self.dismiss_prompt.setProperty("variant", "secondary")
        self.dismiss_prompt.clicked.connect(lambda: self.done(self._dismiss_result))
        self.save_row.insertWidget(2, self.dismiss_prompt)
        self.adjustSize()

    def done(self, result: int) -> None:
        if not self.tasks.busy and result in (QDialog.DialogCode.Accepted, self._dismiss_result):
            self.preferences.setValue(self.dismissed_key, True)
            self.preferences.sync()
            if self.preferences.status() != QSettings.Status.NoError:
                self.status.setText("Could not save the reminder preference.")
                return
        super().done(result)


def _discover_provider_models(provider: str, key: str) -> tuple[list[str], str]:
    try:
        return ModelService.discover_models(provider, key), ""
    except ProviderError as exc:
        return [], str(exc)


class HelpDialog(QDialog):
    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.setObjectName("helpDialog")
        self.setWindowTitle("CircuitGen Help")
        self.resize(430, 300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(10)
        heading = QLabel("Help and resources")
        heading.setObjectName("dialogHeading")
        font = heading.font()
        font.setPointSizeF(font.pointSizeF() + 2)
        font.setWeight(font.Weight.DemiBold)
        heading.setFont(font)
        intro = QVBoxLayout()
        intro.setSpacing(3)
        heading.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        intro.addWidget(heading)
        description = QLabel("Find installation guides, netlist examples, and command reference.")
        description.setProperty("muted", True)
        description.setWordWrap(True)
        description.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        intro.addWidget(description)
        layout.addLayout(intro)
        layout.addSpacing(8)
        for label, page in (("Getting Started", "getting-started"), ("Examples", "examples"),
                            ("Command Line", "command-line")):
            button = QPushButton(label)
            button.setProperty("variant", "secondary")
            button.setMinimumHeight(36)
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
        self.setObjectName("customizationDialog")
        self.setWindowTitle("Customization")
        self.resize(590, 560)
        self.schematic_style = style
        self.foreground = foreground
        self.optimize = optimize
        layout = QFormLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setHorizontalSpacing(16)
        layout.setVerticalSpacing(8)
        layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        def section(text: str, *, divider: bool = True) -> None:
            if divider:
                divider = QFrame()
                divider.setObjectName("dialogSectionDivider")
                divider.setFixedHeight(1)
                layout.addRow(divider)
            heading = QLabel(text)
            heading.setObjectName("dialogSectionHeading")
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
        apply.setProperty("variant", "primary")
        apply.clicked.connect(self._apply)
        reset = buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults)
        reset.setText("Reset Settings")
        reset.setProperty("variant", "secondary")
        reset.clicked.connect(self._reset)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setProperty("variant", "secondary")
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
        picker = QPushButton("Choose…")
        picker.setProperty("variant", "secondary")
        picker.setAccessibleName(f"Choose {label.lower()}")
        picker.clicked.connect(lambda: self._pick_color(field, label))
        layout.addWidget(picker)
        return row, field

    def _pick_color(self, field: QLineEdit, label: str) -> None:
        initial = QColor(field.text())
        color = QColorDialog.getColor(
            initial if initial.isValid() else QColor("#000000"), self, label,
            QColorDialog.ColorDialogOption.DontUseNativeDialog,
        )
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
