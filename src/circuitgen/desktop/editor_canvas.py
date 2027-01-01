"""Schematic canvas for the visual editor.

The drawing follows conventional schematic-editor practice (KiCad in
particular): a dotted grid, crisp vector symbols taken from the registered
symbol geometry, orthogonal wires in a single accent colour, small upright
labels, and no decoration. Colours are derived from the application palette
so the canvas follows the desktop light and dark themes.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPalette, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from circuitgen.symbols import BUILTIN_SYMBOLS, pin_positions, symbol_body_svg

from .editor_model import EditorError, EditorModel

GRID = 20.0  # screen pixels per symbol grid unit at 100% zoom
_SNAP = 0.5  # component origins snap to half a grid unit


def _route(a: QPointF, b: QPointF) -> list[QPointF]:
    """Orthogonal wire path between two world points (midpoint elbow)."""
    if abs(a.x() - b.x()) < 1e-9 or abs(a.y() - b.y()) < 1e-9:
        return [a, b]
    mid = (a.x() + b.x()) / 2.0
    return [a, QPointF(mid, a.y()), QPointF(mid, b.y()), b]


def _distance_to_segment(point: QPointF, a: QPointF, b: QPointF) -> float:
    dx, dy = b.x() - a.x(), b.y() - a.y()
    length_sq = dx * dx + dy * dy
    if length_sq == 0:
        return math.hypot(point.x() - a.x(), point.y() - a.y())
    t = max(0.0, min(1.0, ((point.x() - a.x()) * dx + (point.y() - a.y()) * dy) / length_sq))
    return math.hypot(point.x() - (a.x() + t * dx), point.y() - (a.y() + t * dy))


def _segment_hits_rect(a: QPointF, b: QPointF, rect: QRectF) -> bool:
    """True when an orthogonal segment passes through a rectangle interior."""
    if abs(a.y() - b.y()) < 1e-9:  # horizontal
        if not rect.top() < a.y() < rect.bottom():
            return False
        lo, hi = sorted((a.x(), b.x()))
        return hi > rect.left() and lo < rect.right()
    if abs(a.x() - b.x()) < 1e-9:  # vertical
        if not rect.left() < a.x() < rect.right():
            return False
        lo, hi = sorted((a.y(), b.y()))
        return hi > rect.top() and lo < rect.bottom()
    return rect.contains(a) or rect.contains(b)


def _clean_path(points: list[QPointF]) -> list[QPointF]:
    cleaned: list[QPointF] = []
    for point in points:
        if cleaned and abs(cleaned[-1].x() - point.x()) < 1e-9 \
                and abs(cleaned[-1].y() - point.y()) < 1e-9:
            continue
        cleaned.append(point)
    # Drop collinear middle points.
    result: list[QPointF] = []
    for point in cleaned:
        if len(result) >= 2:
            a, b = result[-2], result[-1]
            if (abs(a.x() - b.x()) < 1e-9 and abs(b.x() - point.x()) < 1e-9) or \
                    (abs(a.y() - b.y()) < 1e-9 and abs(b.y() - point.y()) < 1e-9):
                result[-1] = point
                continue
        result.append(point)
    return result


class EditorCanvas(QWidget):
    """Interactive schematic surface bound to an EditorModel."""

    model_changed = Signal()
    selection_changed = Signal()
    edit_component_requested = Signal(str)
    edit_net_requested = Signal(str)
    status_message = Signal(str)
    button_state_changed = Signal(str, bool)
    potentiometer_changed = Signal(str, float)

    def __init__(self, model: EditorModel | None = None, parent=None) -> None:
        super().__init__(parent)
        self.model = model if model is not None else EditorModel()
        self.zoom = 1.0
        self.offset = QPointF(60.0, 60.0)
        self.selected_component: str | None = None
        self.selected_edge: tuple[str, str] | None = None
        self.pending_pin: str | None = None
        self._hover_pin: str | None = None
        self._cursor_world = QPointF()
        self._drag_component: str | None = None
        self._drag_grab = QPointF()
        self._drag_moved = False
        self._pan_start: QPointF | None = None
        self._pan_offset = QPointF()
        self._renderers: dict[tuple, QSvgRenderer] = {}
        self.device_states: dict[str, dict] = {}
        self.simulation_running = False
        self._active_button: str | None = None
        self._active_potentiometer: str | None = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setMinimumSize(420, 320)
        self.setAccessibleName("Schematic canvas")

    # -- model binding -----------------------------------------------------

    def set_model(self, model: EditorModel) -> None:
        self.model = model
        self.selected_component = None
        self.selected_edge = None
        self.pending_pin = None
        self.update()
        self.selection_changed.emit()

    def refresh(self) -> None:
        """Repaint and notify listeners after an external model change."""
        if self.selected_component is not None and \
                self.selected_component not in self.model:
            self.selected_component = None
        if self.selected_edge is not None and \
                self.selected_edge not in self.model.edges:
            self.selected_edge = None
        self.update()
        self.model_changed.emit()
        self.selection_changed.emit()

    def set_device_states(self, states: dict[str, dict]) -> None:
        if states != self.device_states:
            self.device_states = states
            self.update()

    # -- coordinates ---------------------------------------------------------

    def to_screen(self, x: float, y: float) -> QPointF:
        return QPointF(self.offset.x() + x * GRID * self.zoom,
                       self.offset.y() + y * GRID * self.zoom)

    def to_world(self, point: QPointF) -> QPointF:
        scale = GRID * self.zoom
        return QPointF((point.x() - self.offset.x()) / scale,
                       (point.y() - self.offset.y()) / scale)

    def pin_world_position(self, pin_ref: str) -> QPointF:
        cid, pin = pin_ref.split(".", 1)
        component = self.model.get_component(cid)
        positions = pin_positions(component.symbol(), component.x, component.y,
                                  component.rotation)
        x, y = positions[pin]
        return QPointF(x, y)

    def pin_screen_position(self, pin_ref: str) -> QPointF:
        world = self.pin_world_position(pin_ref)
        return self.to_screen(world.x(), world.y())

    def _pin_direction(self, pin_ref: str) -> QPointF:
        cid, _ = pin_ref.split(".", 1)
        component = self.model.get_component(cid)
        pin = self.pin_world_position(pin_ref)
        dx, dy = pin.x() - component.x, pin.y() - component.y
        if abs(dx) >= abs(dy):
            return QPointF(1.0 if dx >= 0 else -1.0, 0.0)
        return QPointF(0.0, 1.0 if dy >= 0 else -1.0)

    def _route_edge(self, edge: tuple[str, str]) -> list[QPointF]:
        """Orthogonal route that avoids crossing component bodies.

        Several candidate polylines (direct elbows, pin stubs, and channels
        around the placed components) are scored by body crossings first,
        then length, so wires leave pins outward and go around boards
        instead of through them.
        """
        a = self.pin_world_position(edge[0])
        b = self.pin_world_position(edge[1])
        dir_a, dir_b = self._pin_direction(edge[0]), self._pin_direction(edge[1])
        stub_a = a + dir_a * 1.2
        stub_b = b + dir_b * 1.2
        bodies = [self._component_bounds(c) for c in self.model.components]
        if bodies:
            left = min(r.left() for r in bodies) - 1.2
            right = max(r.right() for r in bodies) + 1.2
            top = min(r.top() for r in bodies) - 1.2
            bottom = max(r.bottom() for r in bodies) + 1.2
        else:
            left = right = top = bottom = 0.0
        candidates = [
            _route(a, b),
            [a, stub_a, *_route(stub_a, stub_b)[1:-1], stub_b, b],
            [a, stub_a, QPointF(stub_a.x(), stub_b.y()), stub_b, b],
            [a, stub_a, QPointF(stub_b.x(), stub_a.y()), stub_b, b],
            [a, stub_a, QPointF(stub_a.x(), top), QPointF(stub_b.x(), top),
             stub_b, b],
            [a, stub_a, QPointF(stub_a.x(), bottom), QPointF(stub_b.x(), bottom),
             stub_b, b],
            [a, stub_a, QPointF(left, stub_a.y()), QPointF(left, stub_b.y()),
             stub_b, b],
            [a, stub_a, QPointF(right, stub_a.y()), QPointF(right, stub_b.y()),
             stub_b, b],
        ]
        best, best_score = None, None
        for candidate in candidates:
            points = _clean_path(candidate)
            crossings = sum(
                1 for p, q in zip(points, points[1:])
                for rect in bodies if _segment_hits_rect(p, q, rect))
            length = sum(abs(p.x() - q.x()) + abs(p.y() - q.y())
                         for p, q in zip(points, points[1:]))
            score = (crossings, length, len(points))
            if best_score is None or score < best_score:
                best, best_score = points, score
        return best

    def component_screen_position(self, cid: str) -> QPointF:
        component = self.model.get_component(cid)
        return self.to_screen(component.x, component.y)

    def _component_bounds(self, component) -> QRectF:
        """World-space bounds covering the body and its pins."""
        spec = component.symbol()
        points = list(pin_positions(spec, component.x, component.y,
                                    component.rotation).values())
        xs = [p[0] for p in points] + [component.x - spec.half_width,
                                       component.x + spec.half_width]
        ys = [p[1] for p in points] + [component.y - spec.half_height,
                                       component.y + spec.half_height]
        if component.rotation in (90, 270):
            xs = [p[0] for p in points] + [component.x - spec.half_height,
                                           component.x + spec.half_height]
            ys = [p[1] for p in points] + [component.y - spec.half_width,
                                           component.y + spec.half_width]
        return QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))

    # -- editing operations --------------------------------------------------

    def add_component_at(self, kind: str, world: QPointF | None = None) -> str:
        if world is None:
            world = self.to_world(QPointF(self.width() / 2, self.height() / 2))
        x = round(world.x() / _SNAP) * _SNAP
        y = round(world.y() / _SNAP) * _SNAP
        occupied = {(c.x, c.y) for c in self.model.components}
        while (x, y) in occupied:
            x += 2.0
            y += 2.0
        cid = self.model.add_component(kind, x, y)
        self.selected_component = cid
        self.selected_edge = None
        self.refresh()
        return cid

    def select_component(self, cid: str | None) -> None:
        self.selected_component = cid
        self.selected_edge = None
        self.update()
        self.selection_changed.emit()

    def delete_selection(self) -> bool:
        try:
            if self.selected_component is not None:
                self.model.remove_component(self.selected_component)
                self.selected_component = None
            elif self.selected_edge is not None:
                self.model.disconnect(*self.selected_edge)
                self.selected_edge = None
            else:
                return False
        except EditorError as exc:
            self.status_message.emit(str(exc))
            return False
        self.refresh()
        return True

    def rotate_selection(self) -> bool:
        if self.selected_component is None:
            return False
        self.model.rotate_component(self.selected_component)
        self.refresh()
        return True

    def cancel_pending(self) -> None:
        self.pending_pin = None
        self.update()

    # -- view ----------------------------------------------------------------

    def set_zoom(self, zoom: float, anchor: QPointF | None = None) -> None:
        zoom = max(0.2, min(4.0, zoom))
        if anchor is None:
            anchor = QPointF(self.width() / 2, self.height() / 2)
        world = self.to_world(anchor)
        self.zoom = zoom
        scale = GRID * zoom
        self.offset = QPointF(anchor.x() - world.x() * scale,
                              anchor.y() - world.y() * scale)
        self.update()

    def zoom_in(self) -> None:
        self.set_zoom(self.zoom * 1.25)

    def zoom_out(self) -> None:
        self.set_zoom(self.zoom / 1.25)

    def zoom_reset(self) -> None:
        self.set_zoom(1.0)

    def fit(self) -> None:
        if not self.model.components:
            self.zoom = 1.0
            self.offset = QPointF(60.0, 60.0)
            self.update()
            return
        bounds = None
        for component in self.model.components:
            rect = self._component_bounds(component).adjusted(-1.5, -1.5, 1.5, 1.5)
            bounds = rect if bounds is None else bounds.united(rect)
        for edge in self.model.edges:
            for point in self._route_edge(edge):
                rect = QRectF(point.x() - 0.8, point.y() - 0.8, 1.6, 1.6)
                bounds = rect if bounds is None else bounds.united(rect)
        scale = min(self.width() / (bounds.width() * GRID),
                    self.height() / (bounds.height() * GRID))
        self.zoom = max(0.2, min(2.0, scale))
        centre = bounds.center()
        self.offset = QPointF(self.width() / 2 - centre.x() * GRID * self.zoom,
                              self.height() / 2 - centre.y() * GRID * self.zoom)
        self.update()

    # -- colours ---------------------------------------------------------------

    def _colours(self) -> dict[str, QColor]:
        palette = self.palette()
        dark = palette.color(QPalette.ColorRole.Window).lightnessF() < 0.5
        if dark:
            return {
                "background": QColor("#161616"), "grid": QColor("#2c2c2c"),
                "symbol": QColor("#d9d9d9"), "body": QColor("#1e1e1e"),
                "muted": QColor("#9c9c9c"), "wire": QColor("#45b96f"),
                "accent": QColor("#5fd08a"), "open_pin": QColor("#c9a227"),
            }
        return {
            "background": QColor("#fcfcfc"), "grid": QColor("#e3e3e3"),
            "symbol": QColor("#262626"), "body": QColor("#ffffff"),
            "muted": QColor("#666666"), "wire": QColor("#1a7f37"),
            "accent": QColor("#146c2e"), "open_pin": QColor("#9a7b00"),
        }

    # -- painting --------------------------------------------------------------

    def paintEvent(self, event) -> None:
        colours = self._colours()
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillRect(self.rect(), colours["background"])
            self._paint_grid(painter, colours)
            self._paint_wires(painter, colours)
            for component in self.model.components:
                self._paint_component(painter, colours, component)
            self._paint_device_states(painter, colours)
            self._paint_pins(painter, colours)
            self._paint_net_labels(painter, colours)
            if self.pending_pin is not None:
                start = self.pin_world_position(self.pending_pin)
                points = [self.to_screen(p.x(), p.y())
                          for p in _route(start, self._cursor_world)]
                pen = QPen(colours["accent"], 1.6, Qt.PenStyle.DashLine)
                painter.setPen(pen)
                for a, b in zip(points, points[1:]):
                    painter.drawLine(a, b)
            if not self.model.components:
                painter.setPen(colours["muted"])
                painter.setFont(QFont(self.font().family(), 11))
                painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                                 "Select a component from the palette to place it.")
        finally:
            painter.end()

    def _paint_grid(self, painter: QPainter, colours) -> None:
        step = GRID * self.zoom
        if step < 6:
            return
        painter.setPen(QPen(colours["grid"], 1))
        start_x = self.offset.x() % step
        start_y = self.offset.y() % step
        x = start_x
        while x < self.width():
            y = start_y
            while y < self.height():
                painter.drawPoint(QPointF(x, y))
                y += step
            x += step

    def _paint_wires(self, painter: QPainter, colours) -> None:
        for edge in self.model.edges:
            selected = edge == self.selected_edge
            pen = QPen(colours["accent"] if selected else colours["wire"],
                       2.6 if selected else 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            points = [self.to_screen(p.x(), p.y()) for p in self._route_edge(edge)]
            for a, b in zip(points, points[1:]):
                painter.drawLine(a, b)

    def _symbol_renderer(self, component, colour: QColor) -> QSvgRenderer:
        spec = component.symbol()
        key = (spec.kind, spec.pin_names, component.rotation, colour.name())
        renderer = self._renderers.get(key)
        if renderer is None:
            body = symbol_body_svg(spec, 0, 0, component.rotation)
            extent = max(spec.half_width, spec.half_height,
                         max((abs(p.x) for p in spec.pins), default=0),
                         max((abs(p.y) for p in spec.pins), default=0)) + 0.6
            size = extent * 2 * 24
            svg = (
                f'<svg xmlns="http://www.w3.org/2000/svg" '
                f'viewBox="{-extent * 24} {-extent * 24} {size} {size}">'
                f'<style>.symbol{{fill:none;stroke:{colour.name()};stroke-width:1.9;'
                f'stroke-linecap:round;stroke-linejoin:round}}'
                f'.mark{{fill:{colour.name()};font-family:sans-serif;font-size:15px;'
                f'text-anchor:middle}}</style>{body}</svg>'
            )
            renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
            self._renderers[key] = renderer
        return renderer

    def _paint_component(self, painter: QPainter, colours, component) -> None:
        spec = component.symbol()
        centre = self.to_screen(component.x, component.y)
        selected = component.id == self.selected_component
        colour = colours["accent"] if selected else colours["symbol"]
        if spec.shape == "ic":
            self._paint_ic(painter, colours, component, colour)
        else:
            extent = max(spec.half_width, spec.half_height,
                         max((abs(p.x) for p in spec.pins), default=0),
                         max((abs(p.y) for p in spec.pins), default=0)) + 0.6
            half_px = extent * GRID * self.zoom
            target = QRectF(centre.x() - half_px, centre.y() - half_px,
                            half_px * 2, half_px * 2)
            self._symbol_renderer(component, colour).render(painter, target)
        if selected:
            bounds = self._component_bounds(component).adjusted(-0.35, -0.35, 0.35, 0.35)
            top_left = self.to_screen(bounds.left(), bounds.top())
            bottom_right = self.to_screen(bounds.right(), bounds.bottom())
            pen = QPen(colours["accent"], 1.2, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRectF(top_left, bottom_right))
        self._paint_component_labels(painter, colours, component)

    def _paint_ic(self, painter: QPainter, colours, component, colour) -> None:
        spec = component.symbol()
        half_w, half_h = spec.half_width, spec.half_height
        if component.rotation in (90, 270):
            half_w, half_h = half_h, half_w
        top_left = self.to_screen(component.x - half_w, component.y - half_h)
        bottom_right = self.to_screen(component.x + half_w, component.y + half_h)
        body = QRectF(top_left, bottom_right)
        painter.setPen(QPen(colour, 1.6))
        painter.setBrush(colours["body"])
        painter.drawRect(body)
        # Leads from the body edge out to each pin.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for name, (x, y) in pin_positions(spec, component.x, component.y,
                                          component.rotation).items():
            pin = self.to_screen(x, y)
            edge = QPointF(min(max(pin.x(), body.left()), body.right()),
                           min(max(pin.y(), body.top()), body.bottom()))
            painter.drawLine(edge, pin)

    def _paint_component_labels(self, painter: QPainter, colours, component) -> None:
        spec = component.symbol()
        bounds = self._component_bounds(component)
        centre_x = self.to_screen(component.x, component.y).x()
        top = self.to_screen(bounds.left(), bounds.top()).y()
        bottom = self.to_screen(bounds.left(), bounds.bottom()).y()
        family = self.font().family()
        id_font = QFont(family, 11)
        id_font.setBold(True)
        painter.setFont(id_font)
        painter.setPen(colours["symbol"])
        width = QFontMetricsF(id_font).horizontalAdvance(component.id)
        painter.drawText(QPointF(centre_x - width / 2, top - 6), component.id)
        if component.value:
            value_font = QFont(family, 10)
            painter.setFont(value_font)
            painter.setPen(colours["muted"])
            width = QFontMetricsF(value_font).horizontalAdvance(component.value)
            painter.drawText(QPointF(centre_x - width / 2, bottom + 16),
                             component.value)
        # Pin names: inside the body for rectangular parts, beside the pin
        # for other multi-terminal parts. Two-terminal parts need none.
        if len(spec.pins) <= 2:
            return
        pin_font = QFont(family, 9)
        painter.setFont(pin_font)
        painter.setPen(colours["muted"])
        metrics = QFontMetricsF(pin_font)
        positions = pin_positions(spec, component.x, component.y, component.rotation)
        local = {pin.name: pin for pin in spec.pins}
        for name, (x, y) in positions.items():
            pin = self.to_screen(x, y)
            dx, dy = x - component.x, y - component.y
            text_w = metrics.horizontalAdvance(name)
            if spec.shape == "ic":
                # Just inside the body edge the pin leaves from. The side is
                # decided by the pin's local position, not its distance
                # along the body, so end pins label like the rest.
                side_pin = abs(local[name].x) > spec.half_width
                if component.rotation in (90, 270):
                    side_pin = not side_pin and abs(local[name].y) <= spec.half_height
                if side_pin:
                    inward = -1 if dx > 0 else 1
                    half = spec.half_width if component.rotation in (0, 180) \
                        else spec.half_height
                    edge_x = self.to_screen(
                        component.x + (half if dx > 0 else -half), y).x()
                    label_x = edge_x + inward * 4 - (text_w if inward < 0 else 0)
                    painter.drawText(QPointF(label_x, pin.y() + 3), name)
                else:
                    painter.drawText(QPointF(pin.x() - text_w / 2,
                                             pin.y() + (14 if dy < 0 else -6)), name)
            else:
                length = math.hypot(dx, dy) or 1.0
                label_x = pin.x() + dx / length * 7 - (text_w if dx < 0 else 0)
                if abs(dx) < 0.1:
                    label_x = pin.x() + 6
                painter.drawText(QPointF(label_x, pin.y() + 3), name)


    _LED_COLOURS = {
        "red": "#d64541", "green": "#3fae5a", "blue": "#4a7fd4",
        "yellow": "#e3b505", "amber": "#e8a13a", "orange": "#e07b2a",
        "white": "#e8e8e8", "violet": "#8a5fc0", "purple": "#8a5fc0",
    }

    def _paint_device_states(self, painter: QPainter, colours) -> None:
        """Live simulation state: flat fills only, no glow effects."""
        for key, state in self.device_states.items():
            if state.get("onboard"):
                board_id = key.rsplit(".", 1)[0]
                if board_id not in self.model:
                    continue
                board = self.model.get_component(board_id)
                spec = board.symbol()
                point = self.to_screen(board.x + spec.half_width - 0.45,
                                       board.y - spec.half_height + 0.45)
                brightness = state.get("brightness", 1.0 if state.get("on") else 0.0)
                colour = QColor("#3fae5a")
                colour.setAlphaF(0.25 + 0.75 * brightness if brightness else 0.15)
                painter.setPen(QPen(colours["muted"], 1))
                painter.setBrush(colour)
                painter.drawEllipse(point, 5, 5)
                continue
            if key not in self.model:
                continue
            component = self.model.get_component(key)
            centre = self.to_screen(component.x, component.y)
            kind = state.get("kind", component.type)
            if kind == "led":
                brightness = state.get("brightness", 0.0)
                if brightness > 0:
                    colour = QColor(self._LED_COLOURS.get(
                        component.value.strip().casefold(), "#e8a13a"))
                    colour.setAlphaF(0.35 + 0.65 * min(1.0, brightness))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(colour)
                    radius = 0.62 * GRID * self.zoom
                    painter.drawEllipse(centre, radius, radius)
            elif kind == "buzzer" and state.get("on"):
                painter.setPen(QPen(colours["accent"], 1.8))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                for radius in (0.75, 1.05):
                    r = radius * GRID * self.zoom
                    painter.drawArc(QRectF(centre.x() - r, centre.y() - r, 2 * r, 2 * r),
                                    -50 * 16, 100 * 16)
            elif kind == "servo" and state.get("angle") is not None:
                angle = math.radians(180.0 - state["angle"])
                length = 1.5 * GRID * self.zoom
                end = QPointF(centre.x() + length * math.cos(angle),
                              centre.y() - length * math.sin(angle))
                painter.setPen(QPen(colours["accent"], 2.4))
                painter.drawLine(centre, end)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(colours["accent"])
                painter.drawEllipse(centre, 4, 4)
            elif kind == "button" and state.get("on"):
                bounds = self._component_bounds(component).adjusted(-0.5, -0.9, 0.5, 0.2)
                top_left = self.to_screen(bounds.left(), bounds.top())
                bottom_right = self.to_screen(bounds.right(), bounds.bottom())
                colour = QColor(colours["accent"])
                colour.setAlphaF(0.35)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(colour)
                painter.drawRect(QRectF(top_left, bottom_right))
            elif kind == "potentiometer":
                position = state.get("position", 0.5)
                x = component.x - 1.1 + 2.2 * position
                point = self.to_screen(x, component.y - 0.75)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(colours["accent"])
                painter.drawEllipse(point, 4, 4)

    def _paint_pins(self, painter: QPainter, colours) -> None:
        connected = set()
        for edge in self.model.edges:
            connected.update(edge)
        for net in self.model.nets:
            if len(net.pins) == 1:
                connected.update(net.pins)
        for component in self.model.components:
            spec = component.symbol()
            for name, (x, y) in pin_positions(spec, component.x, component.y,
                                              component.rotation).items():
                ref = f"{component.id}.{name}"
                point = self.to_screen(x, y)
                if ref == self.pending_pin or ref == self._hover_pin:
                    painter.setPen(QPen(colours["accent"], 1.6))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawEllipse(point, 6, 6)
                if ref in connected:
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(colours["wire"])
                    painter.drawEllipse(point, 3, 3)
                else:
                    # Open square: the conventional unconnected-pin marker.
                    painter.setPen(QPen(colours["open_pin"], 1.4))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRect(QRectF(point.x() - 3, point.y() - 3, 6, 6))

    def _paint_net_labels(self, painter: QPainter, colours) -> None:
        font = QFont(self.font().family(), 10)
        painter.setFont(font)
        metrics = QFontMetricsF(font)
        for net in self.model.nets:
            if len(net.pins) < 2:
                continue
            best = None
            for edge in self.model.edges:
                if edge[0] not in net.pins or edge[1] not in net.pins:
                    continue
                points = self._route_edge(edge)
                for a, b in zip(points, points[1:]):
                    length = abs(a.x() - b.x()) + abs(a.y() - b.y())
                    if best is None or length > best[0]:
                        best = (length, a, b)
            if best is None:
                continue
            _, a, b = best
            mid = self.to_screen((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)
            width = metrics.horizontalAdvance(net.name)
            if abs(a.x() - b.x()) < 1e-9:
                # Beside vertical wires, like a KiCad net label.
                text_x, text_y = mid.x() - width - 5, mid.y() + 3
            else:
                text_x, text_y = mid.x() - width / 2, mid.y() - 5
            rect = QRectF(text_x - 3, text_y - 11, width + 6, 14)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(colours["background"])
            painter.drawRect(rect)
            painter.setPen(colours["muted"])
            painter.drawText(QPointF(text_x, text_y), net.name)

    # -- hit testing -----------------------------------------------------------

    def _pin_at(self, screen: QPointF) -> str | None:
        best, best_distance = None, 10.0
        for component in self.model.components:
            spec = component.symbol()
            for name, (x, y) in pin_positions(spec, component.x, component.y,
                                              component.rotation).items():
                point = self.to_screen(x, y)
                distance = math.hypot(point.x() - screen.x(), point.y() - screen.y())
                if distance < best_distance:
                    best, best_distance = f"{component.id}.{name}", distance
        return best

    def _component_at(self, screen: QPointF) -> str | None:
        world = self.to_world(screen)
        for component in reversed(self.model.components):
            if self._component_bounds(component).adjusted(-0.2, -0.2, 0.2, 0.2) \
                    .contains(world):
                return component.id
        return None

    def _edge_at(self, screen: QPointF) -> tuple[str, str] | None:
        best, best_distance = None, 7.0
        for edge in self.model.edges:
            points = [self.to_screen(p.x(), p.y()) for p in self._route_edge(edge)]
            for a, b in zip(points, points[1:]):
                distance = _distance_to_segment(screen, a, b)
                if distance < best_distance:
                    best, best_distance = edge, distance
        return best

    # -- mouse and keyboard ------------------------------------------------------

    def mousePressEvent(self, event) -> None:
        self.setFocus()
        position = event.position()
        if event.button() == Qt.MouseButton.MiddleButton:
            self._pan_start = position
            self._pan_offset = QPointF(self.offset)
            return
        if event.button() == Qt.MouseButton.RightButton:
            self.cancel_pending()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pin = self._pin_at(position)
        if pin is not None:
            if self.pending_pin is None:
                self.pending_pin = pin
                self.status_message.emit(
                    f"Wiring from {pin}: click another pin to connect, "
                    "or press Escape to cancel.")
            elif pin == self.pending_pin:
                self.pending_pin = None
            else:
                try:
                    name = self.model.connect(self.pending_pin, pin)
                    self.status_message.emit(f"Connected {self.pending_pin} to {pin} "
                                             f"on net {name}.")
                except EditorError as exc:
                    self.status_message.emit(str(exc))
                self.pending_pin = None
                self.refresh()
                return
            self.update()
            return
        cid = self._component_at(position)
        if cid is not None and self.simulation_running:
            component = self.model.get_component(cid)
            if component.type == "button":
                self._active_button = cid
                self.button_state_changed.emit(cid, True)
                return
            if component.type == "potentiometer":
                self._active_potentiometer = cid
                self._set_potentiometer_from(position)
                return
        if cid is not None:
            self.selected_component = cid
            self.selected_edge = None
            component = self.model.get_component(cid)
            world = self.to_world(position)
            self._drag_component = cid
            self._drag_grab = QPointF(world.x() - component.x, world.y() - component.y)
            self._drag_moved = False
            self.update()
            self.selection_changed.emit()
            return
        edge = self._edge_at(position)
        if edge is not None:
            self.selected_edge = edge
            self.selected_component = None
            self.update()
            self.selection_changed.emit()
            return
        self.selected_component = None
        self.selected_edge = None
        self._pan_start = position
        self._pan_offset = QPointF(self.offset)
        self.update()
        self.selection_changed.emit()

    def mouseMoveEvent(self, event) -> None:
        position = event.position()
        self._cursor_world = self.to_world(position)
        if self._pan_start is not None:
            self.offset = self._pan_offset + (position - self._pan_start)
            self.update()
            return
        if self._active_potentiometer is not None and \
                event.buttons() & Qt.MouseButton.LeftButton:
            self._set_potentiometer_from(position)
            return
        if self._drag_component is not None and \
                event.buttons() & Qt.MouseButton.LeftButton:
            if not self._drag_moved:
                self.model.begin_transaction()
                self._drag_moved = True
            world = self.to_world(position)
            x = round((world.x() - self._drag_grab.x()) / _SNAP) * _SNAP
            y = round((world.y() - self._drag_grab.y()) / _SNAP) * _SNAP
            self.model.move_component(self._drag_component, x, y, record=False)
            self.update()
            return
        hover = self._pin_at(position)
        if hover != self._hover_pin:
            self._hover_pin = hover
            self.setCursor(Qt.CursorShape.CrossCursor if hover or self.pending_pin
                           else Qt.CursorShape.ArrowCursor)
            self.update()
        elif self.pending_pin is not None:
            self.update()

    def _set_potentiometer_from(self, position: QPointF) -> None:
        component = self.model.get_component(self._active_potentiometer)
        world = self.to_world(position)
        fraction = (world.x() - (component.x - 1.1)) / 2.2
        self.potentiometer_changed.emit(
            self._active_potentiometer, max(0.0, min(1.0, fraction)))

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self._active_button is not None:
                self.button_state_changed.emit(self._active_button, False)
                self._active_button = None
            self._active_potentiometer = None
            if self._drag_component is not None and self._drag_moved:
                self.model.commit_transaction()
                self.refresh()
            self._drag_component = None
            self._drag_moved = False
            self._pan_start = None
        elif event.button() == Qt.MouseButton.MiddleButton:
            self._pan_start = None

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        cid = self._component_at(event.position())
        if cid is not None:
            self.edit_component_requested.emit(cid)
            return
        edge = self._edge_at(event.position())
        if edge is not None:
            name = self.model.net_for_pin(edge[0])
            if name is not None:
                self.edit_net_requested.emit(name)

    def wheelEvent(self, event) -> None:
        steps = event.angleDelta().y() / 120.0
        if steps:
            self.set_zoom(self.zoom * (1.15 ** steps), event.position())

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_selection()
        elif key == Qt.Key.Key_Escape:
            self.cancel_pending()
            self.select_component(None)
        elif key == Qt.Key.Key_R:
            self.rotate_selection()
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down) \
                and self.selected_component is not None:
            dx = {Qt.Key.Key_Left: -_SNAP, Qt.Key.Key_Right: _SNAP}.get(key, 0.0)
            dy = {Qt.Key.Key_Up: -_SNAP, Qt.Key.Key_Down: _SNAP}.get(key, 0.0)
            component = self.model.get_component(self.selected_component)
            self.model.move_component(component.id, component.x + dx, component.y + dy)
            self.refresh()
        else:
            super().keyPressEvent(event)

    # -- drag and drop from the palette -------------------------------------------

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasText() and \
                event.mimeData().text() in BUILTIN_SYMBOLS:
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        kind = event.mimeData().text()
        if kind in BUILTIN_SYMBOLS:
            self.add_component_at(kind, self.to_world(event.position()))
            event.acceptProposedAction()
