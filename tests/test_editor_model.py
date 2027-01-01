"""Tests for the Qt-free desktop editor model. No PySide6 required."""

import pytest

from circuitgen.desktop.editor_model import (
    DEFAULT_VALUES,
    ID_PREFIXES,
    EditorComponent,
    EditorError,
    EditorModel,
    EditorNet,
)
from circuitgen.symbols import BUILTIN_SYMBOLS

HAS_PI = "raspberry_pi" in BUILTIN_SYMBOLS
HAS_ESP32 = "esp32" in BUILTIN_SYMBOLS


def net_map(model):
    return {net.name: set(net.pins) for net in model.nets}


def semantic(netlist):
    components = {
        row["id"]: (row["type"], row["value"], tuple(row.get("pins", ())))
        for row in netlist["components"]
    }
    nets = {row["name"]: set(row["pins"]) for row in netlist["nets"]}
    return components, nets


# -- adding, removing, editing components ------------------------------------


def test_add_component_defaults_and_views():
    model = EditorModel()
    assert len(model) == 0
    assert model.components == ()
    assert model.to_netlist() == {"components": [], "nets": []}
    cid = model.add_component("resistor", 3.0, -2.0)
    assert cid == "R1"
    assert "R1" in model
    component = model.get_component("R1")
    assert component == EditorComponent("R1", "resistor", "1 kΩ", 3.0, -2.0)
    assert component.pins is None
    assert component.symbol().pin_names == ("a", "b")
    assert model.components == (component,)
    with pytest.raises(EditorError):
        model.get_component("R99")


def test_add_every_builtin_type():
    model = EditorModel()
    ids = [model.add_component(kind) for kind in BUILTIN_SYMBOLS]
    assert len(set(ids)) == len(ids)
    for component in model.components:
        assert component.symbol().pin_names
        assert component.value == DEFAULT_VALUES.get(component.type, "")


def test_auto_ids_unique_per_prefix_and_reuse_free_numbers():
    model = EditorModel()
    assert model.add_component("resistor") == "R1"
    assert model.add_component("resistor") == "R2"
    assert model.add_component("diode") == "D1"
    assert model.add_component("led") == "D2"  # diode and led share D
    assert model.add_component("switch") == "SW1"
    assert model.add_component("lamp") == "LA1"
    assert model.add_component("fuse") == "F1"
    assert model.add_component("battery") == "BT1"
    assert model.add_component("dc_source") == "V1"
    assert model.add_component("ac_source") == "V2"
    assert model.add_component("current_source") == "I1"
    assert model.add_component("ground") == "GND1"
    assert model.add_component("npn") == "Q1"
    assert model.add_component("nmos") == "Q2"
    assert model.add_component("opamp") == "U1"
    assert model.add_component("ne555") == "U2"
    assert model.add_component("arduino_uno") == "U3"
    assert model.add_component("capacitor") == "C1"
    assert model.add_component("inductor") == "L1"
    model.remove_component("R1")
    assert model.add_component("resistor") == "R1"
    # An explicitly named part blocks that auto number.
    model.add_component("resistor", cid="R7")
    assert model.add_component("resistor") == "R3"


@pytest.mark.skipif(not HAS_PI, reason="raspberry_pi not in registry yet")
def test_raspberry_pi_prefix_and_default():
    model = EditorModel()
    assert model.add_component("raspberry_pi") == "PI1"
    assert model.get_component("PI1").value == "Raspberry Pi"


@pytest.mark.skipif(not HAS_ESP32, reason="esp32 not in registry yet")
def test_esp32_prefix_and_default():
    model = EditorModel()
    assert model.add_component("esp32") == "ESP1"
    assert model.get_component("ESP1").value == "ESP32 DevKit"


def test_prefix_and_value_dicts_cover_known_types():
    for kind in ("resistor", "arduino_uno", "raspberry_pi", "esp32"):
        assert kind in ID_PREFIXES
        assert kind in DEFAULT_VALUES
    assert DEFAULT_VALUES["ground"] == ""
    assert DEFAULT_VALUES["opamp"] == "LM358"
    assert DEFAULT_VALUES["ne555"] == "NE555"
    assert DEFAULT_VALUES["arduino_uno"] == "Arduino Uno"


