"""MicroPython code panel for ESP32 and Raspberry Pi Pico boards.

Plain monospace editor with a line-number gutter, run and stop controls,
and a serial console. The panel is a view only; EditorWindow owns the
simulators and the circuit binding.
"""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontDatabase, QPainter, QPalette, QTextCursor
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QSplitter,
    QVBoxLayout, QWidget,
)

from .theme import SPACE


class _LineNumberArea(QWidget):
    def __init__(self, editor: "CodeEditor") -> None:
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self.editor.line_number_width(), 0)

    def paintEvent(self, event) -> None:
        self.editor.paint_line_numbers(event)


class CodeEditor(QPlainTextEdit):
    """Monospace code editor with a line-number gutter and 4-space tabs."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("simCode")
        self.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.setTabStopDistance(4 * self.fontMetrics().horizontalAdvance(" "))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._gutter = _LineNumberArea(self)
        self.blockCountChanged.connect(self._update_gutter_width)
        self.updateRequest.connect(self._update_gutter)
        self._update_gutter_width()

    def line_number_width(self) -> int:
        digits = max(2, len(str(self.blockCount())))
        return 12 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_gutter_width(self) -> None:
        self.setViewportMargins(self.line_number_width(), 0, 0, 0)

    def _update_gutter(self, rect: QRect, dy: int) -> None:
        if dy:
            self._gutter.scroll(0, dy)
        else:
            self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_gutter_width()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        rect = self.contentsRect()
        self._gutter.setGeometry(QRect(rect.left(), rect.top(),
                                       self.line_number_width(), rect.height()))

    def paint_line_numbers(self, event) -> None:
        painter = QPainter(self._gutter)
        try:
            dark = self.palette().color(QPalette.ColorRole.Window).lightnessF() < 0.5
            painter.fillRect(event.rect(), QColor("#191919" if dark else "#f7f7f7"))
            painter.setPen(QColor("#8a8a8a" if dark else "#767676"))
            block = self.firstVisibleBlock()
            number = block.blockNumber()
            top = round(self.blockBoundingGeometry(block)
                        .translated(self.contentOffset()).top())
            bottom = top + round(self.blockBoundingRect(block).height())
            while block.isValid() and top <= event.rect().bottom():
                if block.isVisible() and bottom >= event.rect().top():
                    painter.drawText(0, top, self._gutter.width() - 6,
                                     self.fontMetrics().height(),
                                     Qt.AlignmentFlag.AlignRight, str(number + 1))
                block = block.next()
                top = bottom
                bottom = top + round(self.blockBoundingRect(block).height())
                number += 1
        finally:
            painter.end()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Tab:
            self.insertPlainText("    ")
            return
        super().keyPressEvent(event)


class SimPanel(QWidget):
    """Board selector, code editor, run controls, and serial console."""

    run_requested = Signal()
    stop_requested = Signal()
    board_changed = Signal(str)
    speed_changed = Signal(float)
    code_changed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(340)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACE, SPACE, SPACE, SPACE)
        layout.setSpacing(SPACE)
        heading = QLabel("MicroPython")
        font = heading.font()
        font.setBold(True)
        heading.setFont(font)
        layout.addWidget(heading)

        controls = QHBoxLayout()
        controls.setSpacing(SPACE)
        self.board_combo = QComboBox()
        self.board_combo.setAccessibleName("Board")
        self.board_combo.currentIndexChanged.connect(self._board_selected)
        controls.addWidget(self.board_combo, 1)
        self.speed_combo = QComboBox()
        self.speed_combo.setAccessibleName("Simulation speed")
        for label, speed in (("0.25x", 0.25), ("0.5x", 0.5), ("1x", 1.0),
                             ("2x", 2.0), ("4x", 4.0)):
            self.speed_combo.addItem(label, speed)
        self.speed_combo.setCurrentIndex(2)
        self.speed_combo.currentIndexChanged.connect(
            lambda: self.speed_changed.emit(self.speed()))
        controls.addWidget(self.speed_combo)
        layout.addLayout(controls)

        buttons = QHBoxLayout()
        buttons.setSpacing(SPACE)
        self.run_button = QPushButton("Upload and run")
        self.run_button.setProperty("variant", "primary")
        self.run_button.clicked.connect(self.run_requested)
        self.stop_button = QPushButton("Stop")
        self.stop_button.setProperty("variant", "secondary")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_requested)
        buttons.addWidget(self.run_button)
        buttons.addWidget(self.stop_button)
        buttons.addStretch()
        layout.addLayout(buttons)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self.code = CodeEditor()
        self.code.setAccessibleName("MicroPython code")
        self.code.textChanged.connect(self.code_changed)
        splitter.addWidget(self.code)
        console_box = QWidget()
        console_layout = QVBoxLayout(console_box)
        console_layout.setContentsMargins(0, 0, 0, 0)
        console_layout.setSpacing(4)
        console_label = QLabel("Serial console")
        console_label.setProperty("muted", True)
        console_layout.addWidget(console_label)
        self.console = QPlainTextEdit()
        self.console.setObjectName("simConsole")
        self.console.setReadOnly(True)
        self.console.setFont(
            QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.console.setAccessibleName("Serial console")
        console_layout.addWidget(self.console)
        splitter.addWidget(console_box)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)

    def speed(self) -> float:
        return float(self.speed_combo.currentData())

    def set_boards(self, boards: list[tuple[str, str]], current: str | None) -> None:
        """boards is a list of (component id, display label)."""
        self.board_combo.blockSignals(True)
        self.board_combo.clear()
        for cid, label in boards:
            self.board_combo.addItem(label, cid)
        if current is not None:
            index = self.board_combo.findData(current)
            if index >= 0:
                self.board_combo.setCurrentIndex(index)
        self.board_combo.blockSignals(False)
        self.run_button.setEnabled(bool(boards))

    def current_board(self) -> str | None:
        return self.board_combo.currentData()

    def _board_selected(self) -> None:
        board = self.current_board()
        if board:
            self.board_changed.emit(board)

    def set_running(self, running: bool) -> None:
        self.run_button.setEnabled(not running and self.current_board() is not None)
        self.stop_button.setEnabled(running)

    def append_console(self, lines: list[str]) -> None:
        for line in lines:
            self.console.appendPlainText(line)
        cursor = self.console.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.console.setTextCursor(cursor)

    def clear_console(self) -> None:
        self.console.clear()
