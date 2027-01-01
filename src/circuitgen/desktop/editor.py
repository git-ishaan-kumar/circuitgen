"""Desktop editors: the JSON netlist editor and the visual circuit editor."""
from __future__ import annotations

from functools import partial
from pathlib import Path

from PySide6.QtCore import QMimeData, QRect, QRegularExpression, Qt, QTimer, Signal, Slot
from PySide6.QtGui import (
    QAction, QColor, QDrag, QFont, QFontDatabase, QKeySequence, QPainter, QPaintEvent,
    QPalette, QResizeEvent, QSyntaxHighlighter, QTextCursor,
)
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QPlainTextEdit, QToolBar, QVBoxLayout, QWidget,
)

from circuitgen import load_netlist, render
from circuitgen._netlist_json import format_json
from circuitgen.symbols import BUILTIN_SYMBOLS

from .dialogs import SchematicDialog
from .editor_canvas import EditorCanvas
from .editor_model import EditorError, EditorModel
from .esp32_sim import (
    DEFAULT_ESP32_CODE, DEFAULT_PICO_CODE, CircuitBinding, MicroPythonSimulator,
)
from .iconography import set_lucide_icon
from .sim_panel import SimPanel
from .tasks import TaskRunner
from .theme import SPACE


class _JsonHighlighter(QSyntaxHighlighter):
    # Match entire quoted strings, including escaped quotes. Qt's match offsets
    # are already in the UTF-16 units used by QTextDocument.
    _token = QRegularExpression(
        r'("(?:[^"\\]|\\.)*")(?=\s*:)|("(?:[^"\\]|\\.)*")|\b(?:true|false|null)\b|-?\d[\d.eE+-]*'
    )

    def set_dark(self, dark: bool) -> None:
        colors = ("#90caff", "#a5d6ac", "#f1bd84") if dark else ("#14599e", "#1a7044", "#964a11")
        self.key, self.string, self.literal = map(QColor, colors)
        self.rehighlight()

    def highlightBlock(self, text: str) -> None:
        matches = self._token.globalMatch(text)
        while matches.hasNext():
            match = matches.next()
            color = self.key if match.captured(1) else self.string if match.captured(2) else self.literal
            self.setFormat(match.capturedStart(), match.capturedLength(), color)


class _Gutter(QWidget):
    def __init__(self, editor: JsonEditor) -> None:
        super().__init__(editor)
        self.editor = editor

    def paintEvent(self, event: QPaintEvent) -> None:
        editor = self.editor
        block = editor.firstVisibleBlock()
        top = editor.blockBoundingGeometry(block).translated(editor.contentOffset()).top()
        with QPainter(self) as painter:
            painter.setFont(editor.font())
            painter.setPen(editor.palette().placeholderText().color())
            while block.isValid() and top <= event.rect().bottom():
                rect = QRect(0, round(top), self.width() - 8, editor.fontMetrics().height())
                painter.drawText(rect, Qt.AlignmentFlag.AlignRight, str(block.blockNumber() + 1))
                top += editor.blockBoundingRect(block).height()
                block = block.next()


class JsonEditor(QPlainTextEdit):
    def __init__(self) -> None:
        super().__init__()
        self.setAccessibleName("JSON netlist")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabChangesFocus(True)
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        for family in ("JetBrains Mono", "Consolas"):
            if family in QFontDatabase.families():
                font.setFamily(family)
                break
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSizeF(10.5)
        self.setFont(font)
        self.highlighter = _JsonHighlighter(self.document())
        self.highlighter.set_dark(True)
        self.gutter = _Gutter(self)
        self.blockCountChanged.connect(self._resize_gutter)
        self.updateRequest.connect(lambda rect, dy: self.gutter.update())
        self._resize_gutter()

    def set_dark(self, dark: bool) -> None:
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Base, QColor("#0d1117" if dark else "#ffffff"))
        palette.setColor(QPalette.ColorRole.Text, QColor("#e6edf3" if dark else "#24292f"))
        self.setPalette(palette)
        self.highlighter.set_dark(dark)

    def _resize_gutter(self) -> None:
        digits = max(2, len(str(self.blockCount())))
        width = self.fontMetrics().horizontalAdvance("9") * digits + 20
        self.setViewportMargins(width, 0, 0, 0)
        self.gutter.setGeometry(0, 0, width, self.height())

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._resize_gutter()

    def source(self) -> str:
        # toPlainText() silently converts non-breaking spaces in labels to spaces.
        return self.document().toRawText().replace("\u2029", "\n")

    def replace_source(self, source: str) -> None:
        """Keep formatting a single undo step, even after a save."""
        cursor = self.textCursor()
        position = cursor.position()
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(source)
        cursor.setPosition(min(position, self.document().characterCount() - 1))
        self.setTextCursor(cursor)

    def go_to_line(self, line: int) -> None:
        self.setTextCursor(QTextCursor(self.document().findBlockByNumber(line - 1)))
        self.centerCursor()
        self.setFocus()


