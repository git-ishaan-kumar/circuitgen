"""The desktop shell owns its current document and background operations."""
from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QPushButton, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from circuitgen._netlist_json import format_json, parse_json

from .document import Document, check_document, editor_text, open_document, save_document
from .tasks import TaskRunner
from .theme import SPACE, apply_theme, workspace_icon
from .workspace import Workspace, tool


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

        self._job = ""
        self._saved_source: str | None = None
        self._after_save: Callable[[], None] | None = None
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        self.pages.addWidget(self._welcome_page())
        self._build_workspace()
        self.statusBar().showMessage("Ready")

    def _welcome_page(self) -> QWidget:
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
        tagline = QLabel("Edit, render and check circuit netlists offline.")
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
        heading = QLabel("<b>Open a JSON netlist</b>")
        card_layout.addWidget(heading)
        description = QLabel("Render a schematic or check the circuit without running layout.")
        description.setProperty("muted", True)
        description.setWordWrap(True)
        card_layout.addWidget(description)
        card_layout.addSpacing(SPACE)
        buttons = QHBoxLayout()
        self.open_button = QPushButton("Render…")
        self.open_button.setProperty("variant", "primary")
        self.open_button.clicked.connect(self.choose_file)
        self.validate_button = QPushButton("Validate…")
        self.validate_button.setProperty("variant", "secondary")
        self.validate_button.clicked.connect(lambda: self.choose_file(draw=False))
        self.new_button = QPushButton("New netlist")
        self.new_button.setProperty("variant", "secondary")
        self.new_button.clicked.connect(self.new_document)
        buttons.addWidget(self.open_button)
        buttons.addWidget(self.validate_button)
        buttons.addStretch()
        buttons.addWidget(self.new_button)
        card_layout.addLayout(buttons)
        content.addWidget(card)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(workspace, 6)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(2)
        return panel

    def _build_workspace(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        self.new_action = file_menu.addAction("New netlist", self.new_document)
        self.new_action.setShortcut(QKeySequence.StandardKey.New)
        self.open_action = file_menu.addAction("Open…", self.choose_file)
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.save_action = file_menu.addAction("Save", self.save)
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_as_action = file_menu.addAction("Save as…", lambda: self.save(as_new=True))
        self.save_as_action.setShortcut(QKeySequence.StandardKey.SaveAs)
        file_menu.addSeparator()
        quit_action = file_menu.addAction("&Quit", self.close)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)

        circuit_menu = self.menuBar().addMenu("&Circuit")
        self.format_action = circuit_menu.addAction("Format JSON", self.format_source)
        self.format_action.setShortcut("Ctrl+Shift+F")
        self.validate_action = circuit_menu.addAction("Validate", lambda: self.check(draw=False))
        self.validate_action.setShortcut("Ctrl+Shift+Return")
        self.render_action = circuit_menu.addAction("Render", lambda: self.check(draw=True))
        self.render_action.setShortcuts(["Ctrl+Return", "Ctrl+Enter"])

        view_menu = self.menuBar().addMenu("&View")
        self.workspace = Workspace(view_menu, self.format_action)
        self.pages.addWidget(self.workspace)
        self.workspace.editor.modificationChanged.connect(self._update_title)
        self.workspace.checks_cleared.connect(self._on_edit)
        view_menu.addSeparator()
        dark_theme = view_menu.addAction("&Dark theme")
        dark_theme.setCheckable(True)
        dark_theme.setChecked(True)
        dark_theme.toggled.connect(self._set_dark_theme)

        bar = self.workspace.toolbar
        self.logo = QLabel()
        self.logo.setPixmap(workspace_icon(dark=True).pixmap(24, 24))
        bar.addWidget(self.logo)
        self.document_title = QLabel("No netlist open")
        self.document_title.setTextFormat(Qt.TextFormat.PlainText)
        self.document_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        bar.addWidget(self.document_title, 1)
        bar.addWidget(tool(self.open_action))
        bar.addWidget(tool(self.save_action))
        bar.addSpacing(SPACE)
        bar.addWidget(tool(self.validate_action))
        render_button = tool(self.render_action)
        render_button.setProperty("variant", "primary")
        bar.addWidget(render_button)
        self.summary = QLabel()
        self.summary.setProperty("muted", True)
        self.statusBar().addPermanentWidget(self.summary)
        self._set_busy(False)

    @property
    def path(self) -> Path | None:
        return self.document.path if self.document else None

    @Slot(bool)
    def _set_dark_theme(self, dark: bool) -> None:
        apply_theme(QApplication.instance(), dark=dark)
        icon = workspace_icon(dark=dark)
        self.brand_mark.setPixmap(icon.pixmap(48, 48))
        self.logo.setPixmap(icon.pixmap(24, 24))
        self.workspace.editor.highlighter.set_dark(dark)
        self.workspace.preview.set_dark(dark)

    def _on_edit(self) -> None:
        self.summary.clear()
        if not self.tasks.busy:
            self.statusBar().showMessage("Run Validate or Render to check your changes.")

    def _update_title(self) -> None:
        name = self.path.name if self.path else "Untitled.json"
        if self.workspace.editor.document().isModified():
            name += " *"
        self.document_title.setText(name)
        self.setWindowTitle(f"{name} | CircuitGen")

    def _activate(self, document: Document | None) -> None:
        self.document = document
        if self.pages.currentWidget() != self.workspace:
            self.pages.setCurrentWidget(self.workspace)
            self.resize(max(1100, self.width()), max(700, self.height()))
        source = document.source if document else format_json({"components": [], "nets": []})
        self._saved_source = source if document else None
        self.workspace.reset(source)
        self.summary.clear()
        self._update_title()

    @Slot()
    def new_document(self) -> None:
        if not self.tasks.busy and self._can_discard(self.new_document):
            self._activate(None)
            self._set_busy(False)
            self.statusBar().showMessage("New netlist")

    @Slot()
    def choose_file(self, *, draw: bool = True) -> None:
        directory = str(self.path.parent) if self.path else ""
        path, _ = QFileDialog.getOpenFileName(self, "Open netlist", directory, "JSON files (*.json)")
        if path:
            self.open_file(Path(path), draw=draw)

    def open_file(self, path: Path, *, draw: bool = True) -> bool:
        if self.tasks.busy or not self._can_discard(partial(self.open_file, path, draw=draw)):
            return False
        self._job = "open" if draw else "inspect"
        return self.tasks.start(partial(open_document, path, draw=draw))

    @Slot()
    def save(self, *, as_new: bool = False, then: Callable[[], None] | None = None) -> None:
        if self.tasks.busy:
            return
        path = self.path
        original = self._saved_source
        if as_new or path is None:
            dialog = QFileDialog(self, "Save netlist", str(path or "Untitled.json"), "JSON files (*.json)")
            dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("json")
            try:
                if not dialog.exec():
                    return
                path = Path(dialog.selectedFiles()[0])
            finally:
                dialog.deleteLater()
            # The native dialog confirms replacement, including for Save as.
            original = None
        self._job = "save"
        self._after_save = then
        source = self.workspace.editor.source()
        overwrite = original is not None or path.exists()
        self.tasks.start(partial(save_document, path, source, overwrite=overwrite, original=original))

    @Slot()
    def format_source(self) -> None:
        editor = self.workspace.editor
        source = editor.source()
        try:
            formatted = editor_text(format_json(parse_json(source)))
        except ValueError:
            self.check(draw=False)
            return
        if formatted != source:
            editor.replace_source(formatted)
        editor.setFocus()

    def check(self, *, draw: bool) -> None:
        if self.tasks.busy:
            return
        self._job = "render" if draw else "validate"
        self.tasks.start(partial(check_document, self.path, self.workspace.editor.source(), draw=draw))

    @Slot(object)
    def _show_document(self, document: Document) -> None:
        job = self._job
        if job in ("open", "inspect"):
            self._activate(document)
        elif self.workspace.editor.source() != document.source:
            self._show_error("Netlist changed during the check. Run it again.")
            return

        document = self.workspace.show_results(document, expand=job in ("inspect", "validate"))
        if not document.validation.valid:
            self._show_error("Fix the netlist errors before saving or rendering.")
            return
        self.document = document
        model = document.validation.model
        assert model is not None
        self.summary.setText(f"{len(model.components)} components, {len(model.nets)} nets")
        if job == "save":
            self._saved_source = document.source
            self.workspace.editor.document().setModified(False)
            self._update_title()
            self.statusBar().showMessage("Netlist saved")
        elif document.render_error:
            self.statusBar().showMessage("Render failed. See checks for details.")
        elif document.svg:
            self.statusBar().showMessage("Rendered")
        else:
            self.statusBar().showMessage("Checks complete")

    @Slot(str)
    def _show_error(self, message: str) -> None:
        self._after_save = None
        self.statusBar().showMessage(message)

    @Slot(bool)
    def _set_busy(self, busy: bool) -> None:
        active = self.pages.currentWidget() == self.workspace
        for control in (self.open_button, self.validate_button, self.new_button,
                        self.new_action, self.open_action):
            control.setDisabled(busy)
        for action in (self.save_action, self.save_as_action, self.validate_action,
                       self.render_action, self.format_action):
            action.setEnabled(active and not busy)
        self.workspace.hide_editor.setEnabled(active)
        self.workspace.editor.setReadOnly(busy and self._job in ("open", "inspect", "save"))
        if busy:
            messages = {"open": "Opening and rendering…", "inspect": "Opening and checking…",
                        "save": "Saving…", "render": "Rendering…"}
            self.statusBar().showMessage(messages.get(self._job, "Checking netlist…"))
        elif self._after_save is not None:
            # The runner only accepts the next operation after it emits idle.
            then, self._after_save = self._after_save, None
            then()

    def _can_discard(self, then: Callable[[], None]) -> bool:
        if not self.workspace.editor.document().isModified():
            return True
        buttons = QMessageBox.StandardButton
        choice = QMessageBox.question(
            self, "Unsaved changes", "Save changes to the current netlist?",
            buttons.Save | buttons.Discard | buttons.Cancel, buttons.Save,
        )
        if choice == buttons.Save:
            self.save(then=then)
        return choice == buttons.Discard

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.tasks.busy:
            self.statusBar().showMessage("Wait for the current operation to finish before closing.")
            event.ignore()
            return
        if not self._can_discard(self.close):
            event.ignore()
            return
        self.tasks.shutdown()
        super().closeEvent(event)