def test_add_component_rejects_bad_input_without_side_effects():
    model = EditorModel()
    model.add_component("resistor", cid="R1")
    for call in (
        lambda: model.add_component("flux_capacitor"),
        lambda: model.add_component("custom_thing"),
        lambda: model.add_component("resistor", cid="R1"),
        lambda: model.add_component("resistor", cid="1R"),
        lambda: model.add_component("resistor", cid="R 1"),
        lambda: model.add_component("resistor", cid="R" * 33),
        lambda: model.add_component("resistor", value="x" * 101),
        lambda: model.add_component("resistor", value="bad\nvalue"),
        lambda: model.add_component("resistor", x=float("inf")),
        lambda: model.add_component("resistor", y=float("nan")),
        lambda: model.add_component("resistor", x=True),
        lambda: model.add_component("resistor", rotation=45),
        lambda: model.add_component("resistor", rotation=90.0),
    ):
        with pytest.raises(EditorError):
            call()
    assert len(model) == 1
    # Only the first successful add is on the undo stack.
    assert model.undo() is True
    assert model.undo() is False


def test_remove_component_removes_edges_and_single_pin_nets():
    model = EditorModel.from_netlist({
        "components": [
            {"id": "R1", "type": "resistor", "value": "1 kΩ"},
            {"id": "R2", "type": "resistor", "value": "2 kΩ"},
            {"id": "R3", "type": "resistor", "value": "3 kΩ"},
        ],
        "nets": [
            {"name": "MID", "pins": ["R1.b", "R2.a", "R3.a"]},
            {"name": "TAIL", "pins": ["R2.b"]},
        ],
    })
    model.remove_component("R2")
    assert [c.id for c in model.components] == ["R1", "R3"]
    assert net_map(model) == {"MID": {"R1.b", "R3.a"}}
    assert model.edges == (("R1.b", "R3.a"),)
    with pytest.raises(EditorError):
        model.remove_component("R2")


def test_remove_component_can_split_net_and_isolate_pin():
    model = EditorModel()
    for _ in range(3):
        model.add_component("resistor")
    model.connect("R1.b", "R2.a")
    model.rename_net("NET1", "CHAIN")
    model.connect("R2.b", "R3.a")
    model.remove_component("R2")
    # R1.b and R3.a were only linked through R2 pins, so no net remains.
    assert model.nets == ()
    assert model.edges == ()
    assert set(model.unconnected_pins()) == {"R1.a", "R1.b", "R3.a", "R3.b"}


def test_rename_component_updates_edges_nets_and_order():
    model = EditorModel()
    model.add_component("resistor")
    model.add_component("led")
    model.connect("R1.b", "D1.a")
    model.rename_component("R1", "RLOAD")
    assert [c.id for c in model.components] == ["RLOAD", "D1"]
    assert model.edges == (("D1.a", "RLOAD.b"),)
    assert net_map(model) == {"NET1": {"RLOAD.b", "D1.a"}}
    model.rename_component("RLOAD", "RLOAD")  # no-op, no undo entry
    with pytest.raises(EditorError):
        model.rename_component("RLOAD", "D1")
    with pytest.raises(EditorError):
        model.rename_component("RLOAD", "9BAD")
    with pytest.raises(EditorError):
        model.rename_component("NOPE", "R9")
    assert model.undo() is True  # undoes the real rename only
    assert [c.id for c in model.components] == ["R1", "D1"]


