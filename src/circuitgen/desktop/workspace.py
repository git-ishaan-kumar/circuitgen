"""Side-by-side editor and preview shared by desktop document workflows."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction, QFontDatabase
from PySide6.QtWidgets import (
    QApplication, QFrame, QGraphicsView, QHBoxLayout, QLabel, QMenu, QSplitter, QStackedWidget,
    QToolButton, QVBoxLayout, QWidget,
)

from .diagnostics import Diagnostics
from .document import Document
from .editor import JsonEditor
from .preview import SchematicView
from .iconography import lucide_icon, set_lucide_icon
from .theme import SPACE


def tool(action: QAction, label: str = "", *, icon: str = "", icon_only: bool = False,
         primary: bool = False) -> QToolButton:
    button = QToolButton()
    button.setDefaultAction(action)
    if icon:
        button.setProperty("circuitgenLucideName", icon)
        button.setProperty("circuitgenLucidePrimary", primary)

    def sync() -> None:
        if label:
            button.setText(label)
        icon_name = button.property("circuitgenLucideName")
        if icon_name:
            button.setIcon(lucide_icon(icon_name, primary=primary))
        button.setAccessibleName(label or action.text())

    action.changed.connect(sync)
    button.setIconSize(QSize(16, 16))
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly if icon_only
                              else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    if icon_only:
        button.setProperty("variant", "toolbarIcon")
    sync()
    return button


def _pane(title: str, body: QWidget) -> tuple[QWidget, QHBoxLayout, QLabel]:
    panel = QWidget()
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    header = QFrame()
    header.setObjectName("paneHeader")
    row = QHBoxLayout(header)
    row.setContentsMargins(2 * SPACE, 5, SPACE, 5)
    row.setSpacing(4)
    heading = QLabel(f"<b>{title}</b>")
    row.addWidget(heading)
    layout.addWidget(header)
    layout.addWidget(body, 1)
    return panel, row, heading


class Workspace(QWidget):
    checks_cleared = Signal()
    checks_restored = Signal(object)

    def __init__(self, view_menu: QMenu, format_action: QAction) -> None:
        super().__init__()
        self.setObjectName("editorWorkspace")
        font = self.font()
        families = QFontDatabase.families()
        for family in ("Inter", "Segoe UI"):
            if family in families:
                font.setFamily(family)
                break
        font.setPointSizeF(10)
        self.setFont(font)
        self.editor = JsonEditor()
        self.preview = SchematicView()
        self.diagnostics = Diagnostics()
        # Keep the last checked document so undoing back to its exact source
        # can restore its diagnostics instead of leaving them pending.
        self._checked_document: Document | None = None
        self._checks_current = False
        self._checked_expanded = False
        self.editor_pane, editor_row, _ = _pane("Netlist", self.editor)
        editor_row.addStretch()
        editor_row.addWidget(tool(format_action, "Format", icon="code"))
        self.copy_action = QAction("Copy", self)
        self.copy_action.triggered.connect(lambda: QApplication.clipboard().setText(self.editor.source()))
        editor_row.addWidget(tool(self.copy_action, icon="copy"))

        self.canvas = QStackedWidget()
        self.message = QLabel()
        self.message.setProperty("muted", True)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setWordWrap(True)
        self.canvas.addWidget(self.message)
        self.canvas.addWidget(self.preview)
        preview_pane, preview_row, self.preview_heading = _pane("Preview", self.canvas)
        self.stale = QLabel("Unrendered changes")
        self.stale.setObjectName("stale")
        preview_row.addSpacing(SPACE)
        preview_row.addWidget(self.stale)
        preview_row.addStretch()

        self.zoom_out = view_menu.addAction("Zoom out", lambda: self.preview.zoom(1 / 1.25))
        self.zoom_out.setShortcut("Ctrl+-")
        self.zoom_in = view_menu.addAction("Zoom in", lambda: self.preview.zoom(1.25))
        self.zoom_in.setShortcuts(["Ctrl++", "Ctrl+="])
        self.zoom_reset = view_menu.addAction("Reset zoom", self.preview.reset_zoom)
        self.fit = view_menu.addAction("Fit schematic", self.preview.fit)
        self.fit.setShortcut("Ctrl+0")
        self.zoom_label = QLabel()
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_label.setMinimumWidth(self.fontMetrics().horizontalAdvance("1000%"))
        self.preview.zoom_changed.connect(lambda percent: self.zoom_label.setText(f"{percent}%"))
        self.pan = QAction("Pan", self, checkable=True, checked=True)
        self.pan.toggled.connect(lambda enabled: self.preview.setDragMode(
            QGraphicsView.DragMode.ScrollHandDrag if enabled else QGraphicsView.DragMode.NoDrag
        ))
        preview_row.addWidget(tool(self.pan, icon="hand", icon_only=True))
        preview_row.addWidget(tool(self.zoom_out, icon="zoom-out", icon_only=True))
        preview_row.addWidget(self.zoom_label)
        preview_row.addWidget(tool(self.zoom_in, icon="zoom-in", icon_only=True))
        self.zoom_reset_button = tool(self.zoom_reset, icon="rotate-ccw", icon_only=True)
        self.zoom_reset_button.setToolTip("Reset zoom to 100%")
        self.zoom_reset_button.setAccessibleName("Reset zoom to 100%")
        preview_row.addWidget(self.zoom_reset_button)
        preview_row.addWidget(tool(self.fit, icon="maximize", icon_only=True))
        self.hide_editor = view_menu.addAction("Hide editor")
        self.hide_editor.setCheckable(True)
        self.hide_editor.setShortcut("Ctrl+Shift+E")
        self.hide_editor.toggled.connect(self._toggle_editor)
        self.hide_button = tool(self.hide_editor, icon_only=True)
        set_lucide_icon(self.hide_button, "panel-left-close")
        preview_row.addWidget(self.hide_button)

        self.splitter = QSplitter()
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.editor_pane)
        self.splitter.addWidget(preview_pane)
        self.splitter.setSizes([485, 515])
        self._editor_sizes = self.splitter.sizes()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.toolbar = QHBoxLayout()
        self.toolbar.setSpacing(SPACE)
        self.toolbar.setContentsMargins(2 * SPACE, SPACE, 2 * SPACE, SPACE)
        layout.addLayout(self.toolbar)
        self.ai_panel_slot = QWidget()
        self.ai_panel_layout = QVBoxLayout(self.ai_panel_slot)
        self.ai_panel_layout.setContentsMargins(0, 0, 0, 0)
        self.ai_panel_layout.setSpacing(0)
        self.ai_panel_slot.hide()
        layout.addWidget(self.ai_panel_slot)
        layout.addWidget(self.splitter, 1)
        layout.addWidget(self.diagnostics)
        self.editor.textChanged.connect(self._source_changed)
        self.reset("")

        self.ai_edit_action = QAction("AI Edit", self)
        self.ai_edit_action.setCheckable(True)
        self.ai_edit_action.setShortcut("Ctrl+Shift+A")
        self.ai_edit_action.toggled.connect(self.ai_panel_slot.setVisible)

    def _toggle_editor(self, hidden: bool) -> None:
        if hidden:
            self._editor_sizes = self.splitter.sizes()
        self.editor_pane.setHidden(hidden)
        if not hidden and any(self._editor_sizes):
            self.splitter.setSizes(self._editor_sizes)
        self.hide_editor.setText("Restore editor" if hidden else "Hide editor")
        self.hide_button.setAccessibleName(self.hide_editor.text())
        set_lucide_icon(self.hide_button, "panel-left-open" if hidden else "panel-left-close")
        if not hidden:
            self.editor.setFocus()

    def reset(self, source: str) -> None:
        self.hide_editor.setChecked(False)
        self._checked_document = None
        self._checks_current = False
        self._checked_expanded = False
        self._initial_source = source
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
        self.stale.setVisible(source != (self.preview.source if available else self._initial_source))
        self.canvas.setCurrentWidget(self.preview if available else self.message)
        if not available:
            self.message.setText("Select Render to preview this netlist.")
            self.zoom_label.setText("")
        for action in (self.pan, self.zoom_out, self.zoom_in, self.zoom_reset, self.fit):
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
