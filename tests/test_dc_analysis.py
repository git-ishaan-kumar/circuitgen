"""DC operating-point (MNA) tests with hand-computed expected values."""
from copy import deepcopy
from io import StringIO
import json

import pytest

from circuitgen import (
    DcAnalysisError, DcComponentCurrent, DcOperatingPointResult,
    dc_operating_point, load_netlist,
)
from circuitgen.cli import main


def netlist(components, nets):
    return {
        "components": [{"id": cid, "type": kind, "value": value}
                       for cid, kind, value in components],
        "nets": [{"name": name, "pins": pins} for name, pins in nets],
    }


def divider():
    return load_netlist("examples/voltage_divider.json")


def currents(result):
    return {entry.reference: entry.current for entry in result.component_currents}


def test_voltage_divider():
    # 9 V across 2 kΩ + 1 kΩ: 3 mA, VOUT = 9 * 1/3 = 3 V.
    result = dc_operating_point(divider(), reference_net="GND")
    assert isinstance(result, DcOperatingPointResult)
    assert result.reference_net == "GND"
    assert result.node_voltages == pytest.approx(
        {"VIN": 9.0, "VOUT": 3.0, "GND": 0.0})
    # Source current flows p -> n through the source, so supplying is negative.
    assert result.branch_currents == pytest.approx({"V1": -0.003})
    assert currents(result) == pytest.approx(
        {"V1": -0.003, "R1": 0.003, "R2": 0.003})
    assert result.component_currents[0] == DcComponentCurrent(
        "V1", "battery", pytest.approx(-0.003))
    assert result.as_dict()["node_voltages"]["VOUT"] == pytest.approx(3.0)
    text = result.format_text()
    assert "VOUT  3 V" in text
    assert "-3 mA" in text


def test_series_resistors():
    # 12 V across 1k + 2k + 3k = 6 kΩ: 2 mA; drops of 2 V, 4 V, 6 V.
    data = netlist(
        [("V1", "dc_source", "12 V"), ("R1", "resistor", "1 kΩ"),
         ("R2", "resistor", "2 kΩ"), ("R3", "resistor", "3 kΩ")],
        [("VIN", ["V1.p", "R1.a"]), ("A", ["R1.b", "R2.a"]),
         ("B", ["R2.b", "R3.a"]), ("GND", ["R3.b", "V1.n"])])
    result = dc_operating_point(data, reference_net="GND")
    assert result.node_voltages == pytest.approx(
        {"VIN": 12.0, "A": 10.0, "B": 6.0, "GND": 0.0})
    assert currents(result) == pytest.approx(
        {"V1": -0.002, "R1": 0.002, "R2": 0.002, "R3": 0.002})


def test_parallel_resistors():
    # 5 V across 1 kΩ (5 mA) in parallel with 500 Ω (10 mA).
    data = netlist(
        [("V1", "battery", "5 V"), ("R1", "resistor", "1 kΩ"),
         ("R2", "resistor", "500 Ω")],
        [("VIN", ["V1.p", "R1.a", "R2.a"]),
         ("GND", ["V1.n", "R1.b", "R2.b"])])
    result = dc_operating_point(data, reference_net="GND")
    assert result.node_voltages["VIN"] == pytest.approx(5.0)
    assert currents(result) == pytest.approx(
        {"V1": -0.015, "R1": 0.005, "R2": 0.010})


def test_current_source_into_resistor():
    # SPICE convention: source current flows p -> n through the source,
    # here GND -> OUT, then through the 1 kΩ load back to GND: OUT = 2 V.
    data = netlist(
        [("I1", "current_source", "2 mA"), ("R1", "resistor", "1 kΩ")],
        [("GND", ["I1.p", "R1.b"]), ("OUT", ["I1.n", "R1.a"])])
    result = dc_operating_point(data, reference_net="GND")
    assert result.node_voltages["OUT"] == pytest.approx(2.0)
    assert currents(result) == pytest.approx({"I1": 0.002, "R1": 0.002})
    assert result.branch_currents == {}