def test_set_value_move_rotate():
    model = EditorModel()
    model.add_component("capacitor", 1.0, 2.0)
    model.set_value("C1", "10 uF")
    assert model.get_component("C1").value == "10 uF"
    with pytest.raises(EditorError):
        model.set_value("C1", "x" * 101)
    with pytest.raises(EditorError):
        model.set_value("C1", "tab\tvalue")
    with pytest.raises(EditorError):
        model.set_value("C9", "10 uF")
    model.move_component("C1", 5.5, -3.0)
    assert (model.get_component("C1").x, model.get_component("C1").y) == (5.5, -3.0)
    with pytest.raises(EditorError):
        model.move_component("C1", float("nan"), 0.0)
    for expected in (90, 180, 270, 0):
        model.rotate_component("C1")
        assert model.get_component("C1").rotation == expected
    model.rotate_component("C1", 270)
    assert model.get_component("C1").rotation == 270
    with pytest.raises(EditorError):
        model.rotate_component("C1", 45)
    with pytest.raises(EditorError):
        model.rotate_component("C9")


def test_no_op_edits_create_no_undo_entry():
    model = EditorModel()
    model.add_component("resistor", 1.0, 1.0)
    model.set_value("R1", "1 kΩ")
    model.move_component("R1", 1.0, 1.0)
    model.rotate_component("R1", 0)
    assert model.undo() is True
    assert len(model) == 0
    assert model.undo() is False


# -- connecting and disconnecting ----------------------------------------------


def test_connect_creates_named_net_and_edge():
    model = EditorModel()
    model.add_component("battery")
    model.add_component("resistor")
    name = model.connect("BT1.p", "R1.a")
    assert name == "NET1"
    assert model.edges == (("BT1.p", "R1.a"),)
    assert model.nets == (EditorNet("NET1", ("BT1.p", "R1.a")),)
    assert model.net_for_pin("R1.a") == "NET1"
    assert model.net_for_pin("R1.b") is None
    assert model.unconnected_pins() == ("BT1.n", "R1.b")
    # A second, separate net gets the next auto name.
    model.add_component("led")
    assert model.connect("R1.b", "D1.a") == "NET2"


def test_connect_rejects_self_and_unknown_pins():
    model = EditorModel()
    model.add_component("resistor")
    for pair in (("R1.a", "R1.a"), ("R1.a", "R1.zzz"), ("R9.a", "R1.b"),
                 ("R1a", "R1.b"), ("R1.a.b", "R1.b"), (None, "R1.b")):
        with pytest.raises(EditorError):
            model.connect(*pair)
    assert model.edges == ()
    with pytest.raises(EditorError):
        model.net_for_pin("R1.zzz")
    with pytest.raises(EditorError):
        model.disconnect_pin("R9.a")


def test_connect_same_net_adds_wire_then_exact_edge_is_no_op():
    model = EditorModel()
    for _ in range(3):
        model.add_component("resistor")
    model.connect("R1.b", "R2.a")
    model.connect("R2.a", "R3.a")
    # Already one net, but the direct wire is new and should be recorded.
    assert model.connect("R1.b", "R3.a") == "NET1"
    assert len(model.edges) == 3
    # Repeating the exact edge changes nothing and adds no undo step.
    assert model.connect("R3.a", "R1.b") == "NET1"
    assert model.undo() is True
    assert len(model.edges) == 2
    assert net_map(model) == {"NET1": {"R1.b", "R2.a", "R3.a"}}


def test_merge_prefers_user_name_then_alphabetical():
    model = EditorModel()
    for _ in range(4):
        model.add_component("resistor")
    model.connect("R1.b", "R2.a")          # NET1
    model.connect("R3.b", "R4.a")          # NET2
    model.rename_net("NET2", "VOUT")
    assert model.connect("R2.a", "R3.b") == "VOUT"
    assert net_map(model) == {"VOUT": {"R1.b", "R2.a", "R3.b", "R4.a"}}

    model = EditorModel()
    for _ in range(4):
        model.add_component("resistor")
    model.connect("R1.b", "R2.a")
    model.rename_net("NET1", "ZEBRA")
    model.connect("R3.b", "R4.a")
    model.rename_net("NET2", "ALPHA")
    assert model.connect("R2.a", "R3.b") == "ALPHA"

    # Two auto names merge to the alphabetically first.
    model = EditorModel()
    for _ in range(4):
        model.add_component("resistor")
    model.connect("R1.b", "R2.a")
    model.connect("R3.b", "R4.a")
    assert model.connect("R2.a", "R3.b") == "NET1"


