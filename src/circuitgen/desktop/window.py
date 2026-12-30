"""The desktop shell owns its current document and background operations."""
from __future__ import annotations

import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path

from circuitgen import __version__
from circuitgen._netlist_json import format_json, parse_json

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from .dialogs import HelpDialog, OperationDialog, SchematicDialog, SettingsDialog
from .iconography import lucide_icon
from .recents import Recents
from .document import Document, check_document, editor_text, open_document, save_document
from .tasks import TaskRunner
from .theme import SPACE, apply_theme, workspace_icon
from .welcome import Welcome
from .workspace import Workspace, tool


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
        self.tasks = TaskRunner(self)
        self.tasks.succeeded.connect(self._show_document)
        self.tasks.failed.connect(self._show_error)
        self.tasks.busy_changed.connect(self._set_busy)

        self._job = ""
        self._saved_source: str | None = None
        self._after_save: Callable[[], None] | None = None
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        self.welcome_page = self._welcome_page()
        self.pages.addWidget(self.welcome_page)
        self._build_workspace()
        self._set_dark_theme(True)
        version = QLabel(f"v{__version__}")
        version.setContentsMargins(0, 0, SPACE, 0)
        self.statusBar().addPermanentWidget(version)
        self.statusBar().showMessage("Ready")

    def _welcome_page(self) -> QScrollArea:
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

        self.welcome = Welcome()
        self.welcome.action.connect(self._welcome_action)
        self.welcome.open_recent.connect(partial(self.open_file, action="Recent"))
        self.welcome.remove_recent.connect(self._remove_recent)
        self.welcome.clear_recents.connect(self._clear_recents)
        self.welcome.refresh(self.recents.entries())
        content.addWidget(self.welcome)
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
        return scroll

    def _build_workspace(self) -> None:
        self.file_menu = self.menuBar().addMenu("&File")
        self.new_action = self.file_menu.addAction("New netlist", self.new_document)
        self.new_action.setShortcut(QKeySequence.StandardKey.New)
        self.open_action = self.file_menu.addAction("Open…", self.choose_file)
        self.open_action.setIcon(lucide_icon("folder-open"))
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.save_action = self.file_menu.addAction("Save", self.save)
        self.save_action.setIcon(lucide_icon("save"))
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_as_action = self.file_menu.addAction("Save as…", lambda: self.save(as_new=True))
        self.save_as_action.setShortcut(QKeySequence.StandardKey.SaveAs)
        self.welcome_action = self.file_menu.addAction("Welcome", self._show_welcome)
        self.file_menu.addSeparator()
        quit_action = self.file_menu.addAction("&Quit")
        quit_action.setShortcut(
            QKeySequence("Alt+F4") if sys.platform == "win32" else QKeySequence.StandardKey.Quit
        )
        quit_action.triggered.connect(self.close)
        self.view_menu = self.menuBar().addMenu("&View")
        self.theme_action = self.view_menu.addAction("Switch to light theme")
        self.theme_action.triggered.connect(self._toggle_theme)
        self.view_menu.addSeparator()
        self.circuit_menu = self.menuBar().addMenu("&Circuit")
        self.format_action = self.circuit_menu.addAction("Format JSON", self.format_source)
        self.format_action.setShortcut("Ctrl+Shift+F")
        self.validate_action = self.circuit_menu.addAction("Validate", lambda: self.check(draw=False))
        self.validate_action.setIcon(lucide_icon("shield-check"))
        self.validate_action.setShortcut("Ctrl+Shift+Return")
        self.render_action = self.circuit_menu.addAction("Render", lambda: self.check(draw=True))
        self.render_action.setIcon(lucide_icon("eye", primary=True))
        self.render_action.setShortcuts(["Ctrl+Return", "Ctrl+Enter"])

        self.workspace = Workspace(self.view_menu, self.format_action)
        self.pages.addWidget(self.workspace)
        self.workspace.editor.modificationChanged.connect(self._update_title)
        self.workspace.checks_cleared.connect(self._on_edit)
        self.workspace.checks_restored.connect(self._on_checks_restored)
        bar = self.workspace.toolbar
        self.logo = QLabel()
        bar.addWidget(self.logo)
        self.document_title = QLabel("No netlist open")
        self.document_title.setTextFormat(Qt.TextFormat.PlainText)
        self.document_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        bar.addWidget(self.document_title, 1)
        bar.addWidget(tool(self.welcome_action))
        self.open_button = tool(self.open_action)
        bar.addWidget(self.open_button)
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

    @Slot()
    def _toggle_theme(self) -> None:
        self._set_dark_theme(not self.dark_theme)

    def _set_dark_theme(self, dark: bool) -> None:
        self.dark_theme = dark
        apply_theme(QApplication.instance(), dark=dark)
        self.theme_action.setText("Switch to light theme" if dark else "Switch to dark theme")
        self.theme_action.setIcon(lucide_icon("sun" if dark else "moon"))
        icon = workspace_icon(dark=dark)
        self.brand_mark.setPixmap(icon.pixmap(48, 48))
        self.logo.setPixmap(icon.pixmap(24, 24))
        self.workspace.editor.highlighter.set_dark(dark)
        self.workspace.preview.set_dark(dark)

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
        directory = str(self.path.parent) if self.path else ""
        title = "Open netlist" if action == "Open" else f"{action} netlist"
        path, _ = QFileDialog.getOpenFileName(self, title, directory, "JSON files (*.json)")
        if path:
            self.open_file(Path(path), action=action)

    def open_file(self, path: Path, *, action: str = "Open") -> bool:
        if self.tasks.busy or not self._can_discard(partial(self.open_file, path, action=action)):
            return False
        self._file_action = action
        self._job = "open"
        return self.tasks.start(partial(open_document, path, draw=action != "Validate"))

    @Slot()
    def _show_welcome(self) -> None:
        if self.tasks.busy or not self._can_discard(self._show_welcome):
            return
        self.workspace.reset("")
        self.summary.clear()
        self.setWindowTitle("CircuitGen")
        self.welcome.refresh(self.recents.entries())
        self.pages.setCurrentWidget(self.welcome_page)
        self._set_busy(False)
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

    def show_schematic(self, svg: str) -> None:
        dialog = self.dialogs.get("Schematic")
        if dialog is not None:
            dialog.set_svg(svg)
        self._show_dialog("Schematic", lambda: SchematicDialog(self, svg))

    def _on_edit(self) -> None:
        self.summary.clear()
        if not self.tasks.busy:
            self.statusBar().showMessage("Run Validate or Render to check your changes.")

    @Slot(object)
    def _on_checks_restored(self, document: Document) -> None:
        # Undoing back to the checked source restores its summary too.
        model = document.validation.model
        if document.validation.valid and model is not None:
            self.summary.setText(f"{len(model.components)} components, {len(model.nets)} nets")
        else:
            self.summary.clear()
        if self.tasks.busy:
            return
        if not document.validation.valid:
            self.statusBar().showMessage("Fix the netlist errors before saving or rendering.")
        elif document.render_error:
            self.statusBar().showMessage("Render failed. See checks for details.")
        elif document.svg:
            self.statusBar().showMessage("Rendered")
        else:
            self.statusBar().showMessage("Checks complete")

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
        if editor.isVisible():
            # Formatting from the menu/shortcut while the editor is hidden
            # must not move keyboard focus into the hidden pane.
            editor.setFocus()

    def check(self, *, draw: bool) -> None:
        if self.tasks.busy:
            return
        self._job = "render" if draw else "validate"
        self.tasks.start(partial(check_document, self.path, self.workspace.editor.source(), draw=draw))

    @Slot(object)
    def _show_document(self, document: Document) -> None:
        job = self._job
        opening = job == "open"
        if opening:
            if self._file_action == "Recent" and not document.validation.valid:
                self._show_error("\n".join(document.validation.errors))
                return
            self._activate(document)
        elif self.workspace.editor.source() != document.source:
            self._show_error("Netlist changed during the check. Run it again.")
            return

        expand = job == "validate" or (opening and self._file_action == "Validate")
        document = self.workspace.show_results(document, expand=expand)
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

        if opening or job == "save":
            report = document.validation.electrical_report
            assert report is not None and document.path is not None
            summary = (f"{self.summary.text()}\n"
                       f"{len(report.errors)} electrical errors, {len(report.warnings)} warnings")
            try:
                self.recents.remember(document, summary)
            except (OSError, RuntimeError) as exc:
                self.statusBar().showMessage(str(exc))
        if opening and self._file_action == "Edit":
            self._show_dialog("Edit", lambda: OperationDialog(self, source=document.path))

    @Slot(str)
    def _show_error(self, message: str) -> None:
        self._after_save = None
        self.statusBar().showMessage(message)

    @Slot(bool)
    def _set_busy(self, busy: bool) -> None:
        active = self.pages.currentWidget() == self.workspace
        self.welcome.setDisabled(busy)
        self.new_action.setDisabled(busy)
        self.open_action.setDisabled(busy)
        for action in (self.save_action, self.save_as_action, self.validate_action,
                       self.render_action, self.format_action, self.welcome_action):
            action.setEnabled(active and not busy)
        self.workspace.hide_editor.setEnabled(active)
        self.workspace.editor.setReadOnly(busy and self._job in ("open", "save"))
        if busy:
            messages = {"open": "Opening netlist…",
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
        if self.tasks.busy or any(isinstance(dialog, OperationDialog) and dialog.tasks.busy
                                  for dialog in self.dialogs.values()):
            self.statusBar().showMessage("Wait for the current operation to finish before closing.")
            event.ignore()
            return
        if not self._can_discard(self.close):
            event.ignore()
            return
        for dialog in list(self.dialogs.values()):
            dialog.close()
        self.tasks.shutdown()
        super().closeEvent(event)
