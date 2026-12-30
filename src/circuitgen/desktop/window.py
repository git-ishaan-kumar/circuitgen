"""The desktop shell owns its current document and background operations."""
from __future__ import annotations

from functools import partial
from pathlib import Path

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow,
    QPushButton, QVBoxLayout, QWidget,
)

from .document import Document, open_document
from .tasks import TaskRunner
from .theme import SPACE, apply_theme, workspace_icon


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("CircuitGen")
        self.setWindowIcon(QApplication.windowIcon())
        self.setMinimumSize(440, 360)
        self.resize(880, 560)
        self.document: Document | None = None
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
        workspace.setMaximumWidth(620)
        content = QVBoxLayout(workspace)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(3 * SPACE)
        brand = QHBoxLayout()
        brand.setSpacing(2 * SPACE)
        self.brand_mark = QLabel()
        self.brand_mark.setPixmap(workspace_icon(dark=True).pixmap(48, 48))
        brand.addWidget(self.brand_mark)
        heading = QLabel("CircuitGen")
        font = heading.font()
        font.setPointSizeF(22)
        font.setBold(True)
        heading.setFont(font)
        brand.addWidget(heading, 1)
        branding = QVBoxLayout()
        branding.setSpacing(SPACE)
        branding.addLayout(brand)
        tagline = QLabel("Generate circuit schematics from text descriptions or netlists.")
        tagline.setProperty("muted", True)
        tagline.setWordWrap(True)
        tagline.setContentsMargins(48 + 2 * SPACE, 0, 0, 0)
        branding.addWidget(tagline)
        content.addLayout(branding)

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
        self.open_button.clicked.connect(self.choose_file)
        card_layout.addWidget(self.summary)
        card_layout.addSpacing(SPACE)
        card_layout.addWidget(self.open_button, alignment=Qt.AlignmentFlag.AlignLeft)
        content.addWidget(card)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(workspace, 6)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(2)
        self.setCentralWidget(panel)

        file_menu = self.menuBar().addMenu("&File")
        self.open_action = file_menu.addAction("&Open netlist…")
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.open_action.triggered.connect(self.choose_file)
        file_menu.addSeparator()
        quit_action = file_menu.addAction("&Quit")
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        view_menu = self.menuBar().addMenu("&View")
        dark_theme = view_menu.addAction("&Dark theme")
        dark_theme.setCheckable(True)
        dark_theme.setChecked(True)
        dark_theme.toggled.connect(self._set_dark_theme)
        self.statusBar().showMessage("Ready")

    @Slot(bool)
    def _set_dark_theme(self, dark: bool) -> None:
        apply_theme(QApplication.instance(), dark=dark)
        self.brand_mark.setPixmap(workspace_icon(dark=dark).pixmap(48, 48))

    @Slot()
    def choose_file(self) -> None:
        directory = str(self.document.path.parent) if self.document else ""
        path, _ = QFileDialog.getOpenFileName(self, "Open netlist", directory, "JSON files (*.json)")
        if path:
            self.open_file(Path(path))

    def open_file(self, path: Path) -> bool:
        return self.tasks.start(partial(open_document, path))

    @Slot(object)
    def _show_document(self, document: Document) -> None:
        report = document.validation.electrical_report
        if report is None:
            self._show_error("\n".join(document.validation.errors))
            return
        self.document = document
        self.document_title.setText(document.path.name)
        self.summary.setText(
            f"{len(document.netlist['components'])} components, {len(document.netlist['nets'])} nets\n"
            f"{len(report.errors)} electrical errors, {len(report.warnings)} warnings"
        )
        self.statusBar().showMessage("Netlist loaded")

    @Slot(str)
    def _show_error(self, message: str) -> None:
        self.statusBar().showMessage(message)

    @Slot(bool)
    def _set_busy(self, busy: bool) -> None:
        self.open_button.setDisabled(busy)
        self.open_action.setDisabled(busy)
        if busy:
            self.statusBar().showMessage("Checking netlist...")

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.tasks.busy:
            self.statusBar().showMessage("Wait for the current operation to finish before closing.")
            event.ignore()
            return
        self.tasks.shutdown()
        super().closeEvent(event)