def test_connect_extends_existing_net_keeping_name():
    model = EditorModel()
    for _ in range(3):
        model.add_component("resistor")
    model.connect("R1.b", "R2.a")
    model.rename_net("NET1", "MID")
    assert model.connect("R3.a", "R1.b") == "MID"
    assert net_map(model) == {"MID": {"R1.b", "R2.a", "R3.a"}}


def test_disconnect_bridge_splits_and_renames():
    model = EditorModel()
    for _ in range(4):
        model.add_component("resistor")
    model.connect("R1.b", "R2.a")
    model.connect("R3.b", "R4.a")
    model.rename_net("NET2", "RIGHT")
    model.connect("R2.a", "R3.b")  # merges into RIGHT
    model.disconnect("R2.a", "R3.b")
    # The part containing the first pin keeps the name.
    assert net_map(model) == {
        "RIGHT": {"R1.b", "R2.a"},
        "NET3": {"R3.b", "R4.a"},
    }
    assert model.edges == (("R1.b", "R2.a"), ("R3.b", "R4.a"))


def test_disconnect_chain_end_isolates_pin():
    model = EditorModel()
    for _ in range(3):
        model.add_component("resistor")
    model.connect("R1.b", "R2.a")
    model.connect("R2.a", "R3.a")
    model.rename_net("NET1", "MID")
    # First pin keeps the name, but it is isolated, so the name is dropped
    # and the remaining pair gets a fresh auto name.
    model.disconnect("R1.b", "R2.a")
    assert net_map(model) == {"NET2": {"R2.a", "R3.a"}}
    assert model.net_for_pin("R1.b") is None
    assert "R1.b" in model.unconnected_pins()


def test_disconnect_triangle_edge_keeps_net():
    model = EditorModel()
    for _ in range(3):
        model.add_component("resistor")
    model.connect("R1.b", "R2.a")
    model.connect("R2.a", "R3.a")
    model.connect("R1.b", "R3.a")
    model.rename_net("NET1", "TRI")
    model.disconnect("R1.b", "R3.a")
    assert net_map(model) == {"TRI": {"R1.b", "R2.a", "R3.a"}}
    assert len(model.edges) == 2
    # A chain loses connectivity where a triangle did not.
    model.disconnect("R2.a", "R3.a")
    assert net_map(model) == {"TRI": {"R1.b", "R2.a"}}
    assert model.net_for_pin("R3.a") is None


def test_disconnect_missing_edge_raises():
    model = EditorModel()
    model.add_component("resistor")
    model.add_component("resistor")
    with pytest.raises(EditorError):
        model.disconnect("R1.b", "R2.a")
    model.connect("R1.b", "R2.a")
    with pytest.raises(EditorError):
        model.disconnect("R1.a", "R2.b")


def test_disconnect_pin_keeps_remaining_net_name():
    model = EditorModel()
    for _ in range(3):
        model.add_component("resistor")
    model.connect("R1.b", "R2.a")
    model.connect("R2.a", "R3.a")
    model.rename_net("NET1", "MID")
    model.disconnect_pin("R1.b")
    assert net_map(model) == {"MID": {"R2.a", "R3.a"}}
    assert model.edges == (("R2.a", "R3.a"),)
    model.disconnect_pin("R2.a")
    # One pin remains, so it becomes unconnected instead of a single net.
    assert model.nets == ()
    assert model.net_for_pin("R3.a") is None


def test_disconnect_pin_star_center_splits_deterministically():
    model = EditorModel.from_netlist({
        "components": [
            {"id": f"R{i}", "type": "resistor", "value": "1 kΩ"}
            for i in range(1, 6)
        ],
        "nets": [{"name": "STAR",
                  "pins": ["R1.b", "R2.a", "R3.a", "R4.a", "R5.a"]}],
    })
    # Add a second wire so one branch survives the center removal.
    model.connect("R4.a", "R5.a")
    model.disconnect_pin("R1.b")
    # R2.a and R3.a are isolated; the surviving pair keeps the name.
    assert net_map(model) == {"STAR": {"R4.a", "R5.a"}}


