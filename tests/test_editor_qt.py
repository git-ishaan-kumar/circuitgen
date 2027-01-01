"""Offscreen Qt smoke tests for the visual circuit editor."""
import json
import os
from pathlib import Path

import pytest

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "led.json"


@pytest.fixture(scope="module")
def application():
    if os.environ.get("CIRCUITGEN_REQUIRE_QT"):
        import PySide6.QtWidgets
    else:
        pytest.importorskip("PySide6.QtWidgets")
    from circuitgen.desktop.app import create_application

    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("QT_QPA_PLATFORM", "offscreen")
        yield create_application([])


@pytest.fixture
def qt_app(application, monkeypatch, tmp_path):
    monkeypatch.setenv("CIRCUITGEN_CONFIG_DIR", str(tmp_path / "config"))
    return application


def click_pin(canvas, pin_ref):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton,
                     pos=canvas.pin_screen_position(pin_ref).toPoint())


def wire(canvas, pin_a, pin_b):
    click_pin(canvas, pin_a)
    assert canvas.pending_pin == pin_a
    click_pin(canvas, pin_b)
    assert canvas.pending_pin is None


def make_editor(qt_app):
    from circuitgen.desktop.editor import EditorWindow

    window = EditorWindow()
    window.show()
    qt_app.processEvents()
    return window


def close_editor(window, monkeypatch=None):
    if monkeypatch is not None:
        from PySide6.QtWidgets import QMessageBox

        monkeypatch.setattr(QMessageBox, "question",
                            lambda *args: QMessageBox.StandardButton.Discard)
    window.close()
    window.deleteLater()


def test_palette_covers_every_registered_type(qt_app):
    from PySide6.QtCore import Qt
    from circuitgen.desktop.editor import ComponentPalette, palette_sections
    from circuitgen.symbols import BUILTIN_SYMBOLS

    sections = dict(palette_sections())
    assert [kind for kind, _ in sections["Boards"]] == [
        "arduino_uno", "raspberry_pi", "raspberry_pi_pico", "esp32"]
    listed = {kind for items in sections.values() for kind, _ in items}
    assert listed == set(BUILTIN_SYMBOLS)

    palette = ComponentPalette()
    kinds = {palette.list.item(row).data(Qt.ItemDataRole.UserRole)
             for row in range(palette.list.count())}
    assert set(BUILTIN_SYMBOLS) <= kinds
    palette.filter.setText("raspberry")
    visible = [palette.list.item(row).text() for row in range(palette.list.count())
               if not palette.list.item(row).isHidden()]
    assert "Raspberry Pi" in visible
    assert "Resistor" not in visible
    palette.deleteLater()


def test_place_wire_pi_gpio_to_led_and_delete(qt_app, monkeypatch):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest

    window = make_editor(qt_app)
    try:
        canvas = window.canvas
        pi = canvas.add_component_at("raspberry_pi", QPointF(0, 0))
        resistor = canvas.add_component_at("resistor", QPointF(9, -5))
        led = canvas.add_component_at("led", QPointF(9, -1))
        assert (pi, resistor, led) == ("PI1", "R1", "D1")
        wire(canvas, "PI1.GPIO17", "R1.a")
        wire(canvas, "R1.b", "D1.a")
        wire(canvas, "D1.b", "PI1.GND")
        netlist = window.model.to_netlist()
        assert {tuple(sorted(net["pins"])) for net in netlist["nets"]} == {
            ("PI1.GPIO17", "R1.a"), ("D1.a", "R1.b"), ("D1.b", "PI1.GND")}
        assert window.model.validate().valid
        assert "ERC: 0 errors" in window.erc_label.text()
        assert window.undo_action.isEnabled()

        # Select the R1.b to D1.a wire at a point on its routed path.
        edge = next(e for e in window.model.edges if set(e) == {"R1.b", "D1.a"})
        points = canvas._route_edge(edge)
        segments = [(abs(a.x() - b.x()) + abs(a.y() - b.y()), a, b)
                    for a, b in zip(points, points[1:])]
        _, a, b = max(segments)
        point = canvas.to_screen((a.x() + b.x()) / 2, (a.y() + b.y()) / 2).toPoint()
        QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=point)
        assert canvas.selected_edge is not None
        QTest.keyClick(canvas, Qt.Key.Key_Delete)
        assert len(window.model.nets) == 2
        window.undo_action.trigger()
        assert len(window.model.nets) == 3
        window.redo_action.trigger()
        assert len(window.model.nets) == 2
        window.undo_action.trigger()

        # Delete a selected component; its wires go with it.
        canvas.select_component("D1")
        assert canvas.delete_selection()
        assert "D1" not in window.model
        assert len(window.model.nets) == 1
    finally:
        close_editor(window, monkeypatch)


