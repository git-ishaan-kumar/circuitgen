"""Semantic netlist diff: Python API and direct CLI, fully offline."""
from __future__ import annotations

import copy
import io
import json

import pytest

from circuitgen import CircuitError, NetlistDiff, diff_netlists
from circuitgen.cli import main


def base() -> dict:
    return {
        "components": [
            {"id": "V1", "type": "battery", "value": "9 V"},
            {"id": "R1", "type": "resistor", "value": "1 kΩ"},
            {"id": "R2", "type": "resistor", "value": "2 kΩ"},
        ],
        "nets": [
            {"name": "VIN", "pins": ["V1.p", "R1.a"]},
            {"name": "VOUT", "pins": ["R1.b", "R2.a"]},
            {"name": "GND", "pins": ["R2.b", "V1.n"]},
        ],
    }


def write(tmp_path, name, data) -> str:
    path = tmp_path / name
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return str(path)


def test_identical_netlists_have_empty_diff():
    result = diff_netlists(base(), base())
    assert isinstance(result, NetlistDiff)
    assert result.identical and result.total_changes == 0
    assert result.components == () and result.nets == ()
    assert result.format_text() == "No differences: the netlists are semantically identical."
    payload = result.as_dict()
    assert payload["identical"] is True
    assert payload["summary"] == {
        "components": {"added": 0, "removed": 0, "changed": 0},
        "nets": {"added": 0, "removed": 0, "changed": 0},
        "total_changes": 0,
    }
    json.dumps(payload)


def test_reordering_and_value_formatting_are_not_differences():
    after = base()
    after["components"].reverse()
    after["nets"].reverse()
    for net in after["nets"]:
        net["pins"].reverse()
    after["components"][0]["value"] = "2000 Ω"  # R2, written differently
    after["components"][1]["value"] = "1k"      # R1 shorthand
    assert diff_netlists(base(), after).identical


def test_added_component_and_changed_nets():
    after = base()
    after["components"].append({"id": "C1", "type": "capacitor", "value": "10 nF"})
    after["nets"][1]["pins"].append("C1.a")
    after["nets"][2]["pins"].append("C1.b")
    result = diff_netlists(base(), after)
    assert not result.identical
    (change,) = result.components
    assert (change.reference, change.status, change.before) == ("C1", "added", None)
    assert change.after.type == "capacitor"
    assert dict(change.after.connections) == {"a": "VOUT", "b": "GND"}
    assert [(net.name, net.status, net.pins_added) for net in result.nets] == [
        ("GND", "changed", ("C1.b",)), ("VOUT", "changed", ("C1.a",)),
    ]
    assert '+ component C1 (capacitor) "10 nF": a=VOUT, b=GND' in result.format_text()


def test_removed_component():
    before = base()
    before["components"].append({"id": "C1", "type": "capacitor", "value": "10 nF"})
    before["nets"][1]["pins"].append("C1.a")
    before["nets"][2]["pins"].append("C1.b")
    result = diff_netlists(before, base())
    (change,) = result.components
    assert (change.reference, change.status, change.after) == ("C1", "removed", None)
    assert '- component C1 (capacitor) "10 nF": a=VOUT, b=GND' in result.format_text()
    assert all(net.pins_removed for net in result.nets)


def test_value_and_type_changes():
    after = base()
    after["components"][1]["value"] = "2.2 kΩ"
    after["components"][2].update(type="capacitor", value="10 nF")
    result = diff_netlists(base(), after)
    r1, r2 = result.components
    assert r1.changed_fields == ("value",)
    assert (r1.before.value, r1.after.value) == ("1 kΩ", "2.2 kΩ")
    assert r2.changed_fields == ("type", "value")
    text = result.format_text()
    assert '~ component R1: value "1 kΩ" -> "2.2 kΩ"' in text
    assert "type resistor -> capacitor" in text
    assert result.nets == ()


def test_connection_change_reports_component_and_both_nets():
    after = base()
    after["nets"][1]["pins"].remove("R1.b")
    after["nets"][2]["pins"].append("R1.b")
    result = diff_netlists(base(), after)
    (change,) = result.components
    assert change.changed_fields == ("connections",)
    (connection,) = change.connection_changes
    assert (connection.pin, connection.before, connection.after) == ("b", "VOUT", "GND")
    assert [(net.name, net.pins_added, net.pins_removed) for net in result.nets] == [
        ("GND", ("R1.b",), ()), ("VOUT", (), ("R1.b",)),
    ]
    text = result.format_text()
    assert "~ component R1: connection b: VOUT -> GND" in text
    assert "~ net VOUT: pins -R1.b" in text


def test_renamed_net_is_removed_plus_added_with_connection_changes():
    after = base()
    after["nets"][1]["name"] = "MID"
    result = diff_netlists(base(), after)
    assert [(net.name, net.status) for net in result.nets] == [
        ("MID", "added"), ("VOUT", "removed"),
    ]
    assert [change.reference for change in result.components] == ["R1", "R2"]
    assert "+ net MID: pins R1.b, R2.a" in result.format_text()
    assert "- net VOUT: pins R1.b, R2.a" in result.format_text()