def test_disconnect_unconnected_pin_is_no_op():
    model = EditorModel()
    model.add_component("resistor")
    model.disconnect_pin("R1.a")
    assert model.undo() is True  # only the add
    assert model.undo() is False


def test_rename_net_validation():
    model = EditorModel()
    model.add_component("resistor")
    model.add_component("resistor")
    model.connect("R1.b", "R2.a")
    model.connect("R1.a", "R2.b")
    model.rename_net("NET1", "VOUT")
    assert set(net_map(model)) == {"VOUT", "NET2"}
    model.rename_net("VOUT", "VOUT")  # no-op
    with pytest.raises(EditorError):
        model.rename_net("VOUT", "NET2")
    with pytest.raises(EditorError):
        model.rename_net("VOUT", "2BAD")
    with pytest.raises(EditorError):
        model.rename_net("MISSING", "NEWNAME")
    # Auto names keep counting up; a freed number is not reused.
    model.disconnect_pin("R1.a")
    model.add_component("led")
    assert model.connect("R1.a", "D1.a") == "NET3"


def test_nets_sorted_by_name_pins_in_component_order():
    model = EditorModel()
    model.add_component("led")       # D1 first
    model.add_component("resistor")  # R1 second
    model.add_component("battery")   # BT1 third
    model.connect("R1.b", "D1.a")
    model.rename_net("NET1", "ZNET")
    model.connect("BT1.p", "R1.a")
    model.rename_net("NET2", "ANET")
    assert [net.name for net in model.nets] == ["ANET", "ZNET"]
    # Pins follow component insertion order, not alphabetical order.
    assert model.nets[1].pins == ("D1.a", "R1.b")
    assert model.nets[0].pins == ("R1.a", "BT1.p")


# -- undo, redo, transactions, dirty -------------------------------------------


def test_undo_redo_across_several_ops():
    model = EditorModel()
    assert model.can_undo is False
    assert model.undo() is False
    assert model.redo() is False
    model.add_component("battery")
    model.add_component("resistor")
    model.connect("BT1.p", "R1.a")
    model.rename_net("NET1", "VIN")
    model.move_component("R1", 8.0, 0.0)
    assert model.can_undo is True

    assert model.undo() is True
    assert model.get_component("R1").x == 0.0
    assert model.undo() is True
    assert set(net_map(model)) == {"NET1"}
    assert model.undo() is True
    assert model.nets == ()
    assert model.can_redo is True
    assert model.redo() is True
    assert set(net_map(model)) == {"NET1"}
    assert model.redo() is True
    assert set(net_map(model)) == {"VIN"}
    # A new mutation clears the redo stack.
    model.set_value("R1", "2 kΩ")
    assert model.can_redo is False
    assert model.redo() is False


def test_undo_restores_removed_component_and_nets():
    model = EditorModel.from_netlist({
        "components": [
            {"id": "V1", "type": "battery", "value": "9 V"},
            {"id": "R1", "type": "resistor", "value": "1 kΩ"},
        ],
        "nets": [
            {"name": "VIN", "pins": ["V1.p", "R1.a"]},
            {"name": "TAIL", "pins": ["R1.b"]},
        ],
    })
    before = model.to_netlist()
    model.remove_component("R1")
    assert model.nets == ()
    assert model.undo() is True
    assert model.to_netlist() == before
    assert model.redo() is True
    assert [c.id for c in model.components] == ["V1"]


def test_undo_stack_capped_at_100():
    model = EditorModel()
    model.add_component("resistor")
    for index in range(150):
        model.move_component("R1", float(index + 1), 0.0)
    undone = 0
    while model.undo():
        undone += 1
    assert undone == 100


