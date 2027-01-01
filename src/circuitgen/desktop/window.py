"""The desktop shell owns its current document and background operations."""
from __future__ import annotations

import re
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path

from circuitgen import SchematicStyle, SpiceOptions, __version__, validate
from circuitgen._netlist_json import format_json, parse_json

from PySide6.QtCore import QEvent, Qt, QTimer, Slot
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu,
    QToolButton, QWidgetAction,
    QMessageBox, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from .ai_workflows import AIEditPanel, GenerationDialog
from .dialogs import CustomizationDialog, HelpDialog, SchematicDialog, SettingsDialog
from .editor import EditorWindow
from .editor_model import EditorModel
from .exports import EXPORT_GROUPS, export_source
from .iconography import IconMark, refresh_lucide_icons, set_lucide_icon
from .recents import Recents
from .document import Document, check_document, editor_text, open_document, save_document
from .tasks import TaskRunner
from .theme import SPACE, apply_theme, workspace_icon
from .welcome import Welcome
from .workspace import Workspace, tool


class MainWindow(QMainWindow):
    def __init__(self, welcome_window: MainWindow | None = None) -> None:
        super().__init__()
        self.setWindowTitle("CircuitGen")
        self.setWindowIcon(QApplication.windowIcon())
        self.setMinimumSize(740, 550)
        self.resize(1020, 640)
        self.welcome_window = welcome_window
        self.editors: set[MainWindow] = set()
        self._closing_editors: dict[int, MainWindow] = {}
        self._opening_window = False
        self._open_origin: MainWindow | None = None
        self.schematic_style = SchematicStyle()
        self.foreground: str | None = None
        self.optimize = False
        self._draft_name = "untitled.json"
        self._renamed = False
        self._discard_approved = False
        self.document: Document | None = None
        self.recents = Recents()
        self.dialogs: dict[str, QDialog] = {}
        self.editor: EditorWindow | None = None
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
        self.ai_panel = AIEditPanel(self)
        self.workspace.ai_panel_layout.addWidget(self.ai_panel)
        self.workspace.ai_edit_action.triggered.connect(self._toggle_ai_panel)
        self.ai_panel.provider_settings_requested.connect(self._open_provider_settings)
        self._set_dark_theme(welcome_window.dark_theme if welcome_window else
                             self.recents.settings.value("darkTheme", True, type=bool))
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
        self.welcome.open_file.connect(self.choose_file)
        self.welcome.open_recent.connect(partial(self.open_editor, action="Recent"))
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
        self.new_action = self.file_menu.addAction("New netlist", self.create_editor)
        self.new_action.setShortcut(QKeySequence.StandardKey.New)
        self.open_action = self.file_menu.addAction("Open…", self.choose_file)
        self.open_action.setShortcut(QKeySequence.StandardKey.Open)
        self.new_visual_action = self.file_menu.addAction(
            "New visual design", lambda: self.open_visual_editor())
        self.open_visual_action = self.file_menu.addAction(
            "Open in visual editor...", self._open_in_editor_file)
        self.save_action = self.file_menu.addAction("Save", self.save)
        self.save_action.setShortcut(QKeySequence.StandardKey.Save)
        self.save_as_action = self.file_menu.addAction("Save as…", self._show_save_menu)
        self.save_as_action.setShortcut(QKeySequence.StandardKey.SaveAs)
        self.editor_menu_separator = self.file_menu.addSeparator()
        self.welcome_action = self.file_menu.addAction("Close window", self._close_editor)
        self.welcome_action.setShortcut(QKeySequence.StandardKey.Close)
        quit_action = self.file_menu.addAction("&Quit")
        quit_action.setShortcut(
            QKeySequence("Alt+F4") if sys.platform == "win32" else QKeySequence.StandardKey.Quit
        )
        quit_action.triggered.connect(self._quit)
        self.view_menu = self.menuBar().addMenu("&View")
        self.theme_action = self.view_menu.addAction("Switch to light theme")
        self.theme_action.triggered.connect(self._toggle_theme)
        self.editor_view_separator = self.view_menu.addSeparator()
        self.wrap_action = self.view_menu.addAction("Wrap text")
        self.wrap_action.setCheckable(True)
        self.wrap_action.setChecked(False)
        self.wrap_action.toggled.connect(self._set_text_wrap)
        self.circuit_menu = self.menuBar().addMenu("&Circuit")
        self.format_action = self.circuit_menu.addAction("Format JSON", self.format_source)
        self.format_action.setShortcut("Ctrl+Shift+F")
        self.validate_action = self.circuit_menu.addAction("Validate", lambda: self.check(draw=False))
        self.validate_action.setShortcut("Ctrl+Shift+Return")
        self.render_action = self.circuit_menu.addAction("Render", lambda: self.check(draw=True))
        self.render_action.setShortcuts(["Ctrl+Return", "Ctrl+Enter"])
        self.visual_editor_action = self.circuit_menu.addAction(
            "Visual editor", self._open_current_in_editor)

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
        self.document_title.setToolTip("Double-click to rename")
        self.document_title.installEventFilter(self)
        self.title_stack = QStackedWidget()
        self.title_stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.title_stack.addWidget(self.document_title)
        self.title_input = QLineEdit()
        self.title_input.setAccessibleName("Netlist filename")
        self.title_input.returnPressed.connect(self._confirm_name)
        self.rename_cancel = QShortcut(QKeySequence("Escape"), self.title_input)
        self.rename_cancel.setContext(Qt.ShortcutContext.WidgetShortcut)
        self.rename_cancel.activated.connect(self._cancel_name)
        self.rename_row = QWidget()
        rename_layout = QHBoxLayout(self.rename_row)
        rename_layout.setContentsMargins(0, 0, 0, 0)
        rename_layout.setSpacing(SPACE // 2)
        rename_layout.addWidget(self.title_input, 1)
        self.title_suffix = QLabel(".json")
        rename_layout.addWidget(self.title_suffix)
        self.title_stack.addWidget(self.rename_row)
        bar.addWidget(self.title_stack, 1)
        self.customize_action = self.workspace.addAction("Customization")
        self.customize_action.triggered.connect(self._customize)
        bar.addWidget(tool(self.customize_action, icon="sliders-horizontal"))
        self.workspace.ai_edit_button = tool(self.workspace.ai_edit_action, "AI Edit", icon="sparkles")
        bar.addWidget(self.workspace.ai_edit_button)
        self.export_menu = QMenu(self)
        self.export_menu.setObjectName("exportMenu")
        self.export_menu.setMinimumWidth(264)
        for index, (heading, formats) in enumerate(EXPORT_GROUPS):
            if index:
                self.export_menu.addSeparator()
            section = QWidgetAction(self.export_menu)
            heading_label = QLabel(heading)
            heading_label.setObjectName("exportHeading")
            section.setDefaultWidget(heading_label)
            section.setText(heading)
            section.setEnabled(False)
            self.export_menu.addAction(section)
            for label, name, suffix in formats:
                action = QWidgetAction(self.export_menu)
                row = QWidget()
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(0, 5, 0, 5)
                row_layout.setSpacing(0)
                option = QWidget()
                option_layout = QHBoxLayout(option)
                option_layout.setContentsMargins(14, 0, 0, 0)
                option_layout.setSpacing(8)
                icon = "file-json" if suffix == "json" else "file"
                mark = IconMark(icon, 16, 16)
                option_layout.addWidget(mark)
                label_widget = QLabel(label)
                option_layout.addWidget(label_widget)
                row_layout.addWidget(option, 1)
                extension = QLabel(f".{suffix}")
                extension.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                row_layout.addWidget(extension)
                action.setDefaultWidget(row)
                action.setText(f"{label}\t.{suffix}")
                action.triggered.connect(lambda checked=False, f=name, ext=suffix: self._export(f, ext))
                self.export_menu.addAction(action)
        self.export_button = QToolButton()
        self.export_button.setText("Save")
        set_lucide_icon(self.export_button, "download")
        self.export_button.setProperty("variant", "export")
        self.export_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.export_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.export_button.setMenu(self.export_menu)
        bar.addWidget(self.export_button)
        render_button = tool(self.render_action, icon="play-filled", primary=True)
        render_button.setProperty("variant", "primary")
        bar.addWidget(render_button)
        self.summary = QLabel()
        self.summary.setProperty("muted", True)
        self.summary.setContentsMargins(SPACE, 0, 2 * SPACE, 0)
        self.statusBar().addPermanentWidget(self.summary)
        self.status_divider = QFrame()
        self.status_divider.setObjectName("statusDivider")
        self.status_divider.setFixedSize(1, 12)
        self.statusBar().addPermanentWidget(self.status_divider)
        self.status_divider.hide()
        self._set_busy(False)

    @property
    def path(self) -> Path | None:
        return self.document.path if self.document else None

    @Slot()
    def _toggle_theme(self) -> None:
        root = self.welcome_window or self
        dark = not self.dark_theme
        root.recents.settings.setValue("darkTheme", dark)
        root.recents.settings.sync()
        apply_theme(QApplication.instance(), dark=dark)
        for window in (root, *root.editors):
            window._update_theme(dark)

    def _set_dark_theme(self, dark: bool) -> None:
        apply_theme(QApplication.instance(), dark=dark)
        self._update_theme(dark)

    @Slot(bool)
    def _set_text_wrap(self, enabled: bool) -> None:
        self.workspace.editor.setLineWrapMode(
            self.workspace.editor.LineWrapMode.WidgetWidth if enabled
            else self.workspace.editor.LineWrapMode.NoWrap
        )

    def _update_theme(self, dark: bool) -> None:
        self.dark_theme = dark
        self.theme_action.setText("Switch to light theme" if dark else "Switch to dark theme")
        icon = workspace_icon(dark=dark)
        self.brand_mark.setPixmap(icon.pixmap(48, 48))
        self.logo.setPixmap(icon.pixmap(24, 24))
        self.workspace.editor.set_dark(dark)
        self.workspace.diagnostics.set_dark(dark)
        if hasattr(self, "ai_panel"):
            self.ai_panel.set_dark(dark)
        refresh_lucide_icons(self)
        if self.editor is not None:
            self.editor.canvas.update()

    def _new_editor_window(self) -> MainWindow:
        root = self.welcome_window or self
        editor = MainWindow(root)
        root.editors.add(editor)
        editor.setWindowState(editor.windowState() | Qt.WindowState.WindowMaximized)
        return editor

    @Slot()
    def create_editor(self) -> MainWindow:
        editor = self._new_editor_window()
        editor.new_document()
        editor._show_editor_window()
        return editor

    def open_editor(self, path: Path, *, action: str = "Open") -> bool:
        editor = self._new_editor_window()
        editor._opening_window = True
        editor._open_origin = self
        if editor.open_file(path, action=action):
            return True
        editor.close()
        return False

    def _show_editor_window(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        if self.welcome_window:
            self.welcome_window.hide()

    @Slot()
    def _close_editor(self) -> None:
        if self.welcome_window:
            self.close()
        else:
            self._show_welcome()

    @Slot()
    def _quit(self) -> None:
        root = self.welcome_window or self
        if root.tasks.busy or any(
            window.tasks.busy or window.ai_panel.tasks.busy or any(isinstance(dialog, (BomDialog, GenerationDialog)) and dialog.tasks.busy
                                     for dialog in window.dialogs.values())
            for window in (root, *root.editors)
        ):
            self.statusBar().showMessage("Wait for the current operation before quitting.")
            return
        for editor in tuple(root.editors):
            if not editor._can_discard(root._quit):
                return
            editor._discard_approved = True
            editor.close()
        root.close()

    def _show_dialog(self, key: str, factory) -> QDialog | None:
        dialog = self.dialogs.get(key)
        if dialog is None:
            dialog = factory()
            self.dialogs[key] = dialog
            dialog.finished.connect(partial(self._dialog_finished, key, dialog))
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        return dialog

    def _dialog_finished(self, key: str, dialog: QDialog, result: int) -> None:
        self.dialogs.pop(key, None)
        dialog.deleteLater()

    def open_visual_editor(self, model=None, path=None) -> EditorWindow:
        if self.editor is None:
            self.editor = EditorWindow(self)
            self.editor.saved.connect(self._editor_saved)
        if model is not None:
            if not self.editor._confirm_discard():
                self.editor.show()
                self.editor.raise_()
                return self.editor
            self.editor.path = path
            self.editor.canvas.set_model(model)
            self.editor.canvas.fit()
            self.editor._refresh_state()
        self.editor.show()
        self.editor.raise_()
        self.editor.activateWindow()
        return self.editor

    @Slot(object)
    def _editor_saved(self, path: Path) -> None:
        if self.tasks.busy:
            return
        if self.welcome_window is None and self.pages.currentWidget() is self.welcome_page:
            self.open_editor(path)
        else:
            self.open_file(path)

    @Slot()
    def _open_current_in_editor(self) -> None:
        if self.document is None:
            self.open_visual_editor()
            return
        model = EditorModel.from_netlist(self.document.netlist)
        self.open_visual_editor(model, self.document.path)

    @Slot()
    def _open_in_editor_file(self) -> None:
        directory = str(self.document.path.parent) if self.document else ""
        filename, _ = QFileDialog.getOpenFileName(
            self, "Open netlist in visual editor", directory, "JSON files (*.json)")
        if filename:
            editor = self.open_visual_editor()
            if editor._confirm_discard():
                editor.open_path(Path(filename))

    @Slot(str)
    def _welcome_action(self, action: str) -> None:
        if action == "Design":
            self.open_visual_editor()
        elif action == "Generate":
            self._show_dialog(action, lambda: self._create_generation_dialog())
        elif action == "Settings":
            self._show_dialog(action, lambda: SettingsDialog(self))
        elif action == "Help":
            self._show_dialog(action, lambda: HelpDialog(self))
        elif action in ("Render", "Validate"):
            key = f"{action} input"
            self._show_dialog(key, lambda: self._create_json_input_choice(action))
        else:
            self._choose_file(action)

    def _create_json_input_choice(self, action: str) -> JsonInputChoiceDialog:
        dialog = JsonInputChoiceDialog(self, action)
        dialog.open_file_requested.connect(partial(self._choose_file, action))
        dialog.paste_requested.connect(partial(self._show_json_input, action))
        return dialog

    def _show_json_input(self, action: str) -> None:
        self._show_dialog(f"{action} JSON", lambda: self._create_json_input(action))

    def _create_json_input(self, action: str) -> JsonInputDialog:
        dialog = JsonInputDialog(self, action)
        dialog.source_submitted.connect(partial(self._open_pasted_json, action))
        return dialog

    def _open_pasted_json(self, action: str, source: str) -> None:
        editor = self.create_editor()
        editor.workspace.editor.setPlainText(editor_text(source))
        editor.workspace.editor.document().setModified(True)
        editor._saved_source = None
        editor._update_title()
        editor.check(draw=action == "Render")

    def _create_generation_dialog(self) -> GenerationDialog:
        dialog = GenerationDialog(self)
        dialog.generated.connect(self._open_generated_document)
        dialog.provider_settings_requested.connect(self._open_provider_settings)
        return dialog

    @Slot(object)
    def _open_generated_document(self, document: Document) -> None:
        editor = self.create_editor()
        editor._activate(document, unsaved=True)
        installed = editor.workspace.show_results(document, expand=False)
        editor.document = installed
        editor.workspace.editor.document().setModified(True)
        editor._update_title()
        editor._update_workspace_summary(installed, "Generated circuit is ready. Save to keep it.")

    def _open_provider_settings(self, owner) -> None:
        dialog = self._show_dialog("Settings", lambda: SettingsDialog(self))
        if dialog is not None:
            dialog.finished.connect(owner.refresh_provider)

    @Slot(bool)
    def _toggle_ai_panel(self, visible: bool) -> None:
        self.workspace.ai_panel_slot.setVisible(visible)
        if visible:
            self.ai_panel.refresh_provider()
            if not self.workspace.editor.isReadOnly():
                self.ai_panel.instruction.setFocus()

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
            self.open_editor(Path(path), action=action)

    def open_file(self, path: Path, *, action: str = "Open") -> bool:
        if self.tasks.busy or not self._can_discard(partial(self.open_file, path, action=action)):
            return False
        self._file_action = action
        self._job = "open"
        return self.tasks.start(partial(open_document, path, draw=action != "Validate", style=self.schematic_style,
                                 foreground=self.foreground, optimize=self.optimize))

    @Slot()
    def _show_welcome(self) -> None:
        if self.tasks.busy or not self._can_discard(self._show_welcome):
            return
        self.workspace.reset("")
        self.summary.clear()
        self.status_divider.hide()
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
        self.status_divider.hide()
        if not self.tasks.busy:
            self.statusBar().showMessage("Unrendered changes  |  Structure pending  |  ERC pending")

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
        name = self._draft_name
        if self.workspace.editor.document().isModified() or self._renamed:
            name += " *"
        self.document_title.setText(name)
        self.document_title.setToolTip(f"{name} - Double-click to rename")
        self.setWindowTitle(f"{name} | CircuitGen")
        if self.title_stack.currentWidget() is self.document_title:
            self.document_title.setText(f"{Path(name).stem}.json")

    def eventFilter(self, watched, event) -> bool:
        if watched is getattr(self, "document_title", None) and event.type() == QEvent.Type.MouseButtonDblClick:
            if not self.tasks.busy:
                self.title_input.setText(Path(self._draft_name).stem)
                self.title_stack.setCurrentWidget(self.rename_row)
                self.title_input.setFocus()
                self.title_input.selectAll()
            return True
        return super().eventFilter(watched, event)

    def _cancel_name(self) -> None:
        self.title_stack.setCurrentWidget(self.document_title)
        self.workspace.editor.setFocus()

    def _confirm_name(self) -> None:
        name = self.title_input.text()
        if name.lower().endswith(".json"):
            name = name[:-5]
        if (not name.strip() or name.endswith((" ", ".")) or len(name) > 240
                or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
                or re.fullmatch(r"(CON|PRN|AUX|NUL|COM[1-9???]|LPT[1-9???])", name.split(".")[0].rstrip(), re.I)):
            self.statusBar().showMessage("Enter a valid netlist filename.")
            return
        name += ".json"
        target = (self.path.parent if self.path else Path.cwd()) / name
        if name != self._draft_name and target.exists() and target != self.path:
            self.statusBar().showMessage("That filename already exists. Choose another name.")
            return
        self._draft_name = name
        self._renamed = self.path is not None and name != self.path.name
        self._update_title()
        self._cancel_name()

    def _activate(self, document: Document | None, *, unsaved: bool = False) -> None:
        self.workspace.ai_edit_action.setChecked(False)
        self.ai_panel.reset_for_document()
        self.document = document
        self._draft_name = document.path.name if document and document.path else "untitled.json"
        self._renamed = False
        self.title_stack.setCurrentWidget(self.document_title)
        if self.pages.currentWidget() != self.workspace:
            self.pages.setCurrentWidget(self.workspace)
            self.resize(max(1100, self.width()), max(700, self.height()))
        source = document.source if document else format_json({"components": [], "nets": []})
        self._saved_source = source if document and not unsaved else None
        self.workspace.reset(source)
        self.workspace.editor.document().setModified(unsaved)
        self.summary.clear()
        self.status_divider.hide()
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
        if as_new or path is None or self._renamed:
            dialog = QFileDialog(self, "Save netlist", str(path.with_name(self._draft_name) if path else self._draft_name), "JSON files (*.json)")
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
        self.tasks.start(partial(check_document, self.path, self.workspace.editor.source(), draw=draw,
                                 style=self.schematic_style,
                                 foreground=self.foreground, optimize=self.optimize))

    @Slot()
    def _show_save_menu(self) -> None:
        if self.export_button.isEnabled():
            self.export_button.showMenu()

    def _export(self, name: str, suffix: str) -> None:
        if self.tasks.busy:
            return
        if name in ("bom-csv", "bom-json"):
            if self.pages.currentWidget() == self.workspace:
                self._show_dialog("BOM", lambda: BomDialog(
                    self, suffix, lambda: (self.path, self.workspace.editor.source()),
                    self._draft_name,
                ))
            return
        if name == "json":
            self.save(as_new=True)
            return
        source = self.workspace.editor.source()
        spice = None
        if name == "spice":
            try:
                result = validate(parse_json(source))
            except ValueError as exc:
                self._show_error(str(exc))
                return
            if result.model is None:
                self._show_error(" ".join(result.errors))
                return
            model = result.model
            grounds = [net for part in model.components.values() if part.kind == "ground"
                       for net in part.pins.values()]
            options = sorted(model.nets)
            initial = options.index(grounds[0]) if grounds and grounds[0] in options else 0
            reference, accepted = QInputDialog.getItem(
                self, "Save SPICE netlist", "Reference net (node 0)", options, initial, False
            )
            if not accepted:
                return
            phases = {}
            for part in model.components.values():
                if part.kind != "ac_source":
                    continue
                phase, accepted = QInputDialog.getDouble(
                    self, "Save SPICE netlist", f"{part.cid} small-signal phase (degrees)",
                    0.0, -360.0, 360.0, 3,
                )
                if not accepted:
                    return
                phases[part.cid] = phase
            spice = SpiceOptions(reference_net=reference, ac_phase_degrees=phases)
        stem = Path(self._draft_name).stem
        dialog = QFileDialog(self, "Save export", f"{stem}.{suffix}", f"{suffix.upper()} files (*.{suffix})")
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix(suffix)
        try:
            if not dialog.exec():
                return
            path = Path(dialog.selectedFiles()[0])
        finally:
            dialog.deleteLater()
        if self.path and (path.resolve() == self.path.resolve() or
                          (path.exists() and self.path.exists() and path.samefile(self.path))):
            self._show_error("Choose a separate destination to preserve the netlist.")
            return
        self._job = "export"
        operation = partial(export_source, source, path, name, self.schematic_style,
                            overwrite=path.exists(), spice=spice,
                            foreground=self.foreground, optimize=self.optimize)
        self.tasks.start(operation)

    @Slot()
    def _customize(self) -> None:
        def create():
            dialog = CustomizationDialog(self, self.schematic_style, self.foreground, self.optimize)
            dialog.accepted.connect(lambda: self._apply_customization(
                dialog.schematic_style, dialog.foreground, dialog.optimize,
            ))
            return dialog
        self._show_dialog("Customization", create)

    def _apply_customization(self, style: SchematicStyle, foreground: str | None = None,
                             optimize: bool = False) -> None:
        self.schematic_style = style
        self.foreground = foreground
        self.optimize = optimize
        self.check(draw=True)

    def _update_workspace_summary(self, document: Document, message: str) -> None:
        model = document.validation.model
        if model is not None:
            self.summary.setText(f"{len(model.components)} components, {len(model.nets)} nets")
            self.status_divider.show()
        report = document.validation.electrical_report
        if report is not None:
            message += (f"  |  ERC: {len(report.errors)} errors, "
                        f"{len(report.warnings)} warnings")
        self.statusBar().showMessage(message)

    def _accept_ai_document(self, document: Document) -> None:
        self.document = document
        self.workspace.show_results(document, expand=False)
        self.workspace.editor.document().setModified(True)
        self._update_title()
        self._update_workspace_summary(document, "AI edit applied; unsaved changes")

    @Slot(object)
    def _show_document(self, document: Document | Path) -> None:
        if isinstance(document, Path):
            self.statusBar().showMessage(f"Saved {document.name}")
            return
        job = self._job
        opening = job == "open"
        if opening:
            if self._file_action == "Recent" and not document.validation.valid:
                self._show_error("\n".join(document.validation.errors))
                return
            self._activate(document)
            if self._opening_window:
                self._opening_window = False
                self._open_origin = None
                self._show_editor_window()
        elif self.workspace.editor.source() != document.source:
            self._show_error("Netlist changed during the check. Run it again.")
            return

        expand = (job == "validate" or (opening and self._file_action == "Validate")
                  or not document.validation.valid)
        document = self.workspace.show_results(document, expand=expand)
        if not document.validation.valid:
            self._show_error("Structure invalid  |  ERC skipped. Fix the netlist errors before saving or rendering.")
            return
        self.document = document
        model = document.validation.model
        assert model is not None
        self.summary.setText(f"{len(model.components)} components, {len(model.nets)} nets")
        self.status_divider.show()
        report = document.validation.electrical_report
        assert report is not None
        checks = f"Structure valid  |  ERC: {len(report.errors)} errors, {len(report.warnings)} warnings"
        status = "Rendered" if document.svg else "Not rendered"
        if self.workspace.preview.source is not None:
            status = "Rendered" if self.workspace.preview.source == document.source else "Unrendered changes"
        if job == "save":
            self._saved_source = document.source
            self._draft_name = document.path.name
            self._renamed = False
            self.workspace.editor.document().setModified(False)
            self._update_title()
            self.statusBar().showMessage(f"Netlist saved  |  {status}  |  {checks}")
        elif document.render_error:
            self.statusBar().showMessage(f"Render failed  |  {checks}")
        elif document.svg:
            self.statusBar().showMessage(f"Rendered  |  {checks}")
        else:
            self.statusBar().showMessage(f"{status}  |  {checks}")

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
            self.workspace.ai_edit_action.setChecked(True)
            self.ai_panel.instruction.setFocus()

    @Slot(str)
    def _show_error(self, message: str) -> None:
        self._after_save = None
        self.statusBar().showMessage(message)
        if self._opening_window and self._open_origin:
            self._open_origin.statusBar().showMessage(message)

    @Slot(bool)
    def _set_busy(self, busy: bool) -> None:
        active = self.pages.currentWidget() == self.workspace
        self.welcome.setDisabled(busy)
        self.new_action.setDisabled(busy)
        self.open_action.setDisabled(busy)
        self.new_visual_action.setDisabled(busy)
        self.open_visual_action.setDisabled(busy)
        for action in (self.save_action, self.save_as_action, self.validate_action,
                       self.render_action, self.format_action, self.visual_editor_action,
                       self.welcome_action):
            action.setEnabled(active and not busy)
        for action in (self.save_action, self.save_as_action, self.welcome_action,
                       self.editor_menu_separator, self.editor_view_separator,
                       self.wrap_action,
                       self.workspace.hide_editor, self.workspace.zoom_in,
                       self.workspace.zoom_out, self.workspace.zoom_reset, self.workspace.fit,
                       self.workspace.ai_edit_action,
                       self.circuit_menu.menuAction()):
            action.setVisible(active)
        self.workspace.hide_editor.setEnabled(active)
        if not busy and self._opening_window:
            QTimer.singleShot(0, self.close)
        self.customize_action.setEnabled(active and not busy)
        ai_busy = getattr(getattr(self, "ai_panel", None), "tasks", None)
        self.workspace.ai_edit_action.setEnabled(active and not busy and not (ai_busy and ai_busy.busy))
        if hasattr(self, "ai_panel"):
            self.ai_panel._sync_undo()
        self.export_button.setEnabled(active and not busy)
        self.workspace.editor.setReadOnly(busy and self._job in ("open", "save"))
        if busy:
            messages = {"open": "Opening netlist…",
                        "save": "Saving…", "export": "Saving export…", "render": "Rendering…"}
            self.statusBar().showMessage(messages.get(self._job, "Checking netlist…"))
        elif self._after_save is not None:
            # The runner only accepts the next operation after it emits idle.
            then, self._after_save = self._after_save, None
            then()

    def _can_discard(self, then: Callable[[], None]) -> bool:
        if not self.workspace.editor.document().isModified() and not self._renamed:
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
        if self.tasks.busy or self.ai_panel.tasks.busy or any(isinstance(dialog, (BomDialog, GenerationDialog)) and dialog.tasks.busy
                                  for dialog in self.dialogs.values()):
            self.statusBar().showMessage("Wait for the current operation to finish before closing.")
            event.ignore()
            return
        if not self._discard_approved and not self._can_discard(self.close):
            event.ignore()
            return
        if self.editor is not None and not self.editor.close():
            event.ignore()
            return
        for dialog in list(self.dialogs.values()):
            dialog.close()
        if self.welcome_window is None:
            for editor in tuple(self.editors):
                if not editor.close():
                    event.ignore()
                    return
        self.tasks.shutdown()
        super().closeEvent(event)
        if self.welcome_window:
            root = self.welcome_window
            root.editors.discard(self)
            editor_id = id(self)
            root._closing_editors[editor_id] = self
            self.destroyed.connect(
                lambda _object=None, owner=root, key=editor_id: owner._release_closing_editor(key)
            )
            root.welcome.refresh(root.recents.entries())
            remaining = next((editor for editor in root.editors if editor.isVisible()), None)
            if remaining is not None:
                remaining.raise_()
                remaining.activateWindow()
            elif not root.editors:
                # Bind the deferred callback to the root QObject context so
                # Qt drops it if the welcome window is destroyed meanwhile.
                # A bare Python callable can outlive its wrapped C++ window.
                QTimer.singleShot(0, root, root._reopen_welcome)
            self.deleteLater()

    @Slot()
    def _reopen_welcome(self) -> None:
        if self.editors or self.isVisible():
            return
        replacement = MainWindow()
        replacement.show()

    @Slot(int)
    def _release_closing_editor(self, editor_id: int) -> None:
        self._closing_editors.pop(editor_id, None)
