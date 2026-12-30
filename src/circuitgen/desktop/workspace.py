"""Side-by-side editor and preview shared by desktop document workflows."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMenu, QSplitter, QStackedWidget,
    QToolButton, QVBoxLayout, QWidget,
)

from .diagnostics import Diagnostics
from .document import Document
from .editor import JsonEditor
from .preview import SchematicView
from .theme import SPACE


def tool(action: QAction, label: str = "") -> QToolButton:
    button = QToolButton()
    if label:
        action.setIconText(label)
        button.setAccessibleName(action.text())
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    button.setDefaultAction(action)
    return button


def _pane(title: str, body: QWidget) -> tuple[QWidget, QHBoxLayout]:
    panel = QWidget()
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    header = QFrame()
    header.setObjectName("paneHeader")
    row = QHBoxLayout(header)
    row.setContentsMargins(2 * SPACE, 5, SPACE, 5)
    row.setSpacing(4)
    row.addWidget(QLabel(f"<b>{title}</b>"))
    layout.addWidget(header)
    layout.addWidget(body, 1)
    return panel, row


class Workspace(QWidget):
    checks_cleared = Signal()
    checks_restored = Signal(object)

    def __init__(self, view_menu: QMenu, format_action: QAction) -> None:
        super().__init__()
        self.editor = JsonEditor()
        self.preview = SchematicView()
        self.diagnostics = Diagnostics()
        # Keep the last checked document so undoing back to its exact source
        # can restore its diagnostics instead of leaving them pending.
        self._checked_document: Document | None = None
        self._checks_current = False
        self._checked_expanded = False
        self.editor_pane, editor_row = _pane("Netlist", self.editor)
        editor_row.addStretch()
        editor_row.addWidget(tool(format_action))

        self.canvas = QStackedWidget()
        self.message = QLabel()
        self.message.setProperty("muted", True)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setWordWrap(True)
        self.canvas.addWidget(self.message)
        self.canvas.addWidget(self.preview)
        preview_pane, preview_row = _pane("Schematic", self.canvas)
        self.stale = QLabel("Out of date")
        self.stale.setObjectName("stale")
        preview_row.addSpacing(SPACE)
        preview_row.addWidget(self.stale)
        preview_row.addStretch()

        self.zoom_out = view_menu.addAction("Zoom out", lambda: self.preview.zoom(1 / 1.25))
        self.zoom_out.setShortcut("Ctrl+-")
        self.zoom_in = view_menu.addAction("Zoom in", lambda: self.preview.zoom(1.25))
        self.zoom_in.setShortcuts(["Ctrl++", "Ctrl+="])
        self.fit = view_menu.addAction("Fit schematic", self.preview.fit)
        self.fit.setShortcut("Ctrl+0")
        self.zoom_label = QLabel()
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_label.setMinimumWidth(self.fontMetrics().horizontalAdvance("1000%"))
        self.preview.zoom_changed.connect(lambda percent: self.zoom_label.setText(f"{percent}%"))
        preview_row.addWidget(tool(self.zoom_out, "−"))
        preview_row.addWidget(self.zoom_label)
        preview_row.addWidget(tool(self.zoom_in, "+"))
        preview_row.addWidget(tool(self.fit, "Fit"))
        self.hide_editor = view_menu.addAction("Hide editor")
        self.hide_editor.setCheckable(True)
        self.hide_editor.setShortcut("Ctrl+Shift+E")
        self.hide_editor.toggled.connect(self._toggle_editor)
        preview_row.addWidget(tool(self.hide_editor))

        self.splitter = QSplitter()
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.editor_pane)
        self.splitter.addWidget(preview_pane)
        self.splitter.setSizes([485, 515])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.toolbar = QHBoxLayout()
        self.toolbar.setSpacing(SPACE)
        self.toolbar.setContentsMargins(2 * SPACE, SPACE, 2 * SPACE, SPACE)
        layout.addLayout(self.toolbar)
        layout.addWidget(self.splitter, 1)
        layout.addWidget(self.diagnostics)
        self.editor.textChanged.connect(self._source_changed)
        self.reset("")

    def _toggle_editor(self, hidden: bool) -> None:
        self.editor_pane.setHidden(hidden)
        self.hide_editor.setText("Show editor" if hidden else "Hide editor")
        if not hidden:
            self.editor.setFocus()

    def reset(self, source: str) -> None:
        self.hide_editor.setChecked(False)
        self._checked_document = None
        self._checks_current = False
        self._checked_expanded = False
        self.diagnostics.clear()
        self.preview.clear()
        self.editor.setPlainText(source)
        self.editor.setFocus()
        self._source_changed()

    def _source_changed(self) -> None:
        source = self.editor.source()
        checked = self._checked_document
        if checked is not None and source != checked.source and self._checks_current:
            self._checked_expanded = self.diagnostics.toggle.isChecked()
            self._checks_current = False
            self.diagnostics.clear()
            self.checks_cleared.emit()
        elif checked is not None and source == checked.source and not self._checks_current:
            self._checks_current = True
            self.diagnostics.show_results(checked, expand=False)
            self.diagnostics.toggle.setChecked(self._checked_expanded)
            self.checks_restored.emit(checked)
        available = self.preview.source is not None
        self.stale.setVisible(available and source != self.preview.source)
        self.canvas.setCurrentWidget(self.preview if available else self.message)
        if not available:
            self.message.setText("Select Render to preview this netlist.")
            self.zoom_label.setText("")
        for action in (self.zoom_out, self.zoom_in, self.fit):
            action.setEnabled(available)

    def show_results(self, document: Document, *, expand: bool) -> Document:
        self._checked_document = document
        # Results are shown below; _source_changed only clears them if the
        # editor no longer holds this document's source.
        self._checks_current = True
        if document.svg and not self.preview.show_schematic(document.source, document.svg):
            document = replace(document, svg="", render_error="Qt could not display the schematic.")
            self._checked_document = document
        self._source_changed()
        if document.render_error:
            self.message.setText("Could not render this circuit. See the checks below.")
        if not document.validation.valid:
            self.hide_editor.setChecked(False)
            if document.error_line:
                self.editor.go_to_line(document.error_line)
        self.diagnostics.show_results(document, expand=expand)
        return document