def test_transaction_coalesces_drag_moves():
    model = EditorModel()
    model.add_component("resistor", 0.0, 0.0)
    model.begin_transaction()
    for step in range(1, 6):
        model.move_component("R1", float(step), float(step))
    model.commit_transaction()
    assert (model.get_component("R1").x, model.get_component("R1").y) == (5.0, 5.0)
    assert model.undo() is True
    assert (model.get_component("R1").x, model.get_component("R1").y) == (0.0, 0.0)
    assert model.redo() is True
    assert (model.get_component("R1").x, model.get_component("R1").y) == (5.0, 5.0)


def test_transaction_groups_mixed_mutations_and_empty_is_no_op():
    model = EditorModel()
    model.begin_transaction()
    model.commit_transaction()
    assert model.can_undo is False
    assert model.is_dirty is False
    model.begin_transaction()
    model.add_component("resistor")
    model.add_component("led")
    model.connect("R1.b", "D1.a")
    model.commit_transaction()
    assert model.undo() is True
    assert len(model) == 0
    assert model.nets == ()
    assert model.undo() is False


def test_transaction_nesting_and_misuse_raise():
    model = EditorModel()
    with pytest.raises(EditorError):
        model.commit_transaction()
    model.begin_transaction()
    with pytest.raises(EditorError):
        model.begin_transaction()
    with pytest.raises(EditorError):
        model.undo()
    with pytest.raises(EditorError):
        model.redo()
    model.commit_transaction()


def test_move_without_record():
    model = EditorModel()
    model.add_component("resistor", 0.0, 0.0)
    model.mark_saved()
    model.move_component("R1", 4.0, 0.0, record=False)
    assert model.is_dirty is True
    # No undo step of its own: undo reverts the add, position included.
    assert model.undo() is True
    assert len(model) == 0
    assert model.is_dirty is True


def test_dirty_tracking_and_undo_back_to_saved():
    model = EditorModel()
    assert model.is_dirty is False
    model.add_component("resistor")
    assert model.is_dirty is True
    model.mark_saved()
    assert model.is_dirty is False
    model.set_value("R1", "2 kΩ")
    assert model.is_dirty is True
    assert model.undo() is True
    assert model.is_dirty is False  # back at the saved revision
    assert model.redo() is True
    assert model.is_dirty is True
    # Undo then a different edit must not alias the saved revision.
    assert model.undo() is True
    model.set_value("R1", "3 kΩ")
    assert model.is_dirty is True
    model.mark_saved()
    assert model.is_dirty is False


# -- netlist round trips --------------------------------------------------------


ROUND_TRIP = {
    "components": [
        {"id": "U1", "type": "arduino_uno", "value": "Arduino Uno"},
        {"id": "S1", "type": "sensor_xyz", "value": "Generic I2C sensor",
         "pins": ["VCC", "GND", "SDA", "SCL"]},
        {"id": "R1", "type": "resistor", "value": "330Ω"},
        {"id": "D1", "type": "led", "value": "red"},
        {"id": "GND1", "type": "ground", "value": ""},
        {"id": "GND2", "type": "ground", "value": "", "pins": ["earth"]},
    ],
    "nets": [
        {"name": "VCC", "pins": ["U1.5V", "S1.VCC"]},
        {"name": "GND", "pins": ["U1.GND", "S1.GND", "D1.b", "GND1.gnd",
                                "GND2.earth"]},
        {"name": "SDA", "pins": ["U1.A4", "S1.SDA"]},
        {"name": "LEDA", "pins": ["R1.b", "D1.a"]},
        {"name": "SPARE", "pins": ["U1.D2"]},
    ],
}


def test_from_netlist_round_trip_semantic_equality():
    model = EditorModel.from_netlist(ROUND_TRIP)
    assert semantic(model.to_netlist()) == semantic(ROUND_TRIP)
    assert model.is_dirty is False
    assert model.can_undo is False
    assert model.can_redo is False
    # Custom pins and the renamed ground pin survive; plain builtins and
    # the default ground carry no pin list.
    assert model.get_component("S1").pins == ("VCC", "GND", "SDA", "SCL")
    assert model.get_component("GND2").pins == ("earth",)
    assert model.get_component("GND1").pins is None
    assert model.get_component("U1").pins is None
    rows = {row["id"]: row for row in model.to_netlist()["components"]}
    assert "pins" not in rows["R1"]
    assert rows["S1"]["pins"] == ["VCC", "GND", "SDA", "SCL"]
    # Star edges from the first listed pin of each multi-pin net.
    assert ("D1.b", "U1.GND") in model.edges
    assert ("GND1.gnd", "U1.GND") in model.edges
    assert model.net_for_pin("U1.D2") == "SPARE"
    # Reloading the serialized form is stable.
    again = EditorModel.from_netlist(model.to_netlist())
    assert semantic(again.to_netlist()) == semantic(ROUND_TRIP)