def test_current_source_into_parallel_load():
    # 10 mA into 1 kΩ || 1 kΩ = 500 Ω: OUT = 5 V, 5 mA per resistor.
    data = netlist(
        [("I1", "current_source", "10 mA"), ("R1", "resistor", "1 kΩ"),
         ("R2", "resistor", "1 kΩ")],
        [("GND", ["I1.p", "R1.b", "R2.b"]),
         ("OUT", ["I1.n", "R1.a", "R2.a"])])
    result = dc_operating_point(data, reference_net="GND")
    assert result.node_voltages["OUT"] == pytest.approx(5.0)
    assert currents(result) == pytest.approx(
        {"I1": 0.010, "R1": 0.005, "R2": 0.005})


def test_unbalanced_bridge():
    # 10 V bridge, 1 kΩ arms except R4 = 3 kΩ, 1 kΩ bridge resistor R5.
    # Nodal equations (mA, kΩ): 3L - R = 10 and -L + 7R/3 = 10,
    # giving L = 50/9 V and R = 20/3 V; R5 carries (L - R)/1k = -10/9 mA.
    data = netlist(
        [("V1", "battery", "10 V"), ("R1", "resistor", "1 kΩ"),
         ("R2", "resistor", "1 kΩ"), ("R3", "resistor", "1 kΩ"),
         ("R4", "resistor", "3 kΩ"), ("R5", "resistor", "1 kΩ")],
        [("VIN", ["V1.p", "R1.a", "R3.a"]),
         ("LEFT", ["R1.b", "R2.a", "R5.a"]),
         ("RIGHT", ["R3.b", "R4.a", "R5.b"]),
         ("GND", ["V1.n", "R2.b", "R4.b"])])
    result = dc_operating_point(data, reference_net="GND")
    assert result.node_voltages["LEFT"] == pytest.approx(50 / 9)
    assert result.node_voltages["RIGHT"] == pytest.approx(20 / 3)
    assert currents(result)["R5"] == pytest.approx(-10 / 9000)


def test_two_voltage_sources():
    # OUT joins 10 V and 5 V through 1 kΩ each, with 1 kΩ to ground:
    # (OUT-10) + (OUT-5) + OUT = 0, so OUT = 5 V and R2 carries nothing.
    data = netlist(
        [("V1", "dc_source", "10 V"), ("V2", "dc_source", "5 V"),
         ("R1", "resistor", "1 kΩ"), ("R2", "resistor", "1 kΩ"),
         ("R3", "resistor", "1 kΩ")],
        [("VIN1", ["V1.p", "R1.a"]), ("VIN2", ["V2.p", "R2.a"]),
         ("OUT", ["R1.b", "R2.b", "R3.a"]),
         ("GND", ["V1.n", "V2.n", "R3.b"])])
    result = dc_operating_point(data, reference_net="GND")
    assert result.node_voltages["OUT"] == pytest.approx(5.0)
    assert result.branch_currents == pytest.approx({"V1": -0.005, "V2": 0.0})
    assert currents(result)["R3"] == pytest.approx(0.005)