def test_drag_moves_component_with_grid_snap_and_zoom_pan(qt_app, monkeypatch):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest

    window = make_editor(qt_app)
    try:
        canvas = window.canvas
        canvas.add_component_at("resistor", QPointF(0, 0))
        start = canvas.component_screen_position("R1").toPoint()
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(canvas, start + QPoint(47, 33))
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton,
                           pos=start + QPoint(47, 33))
        component = window.model.get_component("R1")
        assert (component.x, component.y) == (2.5, 1.5)
        # One undo step for the whole drag.
        window.undo_action.trigger()
        component = window.model.get_component("R1")
        assert (component.x, component.y) == (0.0, 0.0)
        window.redo_action.trigger()

        zoom = canvas.zoom
        canvas.zoom_in()
        assert canvas.zoom > zoom
        canvas.fit()
        assert 0.2 <= canvas.zoom <= 2.0
        offset = QPointF(canvas.offset)
        empty = QPoint(30, canvas.height() - 30)
        QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=empty)
        QTest.mouseMove(canvas, empty + QPoint(40, -25))
        QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton,
                           pos=empty + QPoint(40, -25))
        assert canvas.offset == offset + QPointF(40, -25)
        assert canvas.selected_component is None
    finally:
        close_editor(window, monkeypatch)


def test_save_and_reopen_round_trip(qt_app, tmp_path, monkeypatch):
    from PySide6.QtCore import QPointF

    window = make_editor(qt_app)
    saved = []
    window.saved.connect(saved.append)
    try:
        canvas = window.canvas
        canvas.add_component_at("esp32", QPointF(0, 0))
        canvas.add_component_at("resistor", QPointF(9, -4))
        canvas.add_component_at("led", QPointF(9, 0))
        wire(canvas, "ESP1.GPIO2", "R1.a")
        wire(canvas, "R1.b", "D1.a")
        wire(canvas, "D1.b", "ESP1.GND")
        path = tmp_path / "esp32-led.json"
        window.path = path
        assert window.save_design()
        assert saved == [path]
        assert not window.model.is_dirty
        data = json.loads(path.read_text(encoding="utf-8"))
        assert {c["type"] for c in data["components"]} == {"esp32", "resistor", "led"}

        reopened = make_editor(qt_app)
        try:
            assert reopened.open_path(path)
            assert reopened.model.to_netlist()["components"] == data["components"]
            assert {tuple(sorted(n["pins"])) for n in reopened.model.to_netlist()["nets"]} \
                == {tuple(sorted(n["pins"])) for n in data["nets"]}
            assert not reopened.model.is_dirty
        finally:
            close_editor(reopened)
    finally:
        close_editor(window, monkeypatch)


def test_open_existing_example_and_preview(qt_app, monkeypatch):
    from PySide6.QtTest import QTest

    window = make_editor(qt_app)
    try:
        assert window.open_path(EXAMPLE)
        assert len(window.model.components) == 3
        assert window.model.validate().valid
        window.preview()
        for _ in range(300):
            if not window.tasks.busy:
                break
            QTest.qWait(10)
        assert not window.tasks.busy
        assert window._preview_dialog is not None
        assert not window._preview_dialog.preview.pixmap().isNull()
        window._preview_dialog.close()
    finally:
        close_editor(window, monkeypatch)