def test_single_pin_net_merge_rename_and_disconnect():
    model = EditorModel.from_netlist({
        "components": [
            {"id": "R1", "type": "resistor", "value": "1 kΩ"},
            {"id": "R2", "type": "resistor", "value": "1 kΩ"},
        ],
        "nets": [{"name": "VOUT", "pins": ["R1.b"]}],
    })
    assert model.nets == (EditorNet("VOUT", ("R1.b",)),)
    model.rename_net("VOUT", "OUTPUT")
    # Merging the preserved single-pin net keeps its user name.
    assert model.connect("R1.b", "R2.a") == "OUTPUT"
    assert net_map(model) == {"OUTPUT": {"R1.b", "R2.a"}}
    assert model.undo() is True
    assert net_map(model) == {"OUTPUT": {"R1.b"}}
    # Disconnecting the pin drops the single-pin net entirely.
    model.disconnect_pin("R1.b")
    assert model.nets == ()


def test_from_netlist_rejects_invalid_input():
    bad_inputs = [
        {"components": [], "nets": []},
        {"components": [{"id": "R1", "type": "resistor", "value": "1 kΩ"}],
         "nets": []},
        {"components": [{"id": "R1", "type": "nope", "value": ""}],
         "nets": [{"name": "N1", "pins": ["R1.a"]}]},
        {"components": [{"id": "R1", "type": "resistor", "value": "1 kΩ"}],
         "nets": [{"name": "N1", "pins": ["R1.zzz"]}]},
        {"components": [{"id": "R1", "type": "resistor", "value": "1 kΩ"},
                        {"id": "R1", "type": "led", "value": "red"}],
         "nets": [{"name": "N1", "pins": ["R1.a"]}]},
        {"components": [{"id": "R1", "type": "resistor", "value": "1 kΩ"}],
         "nets": [{"name": "N1", "pins": ["R1.a"]},
                  {"name": "N2", "pins": ["R1.a"]}]},
        "not a dict",
        {"components": []},
    ]
    for data in bad_inputs:
        with pytest.raises(EditorError):
            EditorModel.from_netlist(data)


def test_to_netlist_component_order_and_net_sorting():
    model = EditorModel()
    model.add_component("led")
    model.add_component("resistor")
    model.connect("R1.b", "D1.a")
    model.rename_net("NET1", "LEDA")
    netlist = model.to_netlist()
    assert [row["id"] for row in netlist["components"]] == ["D1", "R1"]
    assert netlist["nets"] == [{"name": "LEDA", "pins": ["D1.a", "R1.b"]}]


# -- auto-layout -----------------------------------------------------------------


def bounding_box(component):
    symbol = component.symbol()
    xs = [pin.x for pin in symbol.pins] + [-symbol.half_width, symbol.half_width]
    ys = [pin.y for pin in symbol.pins] + [-symbol.half_height, symbol.half_height]
    return (component.x + min(xs), component.y + min(ys),
            component.x + max(xs), component.y + max(ys))


