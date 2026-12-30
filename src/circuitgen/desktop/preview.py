"""Zoomable vector preview of a schematic produced by CircuitGen."""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QResizeEvent, QWheelEvent
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFrame, QGraphicsScene, QGraphicsView

from circuitgen.colors import apply_ink_color


class SchematicView(QGraphicsView):
    zoom_changed = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.setAccessibleName("Schematic preview")
        self.setScene(QGraphicsScene(self))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        # Keep the viewport size stable while fitting in resizeEvent.
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._renderer = QSvgRenderer(self)
        self._svg = ""
        self._dark = True
        self._fit = True
        self.source: str | None = None

    def set_dark(self, dark: bool) -> None:
        self._dark = dark
        if self._svg:
            self._load_svg()

    def _load_svg(self) -> bool:
        svg = apply_ink_color(self._svg, "#eeeeee") if self._dark else self._svg
        loaded = self._renderer.load(QByteArray(svg.encode("utf-8")))
        self.viewport().update()
        return loaded

    def show_schematic(self, source: str, svg: str) -> bool:
        self._svg = svg
        if not self._load_svg():
            self.clear()
            return False
        self.source = source
        self.setSceneRect(self._renderer.viewBoxF())
        self.fit()
        return True

    def clear(self) -> None:
        self.source = None
        self._svg = ""
        self.viewport().update()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        super().drawBackground(painter, rect)
        if self._svg:
            self._renderer.render(painter, self.sceneRect())

    def fit(self) -> None:
        if self.source is not None:
            self._fit = True
            self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
            self.zoom_changed.emit(round(self.transform().m11() * 100))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self._fit:
            self.fit()

    def zoom(self, factor: float) -> None:
        if self.source is None or factor == 1.0:
            # A zero wheel delta must not cancel fit-to-window or emit a zoom.
            return
        current = self.transform().m11()
        # Fit can legitimately land outside the manual range. Clamp in the
        # direction of travel so zooming in never shrinks (or vice versa).
        if factor > 1.0:
            target = max(current, min(16.0, current * factor))
        else:
            target = min(current, max(0.05, current * factor))
        self._fit = False
        self.scale(target / current, target / current)
        self.zoom_changed.emit(round(target * 100))

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.angleDelta().y() == 0:
            event.ignore()
            return
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.zoom(1.2 ** (event.angleDelta().y() / 120))
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        event.accept()