def test_welcome_design_action_opens_editor(qt_app, monkeypatch):
    from circuitgen.desktop.window import MainWindow

    window = MainWindow()
    window.show()
    try:
        assert window.welcome.action_rows[0].accessibleName() == "Design"
        window.welcome.action.emit("Design")
        assert window.editor is not None
        assert window.editor.isVisible()
        assert "Boards" in [title for title, _ in
                             __import__("circuitgen.desktop.editor",
                                        fromlist=["palette_sections"]).palette_sections()]
        window.editor.close()
        assert not window.editor.isVisible()
    finally:
        if window.editor is not None:
            close_editor(window.editor, monkeypatch)
        window.close()
        window.deleteLater()


def test_esp32_simulation_lights_led_and_saves_code(qt_app, tmp_path, monkeypatch):
    from PySide6.QtCore import QPointF
    from PySide6.QtTest import QTest

    window = make_editor(qt_app)
    try:
        canvas = window.canvas
        canvas.add_component_at("esp32", QPointF(0, 0))
        canvas.add_component_at("resistor", QPointF(9, -4))
        canvas.add_component_at("led", QPointF(9, 0))
        wire(canvas, "ESP1.GPIO2", "R1.a")
        wire(canvas, "R1.b", "D1.a")
        wire(canvas, "D1.b", "ESP1.GND")
        # Code panel appears for a simulated board with starter code.
        assert window.sim_panel.isVisible()
        assert "GPIO2" in window.sim_panel.code.toPlainText() or \
            "Pin(2" in window.sim_panel.code.toPlainText()
        window.sim_panel.code.setPlainText(
            "from machine import Pin\n"
            "import time\n"
            "led = Pin(2, Pin.OUT)\n"
            "led.on()\n"
            "print('led on')\n"
            "while True:\n"
            "    time.sleep_ms(50)\n"
        )
        window.run_simulation()
        assert canvas.simulation_running
        for _ in range(100):
            qt_app.processEvents()
            if canvas.device_states.get("D1", {}).get("brightness") == 1.0:
                break
            QTest.qWait(20)
        assert canvas.device_states["D1"]["brightness"] == 1.0
        assert "led on" in window.sim_panel.console.toPlainText()
        window.stop_simulation()
        assert not canvas.simulation_running
        assert canvas.device_states == {}

        path = tmp_path / "blink.json"
        window.path = path
        assert window.save_design()
        sidecar = tmp_path / "blink.py"
        assert sidecar.is_file()
        assert "Pin(2" in sidecar.read_text(encoding="utf-8")

        reopened = make_editor(qt_app)
        try:
            assert reopened.open_path(path)
            assert "Pin(2" in reopened.sim_panel.code.toPlainText()
        finally:
            close_editor(reopened, monkeypatch)
    finally:
        window.stop_simulation()
        close_editor(window, monkeypatch)


def test_pico_onboard_led_simulation(qt_app, monkeypatch):
    from PySide6.QtCore import QPointF
    from PySide6.QtTest import QTest

    window = make_editor(qt_app)
    try:
        canvas = window.canvas
        pico = canvas.add_component_at("raspberry_pi_pico", QPointF(0, 0))
        assert window.sim_panel.isVisible()
        window.sim_panel.code.setPlainText(
            "from machine import Pin\n"
            "import time\n"
            "led = Pin('LED', Pin.OUT)\n"
            "led.on()\n"
            "while True:\n"
            "    time.sleep_ms(50)\n"
        )
        window.run_simulation()
        for _ in range(100):
            qt_app.processEvents()
            state = canvas.device_states.get(f"{pico}.LED", {})
            if state.get("brightness") == 1.0 or state.get("on"):
                break
            QTest.qWait(20)
        state = canvas.device_states[f"{pico}.LED"]
        assert state.get("brightness") == 1.0 or state.get("on")
        window.stop_simulation()
    finally:
        window.stop_simulation()
        close_editor(window, monkeypatch)