# Palette sections in display order. Any registered type missing here still
# appears, under Other, so the palette always covers the full registry.
PALETTE_SECTIONS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    ("Passive", (
        ("resistor", "Resistor"), ("capacitor", "Capacitor"),
        ("inductor", "Inductor"),
    )),
    ("Diodes", (("diode", "Diode"), ("led", "LED"))),
    ("Power", (
        ("battery", "Battery"), ("dc_source", "DC source"),
        ("ac_source", "AC source"), ("current_source", "Current source"),
        ("ground", "Ground"),
    )),
    ("Boards", (
        ("arduino_uno", "Arduino Uno"), ("raspberry_pi", "Raspberry Pi"),
        ("raspberry_pi_pico", "Raspberry Pi Pico"), ("esp32", "ESP32"),
    )),
    ("Switching and I/O", (
        ("switch", "Switch"), ("button", "Push button"),
        ("potentiometer", "Potentiometer"), ("lamp", "Lamp"),
        ("buzzer", "Buzzer"), ("servo", "Servo"), ("fuse", "Fuse"),
    )),
    ("Transistors", (
        ("npn", "NPN transistor"), ("pnp", "PNP transistor"),
        ("nmos", "N-channel MOSFET"), ("pmos", "P-channel MOSFET"),
    )),
    ("Integrated circuits", (
        ("opamp", "Op-amp"), ("ne555", "NE555 timer"),
    )),
)


def palette_sections() -> tuple[tuple[str, tuple[tuple[str, str], ...]], ...]:
    listed = {kind for _, items in PALETTE_SECTIONS for kind, _ in items}
    sections = [(title, tuple(item for item in items if item[0] in BUILTIN_SYMBOLS))
                for title, items in PALETTE_SECTIONS]
    sections = [(title, items) for title, items in sections if items]
    missing = tuple((kind, kind.replace("_", " ").title())
                    for kind in sorted(BUILTIN_SYMBOLS) if kind not in listed)
    if missing:
        sections.append(("Other", missing))
    return tuple(sections)


# Component types with a MicroPython simulator, mapped to board profiles.
SIMULATED_BOARDS = {"esp32": "esp32", "raspberry_pi_pico": "pico"}
_DEFAULT_CODE = {"esp32": DEFAULT_ESP32_CODE, "pico": DEFAULT_PICO_CODE}


class _PaletteList(QListWidget):
    """Component list that drags the component type as plain text."""

    def startDrag(self, supported_actions) -> None:
        item = self.currentItem()
        if item is None:
            return
        kind = item.data(Qt.ItemDataRole.UserRole)
        if not kind:
            return
        mime = QMimeData()
        mime.setText(kind)
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)


