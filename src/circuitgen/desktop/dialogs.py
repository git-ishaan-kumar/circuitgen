"""Focused desktop dialogs backed by the existing CircuitGen workflows."""
from dataclasses import replace
from functools import partial
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout,
)

from circuitgen import CircuitError, edit, export_netlist, list_providers, load_netlist
from circuitgen._netlist_json import format_json
from circuitgen.tui.services.config import ConfigService
from circuitgen.tui.services.credentials import CredentialService

from .iconography import lucide_icon
from .tasks import TaskRunner


class TextDialog(QDialog):
    def __init__(self, parent, title: str, text: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(600, 400)
        layout = QVBoxLayout(self)
        self.viewer = QPlainTextEdit(text)
        self.viewer.setReadOnly(True)
        layout.addWidget(self.viewer)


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
        buttons = QHBoxLayout()
        self.submit = QPushButton("Propose edit" if source else "Generate")
        self.submit.setProperty("variant", "primary")
        self.submit.setIcon(lucide_icon("pencil" if source else "sparkles", primary=True))
        self.submit.clicked.connect(self._submit)
        self.save = QPushButton("Save netlist...")
        self.save.setIcon(lucide_icon("save"))
        self.save.setEnabled(False)
        self.save.clicked.connect(self._save)
        buttons.addWidget(self.submit)
        buttons.addWidget(self.save)
        if not source:
            self.preview_button = QPushButton("Preview schematic")
            self.preview_button.setIcon(lucide_icon("eye"))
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
        operation = (partial(edit_file, self.source, instruction) if self.source else
                     partial(ConfigService.load().generate, instruction, output=None, output_format="svg"))
        self.result = None
        self.output.clear()
        self.status.setText("Waiting for the provider...")
        self.tasks.start(operation)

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
        self.parentWidget().open_file(path)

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
        layout = QFormLayout(self)
        self.provider = QComboBox()
        self.provider.addItems(["", *list_providers()])
        self.provider.setCurrentText(self.config.default_provider)
        self.model = QLineEdit(self.config.explicit_model or "")
        layout.addRow("Provider", self.provider)
        layout.addRow("Model", self.model)
        hint = QLabel("Uses saved CLI credentials or the provider's API key environment variable.")
        hint.setWordWrap(True)
        layout.addRow(hint)
        save = QPushButton("Save settings")
        save.clicked.connect(self._save)
        layout.addRow(save)

    def _save(self) -> None:
        updated = replace(self.config, default_provider=self.provider.currentText(),
                          explicit_model=self.model.text().strip() or None)
        try:
            ConfigService.save(updated)
        except OSError as exc:
            QMessageBox.warning(self, "Could not save settings", str(exc))
            return
        self.accept()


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