def test_auto_layout_distinct_and_non_overlapping():
    rows = [
        {"id": "U1", "type": "arduino_uno", "value": "Arduino Uno"},
        {"id": "R1", "type": "resistor", "value": "1 kΩ"},
        {"id": "D1", "type": "led", "value": "red"},
        {"id": "BT1", "type": "battery", "value": "9 V"},
        {"id": "Q1", "type": "npn", "value": "2N3904"},
        {"id": "U2", "type": "opamp", "value": "LM358"},
        {"id": "U3", "type": "ne555", "value": "NE555"},
        {"id": "GND1", "type": "ground", "value": ""},
        {"id": "S1", "type": "sensor_xyz", "value": "sensor",
         "pins": ["VCC", "GND", "SDA", "SCL", "INT", "RST"]},
        {"id": "C1", "type": "capacitor", "value": "100 nF"},
        {"id": "L1", "type": "inductor", "value": "10 mH"},
        {"id": "SW1", "type": "switch", "value": "SPST"},
    ]
    if HAS_PI:
        rows.append({"id": "PI1", "type": "raspberry_pi",
                     "value": "Raspberry Pi"})
    if HAS_ESP32:
        rows.append({"id": "ESP1", "type": "esp32", "value": "ESP32 DevKit"})
    model = EditorModel.from_netlist({
        "components": rows,
        "nets": [{"name": "N1", "pins": ["R1.a", "D1.a"]}],
    })
    positions = [(c.x, c.y) for c in model.components]
    assert len(set(positions)) == len(positions)
    boxes = [bounding_box(c) for c in model.components]
    for index, first in enumerate(boxes):
        for second in boxes[index + 1:]:
            overlaps = (first[0] < second[2] and second[0] < first[2]
                        and first[1] < second[3] and second[1] < first[3])
            assert not overlaps, (first, second)


# -- validation --------------------------------------------------------------------


def test_validate_valid_circuit_has_erc_report():
    model = EditorModel()
    model.add_component("battery")
    model.add_component("resistor")
    model.add_component("resistor")
    model.add_component("ground")
    model.connect("BT1.p", "R1.a")
    model.rename_net("NET1", "VIN")
    model.connect("R1.b", "R2.a")
    model.rename_net("NET2", "VOUT")
    model.connect("R2.b", "BT1.n")
    model.connect("BT1.n", "GND1.gnd")
    result = model.validate()
    assert result.valid is True
    assert result.errors == []
    assert result.model is not None
    assert result.electrical_report is not None


def test_validate_empty_and_incomplete_models_do_not_raise():
    empty = EditorModel()
    result = empty.validate()
    assert result.valid is False
    assert result.errors
    assert result.model is None

    incomplete = EditorModel()
    incomplete.add_component("resistor")
    result = incomplete.validate()
    assert result.valid is False
    assert result.errors


# -- boards -------------------------------------------------------------------------


@pytest.mark.skipif(not HAS_PI, reason="raspberry_pi not in registry yet")
def test_raspberry_pi_gpio_led_circuit():
    model = EditorModel()
    pi = model.add_component("raspberry_pi")
    resistor = model.add_component("resistor", cid="R1", value="330 Ω")
    led = model.add_component("led")
    ground = model.add_component("ground")
    assert (pi, led, ground) == ("PI1", "D1", "GND1")
    assert "GPIO17" in model.get_component(pi).pin_names
    assert model.connect("PI1.GPIO17", "R1.a") == "NET1"
    model.rename_net("NET1", "GPIO17_OUT")
    model.connect("R1.b", "D1.a")
    model.connect("D1.b", "PI1.GND")
    model.connect("PI1.GND", "GND1.gnd")
    assert net_map(model)["GPIO17_OUT"] == {"PI1.GPIO17", "R1.a"}
    result = model.validate()
    assert result.valid is True
    assert result.electrical_report is not None
    # Round trip through a netlist keeps the board and its nets.
    again = EditorModel.from_netlist(model.to_netlist())
    assert semantic(again.to_netlist()) == semantic(model.to_netlist())


@pytest.mark.skipif(not HAS_ESP32, reason="esp32 not in registry yet")
def test_esp32_gpio_connection():
    model = EditorModel()
    esp = model.add_component("esp32")
    model.add_component("resistor")
    assert esp == "ESP1"
    assert "GPIO17" in model.get_component(esp).pin_names
    assert model.connect("ESP1.GPIO17", "R1.a") == "NET1"
    assert model.validate().valid is True