class ComponentPalette(QWidget):
    """Filterable component palette; click or drag a part onto the canvas."""

    component_chosen = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedWidth(196)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACE, SPACE, SPACE, SPACE)
        layout.setSpacing(SPACE)
        heading = QLabel("Components")
        font = heading.font()
        font.setBold(True)
        heading.setFont(font)
        layout.addWidget(heading)
        self.filter = QLineEdit()
        self.filter.setObjectName("paletteFilter")
        self.filter.setPlaceholderText("Filter")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)
        layout.addWidget(self.filter)
        self.list = _PaletteList()
        self.list.setObjectName("componentPalette")
        self.list.setAccessibleName("Component palette")
        self.list.setDragEnabled(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for title, items in palette_sections():
            header = QListWidgetItem(title.upper())
            header.setFlags(Qt.ItemFlag.NoItemFlags)
            font = header.font()
            font.setPointSizeF(max(8.0, font.pointSizeF() - 2))
            font.setBold(True)
            header.setFont(font)
            dark = self.palette().color(QPalette.ColorRole.Window).lightnessF() < 0.5
            header.setForeground(QColor("#9c9c9c" if dark else "#666666"))
            self.list.addItem(header)
            for kind, label in items:
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, kind)
                pins = ", ".join(BUILTIN_SYMBOLS[kind].pin_names)
                item.setToolTip(f"{kind}: {pins}")
                self.list.addItem(item)
        self.list.itemClicked.connect(self._clicked)
        layout.addWidget(self.list, 1)
        hint = QLabel("Click to place, or drag onto the canvas. Click two pins to wire them.")
        hint.setProperty("muted", True)
        hint.setWordWrap(True)
        layout.addWidget(hint)

    def _clicked(self, item: QListWidgetItem) -> None:
        kind = item.data(Qt.ItemDataRole.UserRole)
        if kind:
            self.component_chosen.emit(kind)

    def _apply_filter(self, text: str) -> None:
        needle = text.strip().casefold()
        header = None
        header_has_match = False
        for row in range(self.list.count()):
            item = self.list.item(row)
            kind = item.data(Qt.ItemDataRole.UserRole)
            if not kind:
                if header is not None:
                    header.setHidden(not header_has_match)
                header, header_has_match = item, False
                continue
            match = not needle or needle in item.text().casefold() \
                or needle in kind.casefold()
            item.setHidden(not match)
            header_has_match = header_has_match or match
        if header is not None:
            header.setHidden(not header_has_match)


