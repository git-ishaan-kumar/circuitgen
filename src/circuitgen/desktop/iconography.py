"""Locally bundled Lucide icons painted at the target device scale."""
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QIconEngine, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget

_ICON_DIR = Path(__file__).with_name("icons")


@lru_cache(maxsize=32)
def _renderer(name: str, color: str) -> QSvgRenderer:
    svg = (_ICON_DIR / f"{name}.svg").read_bytes()
    return QSvgRenderer(QByteArray(svg.replace(b"currentColor", color.encode("ascii"))))


def _paint(painter: QPainter, rect: QRectF, name: str, color: str) -> None:
    painter.save()
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        _renderer(name, color).render(painter, rect)
    finally:
        painter.restore()


class IconMark(QWidget):
    def __init__(self, name: str, size: int, box_size: int) -> None:
        super().__init__()
        self.name = name
        self.size = size
        self.setFixedSize(box_size, box_size)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

    def paintEvent(self, event) -> None:
        edge = (self.width() - self.size) / 2
        painter = QPainter(self)
        try:
            color = self.palette().color(QPalette.ColorRole.ButtonText).name()
            _paint(painter, QRectF(edge, edge, self.size, self.size), self.name, color)
        finally:
            painter.end()


class _LucideEngine(QIconEngine):
    def __init__(self, name: str, primary: bool) -> None:
        super().__init__()
        self.name = name
        self.primary = primary

    def clone(self) -> QIconEngine:
        return _LucideEngine(self.name, self.primary)

    def paint(self, painter, rect, mode, state) -> None:
        palette = QApplication.palette()
        if mode == QIcon.Mode.Disabled:
            color = palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText)
        else:
            role = QPalette.ColorRole.HighlightedText if self.primary or mode == QIcon.Mode.Selected else QPalette.ColorRole.ButtonText
            color = palette.color(role)
        _paint(painter, QRectF(rect), self.name, color.name())

    def pixmap(self, size, mode, state) -> QPixmap:
        return self.scaledPixmap(size, mode, state, 1.0)

    def scaledPixmap(self, size, mode, state, scale) -> QPixmap:
        pixmap = QPixmap(size * scale)
        pixmap.setDevicePixelRatio(scale)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        try:
            self.paint(painter, QRect(0, 0, size.width(), size.height()), mode, state)
        finally:
            painter.end()
        return pixmap


def lucide_icon(name: str, *, primary: bool = False) -> QIcon:
    return QIcon(_LucideEngine(name, primary))
