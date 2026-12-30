"""Plain-text JSON editor with an aligned, scrollable line number gutter."""
from __future__ import annotations

from PySide6.QtCore import QRect, QRegularExpression, Qt
from PySide6.QtGui import (
    QColor, QFont, QFontDatabase, QPainter, QPaintEvent, QPalette, QResizeEvent, QSyntaxHighlighter, QTextCursor,
)
from PySide6.QtWidgets import QFrame, QPlainTextEdit, QWidget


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