def test_capacitor_is_open_and_inductor_is_short():
    # Capacitor branch carries no DC current; the divider still sets MID.
    data = netlist(
        [("V1", "battery", "5 V"), ("R1", "resistor", "1 kΩ"),
         ("R2", "resistor", "1 kΩ"), ("C1", "capacitor", "100 nF")],
        [("VIN", ["V1.p", "R1.a"]), ("MID", ["R1.b", "R2.a", "C1.a"]),
         ("GND", ["V1.n", "R2.b", "C1.b"])])
    result = dc_operating_point(data, reference_net="GND")
    assert result.node_voltages["MID"] == pytest.approx(2.5)
    assert currents(result)["C1"] == 0.0

    # Inductor is a short: 10 V across 1 kΩ + 1 kΩ, 5 mA through L1.
    data = netlist(
        [("V1", "battery", "10 V"), ("R1", "resistor", "1 kΩ"),
         ("L1", "inductor", "10 mH"), ("R2", "resistor", "1 kΩ")],
        [("VIN", ["V1.p", "R1.a"]), ("A", ["R1.b", "L1.a"]),
         ("B", ["L1.b", "R2.a"]), ("GND", ["V1.n", "R2.b"])])
    result = dc_operating_point(data, reference_net="GND")
    assert result.node_voltages["A"] == pytest.approx(5.0)
    assert result.node_voltages["B"] == pytest.approx(5.0)
    assert result.branch_currents == pytest.approx(
        {"V1": -0.005, "L1": 0.005})


def test_ground_component_sets_reference():
    data = divider()
    data["components"].append({"id": "G1", "type": "ground", "value": ""})
    data["nets"][2]["pins"].append("G1.gnd")
    result = dc_operating_point(data)
    assert result.reference_net == "GND"
    assert result.node_voltages["VOUT"] == pytest.approx(3.0)
    # An explicit reference that agrees is fine; one that conflicts is not.
    assert dc_operating_point(data, reference_net="GND").reference_net == "GND"
    with pytest.raises(DcAnalysisError) as caught:
        dc_operating_point(data, reference_net="VIN")
    assert caught.value.code == "conflicting_reference"


def test_value_formats_and_input_not_mutated():
    # RKM notation and bare numbers use the component's base unit.
    data = netlist(
        [("V1", "battery", "9V"), ("R1", "resistor", "4k7"),
         ("R2", "resistor", "4700")],
        [("VIN", ["V1.p", "R1.a"]), ("VOUT", ["R1.b", "R2.a"]),
         ("GND", ["R2.b", "V1.n"])])
    original = deepcopy(data)
    result = dc_operating_point(data, reference_net="GND")
    assert result.node_voltages["VOUT"] == pytest.approx(4.5)
    assert data == original


def test_no_ground_reference():
    with pytest.raises(DcAnalysisError) as caught:
        dc_operating_point(divider())
    assert caught.value.code == "no_reference"
    assert "ground" in str(caught.value)


def test_unknown_reference_net():
    with pytest.raises(DcAnalysisError) as caught:
        dc_operating_point(divider(), reference_net="NOPE")
    assert caught.value.code == "invalid_reference"


def test_floating_nets():
    # A capacitor-coupled node has no DC path to the reference.
    data = netlist(
        [("V1", "battery", "5 V"), ("R1", "resistor", "1 kΩ"),
         ("R2", "resistor", "1 kΩ"), ("C1", "capacitor", "100 nF")],
        [("VIN", ["V1.p", "R1.a"]), ("MID", ["R1.b", "R2.a", "C1.a"]),
         ("GND", ["V1.n", "R2.b"]), ("ISO", ["C1.b"])])
    with pytest.raises(DcAnalysisError) as caught:
        dc_operating_point(data, reference_net="GND")
    assert caught.value.code == "floating_net"
    assert "ISO" in str(caught.value)

    # A wholly disconnected subcircuit is floating too.
    data = divider()
    data["components"].append(
        {"id": "R9", "type": "resistor", "value": "1 kΩ"})
    data["nets"] += [{"name": "X", "pins": ["R9.a"]},
                     {"name": "Y", "pins": ["R9.b"]}]
    with pytest.raises(DcAnalysisError) as caught:
        dc_operating_point(data, reference_net="GND")
    assert caught.value.code == "floating_net"
    assert "X" in str(caught.value) and "Y" in str(caught.value)