class _ComponentDialog(QDialog):
    def __init__(self, parent, component) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Edit {component.id}")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.id_edit = QLineEdit(component.id)
        self.value_edit = QLineEdit(component.value)
        form.addRow("Reference", self.id_edit)
        form.addRow("Value", self.value_edit)
        layout.addLayout(form)
        self.error = QLabel()
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class EditorWindow(QMainWindow):
    """Standalone editor window opened from the desktop welcome screen."""

    saved = Signal(object)  # Path of the saved netlist

    def __init__(self, parent=None, *, model: EditorModel | None = None,
                 path: Path | None = None) -> None:
        super().__init__(parent)
        self.path = path
        self.resize(1180, 760)
        self.setMinimumSize(820, 540)
        self.tasks = TaskRunner(self)
        self.tasks.succeeded.connect(self._show_preview)
        self.tasks.failed.connect(self._show_status)
        self._preview_dialog: SchematicDialog | None = None
        self._panel_board: str | None = None
        self._sim_panel_dismissed = False

        self.canvas = EditorCanvas(model if model is not None else EditorModel(), self)
        self.palette = ComponentPalette(self)
        self.palette.component_chosen.connect(
            lambda kind: self.canvas.add_component_at(kind))
        central = QWidget(self)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.palette)
        layout.addWidget(self.canvas, 1)
        self.sim_panel = SimPanel(self)
        self.sim_panel.setVisible(False)
        layout.addWidget(self.sim_panel)
        self.setCentralWidget(central)
        self._code_by_board: dict[str, str] = {}
        self._code_dirty = False
        self._simulator: MicroPythonSimulator | None = None
        self._binding: CircuitBinding | None = None
        self._sim_board: str | None = None
        self._sim_timer = QTimer(self)
        self._sim_timer.setInterval(50)
        self._sim_timer.timeout.connect(self._poll_simulator)
        self.sim_panel.run_requested.connect(self.run_simulation)
        self.sim_panel.stop_requested.connect(self.stop_simulation)
        self.sim_panel.board_changed.connect(self._sim_board_selected)
        self.sim_panel.speed_changed.connect(self._sim_speed_changed)
        self.sim_panel.code_changed.connect(self._code_edited)
        self.canvas.button_state_changed.connect(self._button_state_changed)
        self.canvas.potentiometer_changed.connect(self._potentiometer_changed)

        self.erc_label = QLabel()
        self.erc_label.setTextFormat(Qt.TextFormat.PlainText)
        self.statusBar().addWidget(self.erc_label, 1)
        self.zoom_label = QLabel()
        self.statusBar().addPermanentWidget(self.zoom_label)

        self._build_actions()
        self.canvas.model_changed.connect(self._refresh_state)
        self.canvas.selection_changed.connect(self._refresh_actions)
        self.canvas.edit_component_requested.connect(self._edit_component)
        self.canvas.edit_net_requested.connect(self._edit_net)
        self.canvas.status_message.connect(self._show_status)
        self._refresh_state()

    @property
    def model(self) -> EditorModel:
        return self.canvas.model

    # -- actions ---------------------------------------------------------------

    def _action(self, text, shortcut, callback, icon=None) -> QAction:
        action = QAction(text, self)
        if icon:
            set_lucide_icon(action, icon)
        if shortcut:
            action.setShortcut(shortcut)
        action.triggered.connect(callback)
        self.addAction(action)
        return action

    def _build_actions(self) -> None:
        self.new_action = self._action("&New", QKeySequence.StandardKey.New,
                                       self.new_design)
        self.open_action = self._action("&Open...", QKeySequence.StandardKey.Open,
                                        self.open_design, "folder-open")
        self.save_action = self._action("&Save", QKeySequence.StandardKey.Save,
                                        self.save_design, "save")
        self.save_as_action = self._action("Save &As...",
                                           QKeySequence.StandardKey.SaveAs,
                                           self.save_design_as)
        self.close_action = self._action("&Close", QKeySequence.StandardKey.Close,
                                         self.close)
        self.undo_action = self._action("&Undo", QKeySequence.StandardKey.Undo,
                                        self.undo)
        self.redo_action = self._action("&Redo", QKeySequence.StandardKey.Redo,
                                        self.redo)
        self.delete_action = self._action("&Delete", QKeySequence.StandardKey.Delete,
                                          self.canvas.delete_selection, "trash-2")
        self.rotate_action = self._action("&Rotate", "R",
                                          self.canvas.rotate_selection)
        self.zoom_in_action = self._action("Zoom &In", QKeySequence.StandardKey.ZoomIn,
                                           self._zoom_in)
        self.zoom_out_action = self._action("Zoom &Out",
                                            QKeySequence.StandardKey.ZoomOut,
                                            self._zoom_out)
        self.fit_action = self._action("&Fit to Window", "Ctrl+0", self._fit)
        self.preview_action = self._action("&Preview Schematic", "Ctrl+P",
                                           self.preview, "eye")
        self.code_action = self._action("&Code Panel", "Ctrl+K",
                                        self._toggle_code_panel, "pencil")
        self.code_action.setCheckable(True)

        file_menu = self.menuBar().addMenu("&File")
        file_menu.addActions([self.new_action, self.open_action])
        file_menu.addSeparator()
        file_menu.addActions([self.save_action, self.save_as_action])
        file_menu.addSeparator()
        file_menu.addAction(self.close_action)
        edit_menu = self.menuBar().addMenu("&Edit")
        edit_menu.addActions([self.undo_action, self.redo_action])
        edit_menu.addSeparator()
        edit_menu.addActions([self.delete_action, self.rotate_action])
        view_menu = self.menuBar().addMenu("&View")
        view_menu.addActions([self.zoom_in_action, self.zoom_out_action,
                              self.fit_action])
        view_menu.addSeparator()
        view_menu.addActions([self.preview_action, self.code_action])

        toolbar = QToolBar("Editor", self)
        toolbar.setObjectName("editorToolbar")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toolbar.addActions([self.new_action, self.open_action, self.save_action])
        toolbar.addSeparator()
        toolbar.addActions([self.undo_action, self.redo_action, self.delete_action,
                            self.rotate_action])
        toolbar.addSeparator()
        toolbar.addActions([self.zoom_out_action, self.zoom_in_action,
                            self.fit_action, self.preview_action, self.code_action])
        self.addToolBar(toolbar)

    # -- state -------------------------------------------------------------------

    @Slot()
    def _refresh_state(self) -> None:
        model = self.model
        name = self.path.name if self.path else "Untitled"
        dirty = model.is_dirty or self._code_dirty
        self.setWindowTitle(f"{name}{' *' if dirty else ''} - Visual Editor")
        self._sync_sim_panel()
        self.erc_label.setText(self._erc_text())
        self.zoom_label.setText(f"{round(self.canvas.zoom * 100)}%")
        self._refresh_actions()

    @Slot()
    def _refresh_actions(self) -> None:
        self.undo_action.setEnabled(self.model.can_undo)
        self.redo_action.setEnabled(self.model.can_redo)
        has_selection = self.canvas.selected_component is not None or \
            self.canvas.selected_edge is not None
        self.delete_action.setEnabled(has_selection)
        self.rotate_action.setEnabled(self.canvas.selected_component is not None)

    def _erc_text(self) -> str:
        model = self.model
        if not model.components:
            return "Empty canvas. Place a component to begin."
        counts = (f"{len(model.components)} components, {len(model.nets)} nets. ")
        result = model.validate()
        if not result.valid or result.electrical_report is None:
            detail = result.errors[0] if result.errors else "incomplete netlist"
            return counts + f"Not yet a valid netlist: {detail}"
        report = result.electrical_report
        text = counts + (f"ERC: {len(report.errors)} errors, "
                         f"{len(report.warnings)} warnings")
        if report.issues:
            text += f". {report.issues[0].message}"
        return text

    @Slot(str)
    def _show_status(self, message: str) -> None:
        self.statusBar().showMessage(message, 6000)

    # -- editing -------------------------------------------------------------------

    @Slot()
    def undo(self) -> None:
        if self.model.undo():
            self.canvas.refresh()

    @Slot()
    def redo(self) -> None:
        if self.model.redo():
            self.canvas.refresh()

    @Slot()
    def _zoom_in(self) -> None:
        self.canvas.zoom_in()
        self._refresh_state()

    @Slot()
    def _zoom_out(self) -> None:
        self.canvas.zoom_out()
        self._refresh_state()

    @Slot()
    def _fit(self) -> None:
        self.canvas.fit()
        self._refresh_state()

    @Slot(str)
    def _edit_component(self, cid: str) -> None:
        component = self.model.get_component(cid)
        dialog = _ComponentDialog(self, component)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            new_id = dialog.id_edit.text().strip()
            new_value = dialog.value_edit.text()
            try:
                self.model.begin_transaction()
                try:
                    if new_id != cid:
                        self.model.rename_component(cid, new_id)
                    self.model.set_value(new_id, new_value)
                finally:
                    self.model.commit_transaction()
            except EditorError as exc:
                dialog.error.setText(str(exc))
                continue
            self.canvas.selected_component = new_id
            self.canvas.refresh()
            return

    @Slot(str)
    def _edit_net(self, name: str) -> None:
        new_name, accepted = QInputDialog.getText(
            self, "Rename net", "Net name", text=name)
        if not accepted or new_name.strip() == name:
            return
        try:
            self.model.rename_net(name, new_name.strip())
        except EditorError as exc:
            self._show_status(str(exc))
            return
        self.canvas.refresh()

    # -- files -------------------------------------------------------------------

    def _confirm_discard(self) -> bool:
        if not self.model.is_dirty and not self._code_dirty:
            return True
        answer = QMessageBox.question(
            self, "Unsaved changes",
            "Save the current design before continuing?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Save:
            return self.save_design()
        return answer == QMessageBox.StandardButton.Discard

    @Slot()
    def new_design(self) -> None:
        if not self._confirm_discard():
            return
        self.stop_simulation()
        self.path = None
        self._code_by_board = {}
        self._code_dirty = False
        self.canvas.set_model(EditorModel())
        self.canvas.fit()
        self._refresh_state()

    @Slot()
    def open_design(self) -> None:
        if not self._confirm_discard():
            return
        directory = str(self.path.parent) if self.path else ""
        filename, _ = QFileDialog.getOpenFileName(
            self, "Open netlist", directory, "JSON files (*.json)")
        if filename:
            self.open_path(Path(filename))

    def open_path(self, path: Path) -> bool:
        try:
            model = EditorModel.from_netlist(load_netlist(path))
        except (EditorError, OSError, ValueError) as exc:
            QMessageBox.warning(self, "Could not open netlist", str(exc))
            return False
        self.stop_simulation()
        self.path = path
        self._code_by_board = {}
        self._code_dirty = False
        self.canvas.set_model(model)
        self._load_sidecar_code()
        self.canvas.fit()
        self._refresh_state()
        return True

    @Slot()
    def save_design(self) -> bool:
        if self.path is None:
            return self.save_design_as()
        return self._write(self.path)

    @Slot()
    def save_design_as(self) -> bool:
        directory = str(self.path) if self.path else "circuit.json"
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save netlist", directory, "JSON files (*.json)")
        if not filename:
            return False
        path = Path(filename)
        if not path.suffix:
            path = path.with_suffix(".json")
        return self._write(path)

    def _write(self, path: Path) -> bool:
        if not self.model.components or not self.model.nets:
            QMessageBox.warning(
                self, "Nothing to save",
                "Place at least one component and connect at least one net "
                "before saving. A saved netlist must contain both.")
            return False
        try:
            path.write_text(format_json(self.model.to_netlist()), encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "Could not save netlist", str(exc))
            return False
        self.path = path
        self.model.mark_saved()
        self._save_sidecar_code(path)
        self._code_dirty = False
        self._refresh_state()
        self._show_status(f"Saved {path.name}")
        self.saved.emit(path)
        return True


    # -- MicroPython simulation ------------------------------------------------

    def _boards(self) -> list:
        return [c for c in self.model.components if c.type in SIMULATED_BOARDS]

    def _sync_sim_panel(self) -> None:
        boards = self._boards()
        current = self.sim_panel.current_board()
        if current not in {c.id for c in boards}:
            current = boards[0].id if boards else None
        self.sim_panel.set_boards(
            [(c.id, f"{c.id} ({c.value or c.type})") for c in boards], current)
        if boards and not self.sim_panel.isVisible() and not self._sim_panel_dismissed:
            self.sim_panel.setVisible(True)
            self.code_action.setChecked(True)
        if current is not None and self._panel_board != current:
            self._panel_board = current
            self._show_board_code(current)

    def _show_board_code(self, cid: str) -> None:
        component = self.model.get_component(cid)
        code = self._code_by_board.get(
            cid, _DEFAULT_CODE[SIMULATED_BOARDS[component.type]])
        self.sim_panel.code.blockSignals(True)
        self.sim_panel.code.setPlainText(code)
        self.sim_panel.code.blockSignals(False)

    def _stash_panel_code(self) -> None:
        if self._panel_board is not None:
            self._code_by_board[self._panel_board] = \
                self.sim_panel.code.toPlainText()

    @Slot()
    def _toggle_code_panel(self) -> None:
        visible = self.code_action.isChecked()
        self.sim_panel.setVisible(visible)
        self._sim_panel_dismissed = not visible

    @Slot(str)
    def _sim_board_selected(self, cid: str) -> None:
        self._stash_panel_code()
        self._panel_board = cid
        self._show_board_code(cid)

    @Slot()
    def _code_edited(self) -> None:
        self._code_dirty = True
        self._stash_panel_code()
        self._refresh_state()

    @Slot(float)
    def _sim_speed_changed(self, speed: float) -> None:
        if self._simulator is not None:
            self._simulator.set_speed(speed)

    @Slot()
    def run_simulation(self) -> None:
        cid = self.sim_panel.current_board()
        if cid is None or cid not in self.model:
            self._show_status("Place an ESP32 or Raspberry Pi Pico to run code.")
            return
        self.stop_simulation()
        self._stash_panel_code()
        component = self.model.get_component(cid)
        profile = SIMULATED_BOARDS[component.type]
        self._simulator = MicroPythonSimulator(
            board=profile, speed=self.sim_panel.speed())
        self._binding = CircuitBinding(self.model, self._simulator, cid)
        self._binding.refresh()
        self._sim_board = cid
        self.sim_panel.clear_console()
        code = self._code_by_board.get(cid, _DEFAULT_CODE[profile])
        if self._simulator.start(code):
            self.canvas.simulation_running = True
            self.sim_panel.set_running(True)
            self._sim_timer.start()
            self._show_status(f"Running MicroPython on {cid}. "
                              "Click wired buttons and drag potentiometers.")
        else:
            self._show_status("The simulator is already running.")

    @Slot()
    def stop_simulation(self) -> None:
        if self._simulator is not None:
            self._simulator.stop()
            self._simulator.join(2.0)
            for line in self._simulator.drain_output():
                self.sim_panel.append_console([line])
        self._simulator = None
        self._binding = None
        self._sim_board = None
        self._sim_timer.stop()
        self.canvas.simulation_running = False
        self.canvas.set_device_states({})
        self.sim_panel.set_running(False)

    @Slot()
    def _poll_simulator(self) -> None:
        if self._simulator is None:
            return
        lines = self._simulator.drain_output()
        if lines:
            self.sim_panel.append_console(lines)
        if self._sim_board is not None and self._sim_board not in self.model:
            self.stop_simulation()
            return
        if self._binding is not None:
            self._binding.refresh()
            self.canvas.set_device_states(self._binding.device_states())
        if not self._simulator.running:
            self._sim_timer.stop()
            self.canvas.simulation_running = False
            self.sim_panel.set_running(False)
            lines = self._simulator.drain_output()
            if lines:
                self.sim_panel.append_console(lines)

    @Slot(str, bool)
    def _button_state_changed(self, cid: str, pressed: bool) -> None:
        if self._binding is not None:
            self._binding.set_button(cid, pressed)
            self._binding.refresh()
            self.canvas.set_device_states(self._binding.device_states())

    @Slot(str, float)
    def _potentiometer_changed(self, cid: str, position: float) -> None:
        if self._binding is not None:
            self._binding.set_potentiometer(cid, position)
            self._binding.refresh()
            self.canvas.set_device_states(self._binding.device_states())

    def _sidecar_path(self, netlist_path: Path, cid: str, board_count: int) -> Path:
        if board_count == 1:
            return netlist_path.with_suffix(".py")
        return netlist_path.with_name(f"{netlist_path.stem}.{cid}.py")

    def _save_sidecar_code(self, netlist_path: Path) -> None:
        """Write MicroPython code beside the netlist, one file per board.

        A single board uses <stem>.py; several boards use <stem>.<id>.py.
        Code still equal to the starter demo is not written.
        """
        self._stash_panel_code()
        boards = self._boards()
        for component in boards:
            code = self._code_by_board.get(component.id)
            if not code or not code.strip():
                continue
            if code == _DEFAULT_CODE[SIMULATED_BOARDS[component.type]]:
                continue
            sidecar = self._sidecar_path(netlist_path, component.id, len(boards))
            try:
                sidecar.write_text(code, encoding="utf-8")
            except OSError as exc:
                self._show_status(f"Could not save code file: {exc}")

    def _load_sidecar_code(self) -> None:
        if self.path is None:
            return
        boards = self._boards()
        for component in boards:
            sidecar = self._sidecar_path(self.path, component.id, len(boards))
            try:
                if sidecar.is_file():
                    self._code_by_board[component.id] = sidecar.read_text(
                        encoding="utf-8")
            except OSError:
                continue
        self._panel_board = None

    # -- preview -------------------------------------------------------------------

    @Slot()
    def preview(self) -> None:
        result = self.model.validate()
        if not result.valid:
            detail = result.errors[0] if result.errors else "incomplete netlist"
            self._show_status(f"Cannot preview yet: {detail}")
            return
        if not self.tasks.start(partial(render, self.model.to_netlist())):
            self._show_status("A preview is already being rendered.")

    @Slot(object)
    def _show_preview(self, svg) -> None:
        if not isinstance(svg, str):
            return
        if self._preview_dialog is None:
            self._preview_dialog = SchematicDialog(self, svg)
        else:
            self._preview_dialog.set_svg(svg)
        self._preview_dialog.show()
        self._preview_dialog.raise_()

    def closeEvent(self, event) -> None:
        if self.tasks.busy:
            self._show_status("Wait for the preview to finish before closing.")
            event.ignore()
            return
        if not self._confirm_discard():
            event.ignore()
            return
        self.stop_simulation()
        self.tasks.shutdown()
        super().closeEvent(event)