def test_pin_added_then_connected_on_custom_component():
    before = {
        "components": [
            {"id": "U1", "type": "widget", "value": "W1", "pins": ["IN", "OUT"]},
            {"id": "R1", "type": "resistor", "value": "1 kΩ"},
        ],
        "nets": [
            {"name": "A", "pins": ["U1.IN", "R1.a"]},
            {"name": "B", "pins": ["U1.OUT", "R1.b"]},
        ],
    }
    after = copy.deepcopy(before)
    after["components"][0]["pins"] = ["OUT", "IN", "EN"]  # reorder plus new pin
    result = diff_netlists(before, after)
    (change,) = result.components
    assert change.changed_fields == ("pins", "connections")
    assert change.pins_added == ("EN",) and change.pins_removed == ()
    assert "connection EN: (no pin) -> (unconnected)" in result.format_text()

    connected = copy.deepcopy(after)
    connected["nets"][0]["pins"].append("U1.EN")
    result = diff_netlists(after, connected)
    (change,) = result.components
    assert change.changed_fields == ("connections",)
    assert "connection EN: (unconnected) -> A" in result.format_text()


def test_changes_use_natural_reference_order():
    after = base()
    after["components"].extend(
        {"id": ref, "type": "resistor", "value": "1 kΩ"} for ref in ("R10", "R3"))
    after["nets"][2]["pins"].extend(["R10.a", "R10.b", "R3.a", "R3.b"])
    result = diff_netlists(base(), after)
    assert [change.reference for change in result.components] == ["R3", "R10"]


def test_inputs_are_not_mutated_and_may_be_json_or_paths(tmp_path):
    before, after = base(), base()
    after["components"][1]["value"] = "2.2 kΩ"
    snapshot = copy.deepcopy((before, after))
    path = write(tmp_path, "after.json", after)
    result = diff_netlists(json.dumps(before), path)
    assert not result.identical
    assert (before, after) == snapshot


@pytest.mark.parametrize("side", ["before", "after"])
def test_duplicate_or_missing_ids_are_rejected(side):
    broken = base()
    broken["components"].append(dict(broken["components"][1]))
    args = (broken, base()) if side == "before" else (base(), broken)
    with pytest.raises(CircuitError, match=f"Invalid {side} netlist: Duplicate component ID: R1"):
        diff_netlists(*args)
    broken = base()
    del broken["components"][0]["id"]
    args = (broken, base()) if side == "before" else (base(), broken)
    with pytest.raises(CircuitError, match=f"Invalid {side} netlist"):
        diff_netlists(*args)


def test_invalid_api_inputs():
    with pytest.raises(ValueError, match="Invalid before netlist JSON"):
        diff_netlists("{", base())
    with pytest.raises(TypeError, match="for after"):
        diff_netlists(base(), 42)


def test_cli_identical_and_different_exit_codes(tmp_path, capsys):
    before = write(tmp_path, "old.json", base())
    same = write(tmp_path, "same.json", base())
    after_data = base()
    after_data["components"][1]["value"] = "2.2 kΩ"
    after = write(tmp_path, "new.json", after_data)

    assert main(["diff", before, same]) == 0
    assert "No differences" in capsys.readouterr().out
    assert main(["diff", before, after]) == 1
    out = capsys.readouterr().out
    assert '~ component R1: value "1 kΩ" -> "2.2 kΩ"' in out
    assert main(["diff", before, after, "--quiet"]) == 1
    assert capsys.readouterr() == ("", "")


def test_cli_json_output(tmp_path, capsys):
    before = write(tmp_path, "old.json", base())
    after_data = base()
    after_data["components"][1]["value"] = "2.2 kΩ"
    after = write(tmp_path, "new.json", after_data)
    assert main(["diff", before, after, "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True and payload["identical"] is False
    assert payload["schema_version"] == 1
    assert payload["summary"]["total_changes"] == 1
    assert payload["components"][0]["changed_fields"] == ["value"]
    assert main(["diff", before, before, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["identical"] is True


def test_cli_reads_one_side_from_stdin(tmp_path, monkeypatch, capsys):
    before = write(tmp_path, "old.json", base())
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(base())))
    assert main(["diff", before, "-"]) == 0
    assert "No differences" in capsys.readouterr().out
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(base())))
    assert main(["diff", "-", "-"]) == 2
    assert "Only one netlist" in capsys.readouterr().err


def test_cli_input_errors_exit_2(tmp_path, capsys):
    before = write(tmp_path, "old.json", base())
    assert main(["diff", before, str(tmp_path / "missing.json")]) == 2
    err = capsys.readouterr().err
    assert "Error:" in err and "after" in err and "missing.json" in err

    malformed = write(tmp_path, "bad.json", "{")
    assert main(["diff", before, malformed]) == 2
    assert "Invalid JSON in after netlist" in capsys.readouterr().err

    invalid = base()
    invalid["components"].append(dict(invalid["components"][1]))
    invalid_path = write(tmp_path, "invalid.json", invalid)
    assert main(["diff", before, invalid_path, "--json"]) == 2
    captured = capsys.readouterr()
    assert not captured.err
    payload = json.loads(captured.out)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "input_error"
    assert "Invalid after netlist" in payload["error"]["message"]


def test_diff_command_help_is_available(capsys):
    assert main(["help", "diff"]) == 0
    out = capsys.readouterr().out
    assert "--json" in out and "Exit code 0" in out