def test_singular_parallel_voltage_sources():
    for second in ("5 V", "9 V"):  # unequal: inconsistent; equal: undetermined
        data = netlist(
            [("V1", "battery", "9 V"), ("V2", "dc_source", second),
             ("R1", "resistor", "1 kΩ")],
            [("VIN", ["V1.p", "V2.p", "R1.a"]),
             ("GND", ["V1.n", "V2.n", "R1.b"])])
        with pytest.raises(DcAnalysisError) as caught:
            dc_operating_point(data, reference_net="GND")
        assert caught.value.code == "singular_matrix"


def test_singular_voltage_source_loop():
    # 4 V + 5 V = 9 V is consistent, but branch currents are undetermined.
    data = netlist(
        [("V1", "battery", "9 V"), ("V2", "dc_source", "4 V"),
         ("V3", "dc_source", "5 V"), ("R1", "resistor", "1 kΩ")],
        [("VIN", ["V1.p", "V2.p", "R1.a"]), ("MID", ["V2.n", "V3.p"]),
         ("GND", ["V1.n", "V3.n", "R1.b"])])
    with pytest.raises(DcAnalysisError) as caught:
        dc_operating_point(data, reference_net="GND")
    assert caught.value.code == "singular_matrix"


def test_unsupported_components_are_listed():
    data = netlist(
        [("V1", "battery", "9 V"), ("R1", "resistor", "330 Ω"),
         ("D1", "led", "red"), ("Q1", "npn", "2N2222"),
         ("V2", "ac_source", "5 V")],
        [("VIN", ["V1.p", "R1.a", "V2.p"]), ("MID", ["R1.b", "D1.a", "Q1.C"]),
         ("GND", ["V1.n", "D1.b", "Q1.E", "V2.n"]), ("BASE", ["Q1.B"])])
    with pytest.raises(DcAnalysisError) as caught:
        dc_operating_point(data, reference_net="GND")
    assert caught.value.code == "unsupported_component"
    message = str(caught.value)
    assert "D1 (led)" in message and "Q1 (npn)" in message
    assert "V2 (ac_source)" in message


@pytest.mark.parametrize("value,code", [
    ("", "missing_value"),
    ("red", "invalid_value"),
    ("5 V", "invalid_value"),
    ("0 Ω", "invalid_value"),
    ("-1 kΩ", "invalid_value"),
])
def test_bad_resistor_values(value, code):
    data = divider()
    data["components"][1]["value"] = value
    with pytest.raises(DcAnalysisError) as caught:
        dc_operating_point(data, reference_net="GND")
    assert caught.value.code == code
    assert "R1" in str(caught.value)


def test_unconnected_terminal():
    data = divider()
    data["nets"] = data["nets"][:2]  # R2.b and V1.n now unconnected
    with pytest.raises(DcAnalysisError) as caught:
        dc_operating_point(data, reference_net="VIN")
    assert caught.value.code == "unconnected_terminal"
    assert "R2.b" in str(caught.value)


def test_cli_table_and_json(capsys):
    assert main(["dc", "examples/voltage_divider.json",
                 "--reference-net", "GND"]) == 0
    out, err = capsys.readouterr()
    assert not err
    assert "DC operating point (reference: GND)" in out
    assert "VOUT  3 V" in out
    assert "-3 mA" in out

    assert main(["dc", "examples/voltage_divider.json",
                 "--reference-net", "GND", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["reference_net"] == "GND"
    assert payload["node_voltages"]["VOUT"] == pytest.approx(3.0)
    assert payload["branch_currents"]["V1"] == pytest.approx(-0.003)


def test_cli_stdin_and_errors(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", StringIO(json.dumps(divider())))
    assert main(["dc", "--stdin", "--reference-net", "GND", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    # No ground component and no --reference-net: clear stderr, exit 1.
    assert main(["dc", "examples/voltage_divider.json"]) == 1
    out, err = capsys.readouterr()
    assert not out
    assert "No ground reference" in err

    assert main(["dc", "examples/voltage_divider.json", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "no_reference"


def test_cli_help(capsys):
    assert main(["help", "dc"]) == 0
    assert "--reference-net" in capsys.readouterr().out
