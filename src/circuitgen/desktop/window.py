"""The desktop shell owns its current document and background operations."""
from __future__ import annotations

import sys
from functools import partial
from pathlib import Path

from circuitgen import __version__, render

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow,
    QScrollArea, QStackedWidget,
    QPushButton, QVBoxLayout, QWidget,
)

from .dialogs import HelpDialog, OperationDialog, SchematicDialog, SettingsDialog, TextDialog
from .iconography import lucide_icon
from .recents import Recents
from .welcome import Welcome
from .document import Document, open_document
from .tasks import TaskRunner
from .theme import SPACE, apply_theme, workspace_icon


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("CircuitGen")
        self.setWindowIcon(QApplication.windowIcon())
        self.setMinimumSize(740, 550)
        self.resize(1020, 640)
        self.document: Document | None = None
        self.recents = Recents()
        self.dialogs: dict[str, QDialog] = {}
        self._file_action = "Open"
        self._render_after_load = False
        self.tasks = TaskRunner(self)
        self.tasks.succeeded.connect(self._show_document)
        self.tasks.failed.connect(self._show_error)
        self.tasks.busy_changed.connect(self._set_busy)

        panel = QWidget(self)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(3 * SPACE, 3 * SPACE, 3 * SPACE, 3 * SPACE)
        layout.setSpacing(0)
        layout.addStretch(1)

        workspace = QWidget()
        workspace.setMaximumWidth(1000)
        content = QVBoxLayout(workspace)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(3 * SPACE)
        brand = QHBoxLayout()
        brand.setSpacing(2 * SPACE)
        self.brand_mark = QLabel()
        self.brand_mark.setPixmap(workspace_icon(dark=True).pixmap(48, 48))
        brand.addWidget(self.brand_mark, alignment=Qt.AlignmentFlag.AlignVCenter)
        heading = QLabel("CircuitGen")
        font = heading.font()
        font.setPointSizeF(22)
        font.setBold(True)
        heading.setFont(font)
        branding = QVBoxLayout()
        branding.setSpacing(2)
        branding.addWidget(heading)
        tagline = QLabel("Generate circuit schematics from text descriptions or netlists.")
        tagline.setProperty("muted", True)
        tagline.setWordWrap(True)
        branding.addWidget(tagline)
        brand.addLayout(branding, 1)
        content.addLayout(brand)

        card = QFrame()
        card.setObjectName("documentCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(3 * SPACE, 3 * SPACE, 3 * SPACE, 3 * SPACE)
        card_layout.setSpacing(SPACE)
        self.document_title = QLabel("No netlist open")
        self.document_title.setTextFormat(Qt.TextFormat.PlainText)
        self.document_title.setWordWrap(True)
        font = self.document_title.font()
        font.setPointSizeF(14)
        font.setBold(True)
        self.document_title.setFont(font)
        card_layout.addWidget(self.document_title)
        self.summary = QLabel("Open a JSON netlist to inspect its components, connections, and electrical checks.")
        self.summary.setProperty("muted", True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.summary.setWordWrap(True)
        self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.open_button = QPushButton("Open netlist…")
        self.open_button.setProperty("variant", "primary")
        self.open_button.setIcon(lucide_icon("folder-open", primary=True))
        self.open_button.clicked.connect(self.choose_file)
        card_layout.addWidget(self.summary)
        card_layout.addSpacing(SPACE)
        card_layout.addWidget(self.open_button, alignment=Qt.AlignmentFlag.AlignLeft)
        workspace_controls = QHBoxLayout()
        for label, callback in (
            ("Schematic", self._render_current),
            ("Electrical checks", self._show_checks),
            ("Welcome", self._show_welcome),
        ):
            button = QPushButton(label)
            button.setProperty("variant", "secondary")
            if label == "Schematic":
                button.setIcon(lucide_icon("eye"))
            button.clicked.connect(callback)
            workspace_controls.addWidget(button)
        workspace_controls.addStretch()
        card_layout.addLayout(workspace_controls)
        self.pages = QStackedWidget()
        self.welcome = Welcome()
        self.welcome.action.connect(self._welcome_action)
        self.welcome.open_recent.connect(self.open_file)
        self.welcome.remove_recent.connect(self._remove_recent)
        self.welcome.clear_recents.connect(self._clear_recents)
        self.welcome.refresh(self.recents.entries())
        self.pages.addWidget(self.welcome)
        self.pages.addWidget(card)
        content.addWidget(self.pages)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(workspace, 40)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(2)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(panel)
        self.setCentralWidget(scroll)

        file_menu = self.menuBar().addMenu("&File")
        quit_action = file_menu.addAction("&Quit")
        quit_action.setShortcut(
            QKeySequence("Alt+F4") if sys.platform == "win32" else QKeySequence.StandardKey.Quit
        )
        quit_action.triggered.connect(self.close)
        view_menu = self.menuBar().addMenu("&View")
        self.theme_action = view_menu.addAction("Switch to light theme")
        self.theme_action.triggered.connect(self._toggle_theme)
        self._set_dark_theme(True)
        version = QLabel(f"v{__version__}")
        version.setContentsMargins(0, 0, SPACE, 0)
        self.statusBar().addPermanentWidget(version)
        self.statusBar().showMessage("Ready")

    @Slot()
    def _toggle_theme(self) -> None:
        self._set_dark_theme(not self.dark_theme)

    def _set_dark_theme(self, dark: bool) -> None:
        self.dark_theme = dark
        apply_theme(QApplication.instance(), dark=dark)
        self.theme_action.setText("Switch to light theme" if dark else "Switch to dark theme")
        self.theme_action.setIcon(lucide_icon("sun" if dark else "moon"))
        self.brand_mark.setPixmap(workspace_icon(dark=dark).pixmap(48, 48))

    def _show_dialog(self, key: str, factory) -> None:
        dialog = self.dialogs.get(key)
        if dialog is None:
            dialog = factory()
            self.dialogs[key] = dialog
            dialog.finished.connect(partial(self._dialog_finished, key, dialog))
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _dialog_finished(self, key: str, dialog: QDialog, result: int) -> None:
        self.dialogs.pop(key, None)
        dialog.deleteLater()

    @Slot(str)
    def _welcome_action(self, action: str) -> None:
        if action == "Generate":
            self._show_dialog(action, lambda: OperationDialog(self))
        elif action == "Settings":
            self._show_dialog(action, lambda: SettingsDialog(self))
        elif action == "Help":
            self._show_dialog(action, lambda: HelpDialog(self))
        elif action == "Edit" and action in self.dialogs:
            self._show_dialog(action, lambda: self.dialogs[action])
        else:
            self._choose_file(action)

    @Slot()
    def choose_file(self) -> None:
        self._choose_file("Open")

    def _choose_file(self, action: str) -> None:
        if self.tasks.busy:
            return
        directory = str(self.document.path.parent) if self.document else ""
        title = "Open netlist" if action == "Open" else f"{action} netlist"
        path, _ = QFileDialog.getOpenFileName(self, title, directory, "JSON files (*.json)")
        if path:
            self.open_file(Path(path), action=action)

    def open_file(self, path: Path, *, action: str = "Open") -> bool:
        if self.tasks.busy:
            return False
        self._file_action = action
        return self.tasks.start(partial(open_document, path))

    @Slot()
    def _show_welcome(self) -> None:
        self.welcome.refresh(self.recents.entries())
        self.pages.setCurrentWidget(self.welcome)
        self.statusBar().showMessage("Ready")

    @Slot(object)
    def _remove_recent(self, path: Path) -> None:
        try:
            self.recents.remove(path)
        except (OSError, RuntimeError) as exc:
            self._show_error(str(exc))
        self.welcome.refresh(self.recents.entries())

    @Slot()
    def _clear_recents(self) -> None:
        try:
            self.recents.clear()
        except OSError as exc:
            self._show_error(str(exc))
        self.welcome.refresh(self.recents.entries())

    @Slot()
    def _show_checks(self) -> None:
        if self.document is None:
            return
        report = self.document.validation.electrical_report
        if report is None:
            return
        text = "Netlist structure is valid.\n\n" + report.format_text()
        dialog = self.dialogs.get("Validate")
        if dialog is not None:
            dialog.viewer.setPlainText(text)
        self._show_dialog("Validate", lambda: TextDialog(self, "Electrical checks", text))

    @Slot()
    def _render_current(self) -> None:
        if self.document is None or self.tasks.busy:
            return
        self.tasks.start(partial(render, self.document.netlist))

    def show_schematic(self, svg: str) -> None:
        dialog = self.dialogs.get("Schematic")
        if dialog is not None:
            dialog.set_svg(svg)
        self._show_dialog("Schematic", lambda: SchematicDialog(self, svg))

    @Slot(object)
    def _show_document(self, document: Document | str) -> None:
        if isinstance(document, str):
            self.show_schematic(document)
            self.statusBar().showMessage("Schematic rendered")
            return
        report = document.validation.electrical_report
        if report is None:
            self._show_error("\n".join(document.validation.errors))
            return
        self.document = document
        self.document_title.setText(document.path.name)
        summary = (
            f"{len(document.netlist['components'])} components, {len(document.netlist['nets'])} nets\n"
            f"{len(report.errors)} electrical errors, {len(report.warnings)} warnings"
        )
        self.summary.setText(summary)
        self.pages.setCurrentIndex(1)
        self.statusBar().showMessage("Netlist loaded")
        try:
            self.recents.remember(document, summary)
        except (OSError, RuntimeError) as exc:
            self._show_error(str(exc))
        self._render_after_load = self._file_action == "Render"
        if self._file_action == "Validate":
            self._show_checks()
        elif self._file_action == "Edit":
            self._show_dialog("Edit", lambda: OperationDialog(self, source=document.path))

    @Slot(str)
    def _show_error(self, message: str) -> None:
        self.statusBar().showMessage(message)
        if self._file_action == "Validate":
            dialog = self.dialogs.get("Validate")
            if dialog is not None:
                dialog.viewer.setPlainText(message)
            self._show_dialog("Validate", lambda: TextDialog(self, "Validation diagnostics", message))

    @Slot(bool)
    def _set_busy(self, busy: bool) -> None:
        self.open_button.setDisabled(busy)
        self.welcome.setDisabled(busy)
        if not busy and self._render_after_load:
            self._render_after_load = False
            self._render_current()
        if not busy:
            self._file_action = "Open"
        if busy:
            self.statusBar().showMessage("Checking netlist...")

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.tasks.busy or any(isinstance(dialog, OperationDialog) and dialog.tasks.busy
                                  for dialog in self.dialogs.values()):
            self.statusBar().showMessage("Wait for the current operation to finish before closing.")
            event.ignore()
            return
        for dialog in list(self.dialogs.values()):
            dialog.close()
        self.tasks.shutdown()
        super().closeEvent(event)
