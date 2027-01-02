"""Locally bundled Lucide icons painted at the target device scale."""
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QLabel, QWidget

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


class IconMark(QLabel):
    def __init__(self, name: str, size: int, box_size: int, *, primary: bool = False) -> None:
        super().__init__()
        self.name = name
        self.primary = primary
        self.size = size
        self.setFixedSize(box_size, box_size)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setProperty("circuitgenLucideMark", True)
        self._update_mark()

    def _update_mark(self) -> None:
        role = QPalette.ColorRole.HighlightedText if self.primary else QPalette.ColorRole.ButtonText
        color = self.palette().color(role).name()
        pixmap = _icon_pixmap(self.name, color, self.size, self.devicePixelRatioF())
        self.setPixmap(pixmap)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)


@lru_cache(maxsize=384)
def _icon_pixmap(name: str, color: str, logical_size: int, ratio: float) -> QPixmap:
    physical = round(logical_size * ratio)
    pixmap = QPixmap(physical, physical)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    try:
        _paint(painter, QRectF(0, 0, logical_size, logical_size), name, color)
    finally:
        painter.end()
    return pixmap


def lucide_icon(name: str, *, primary: bool = False) -> QIcon:
    """Build a palette-colored icon from bundled SVG at high-DPI resolutions.

    Keeping the SVG rasterization on the Qt side avoids Python QIconEngine
    virtual callbacks, which are fragile across supported PySide6/Python builds.
    """
    palette = QApplication.palette()
    normal_role = QPalette.ColorRole.HighlightedText if primary else QPalette.ColorRole.ButtonText
    normal = palette.color(normal_role).name()
    disabled = palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText).name()
    icon = QIcon()
    for logical_size in (16, 18, 20, 24, 32, 48):
        for ratio in (1.0, 1.5, 2.0, 3.0):
            icon.addPixmap(_icon_pixmap(name, normal, logical_size, ratio), QIcon.Mode.Normal)
            icon.addPixmap(_icon_pixmap(name, disabled, logical_size, ratio), QIcon.Mode.Disabled)
    return icon


def set_lucide_icon(control, name: str, *, primary: bool = False) -> None:
    control.setProperty("circuitgenLucideName", name)
    control.setProperty("circuitgenLucidePrimary", primary)
    control.setIcon(lucide_icon(name, primary=primary))


def refresh_lucide_icons(root: QWidget) -> None:
    for control in root.findChildren(QObject):
        if control.property("circuitgenLucideMark"):
            control._update_mark()
            continue
        name = control.property("circuitgenLucideName")
        if name:
            set_lucide_icon(
                control, name, primary=bool(control.property("circuitgenLucidePrimary"))
            )
