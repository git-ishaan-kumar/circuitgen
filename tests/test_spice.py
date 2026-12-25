"""Offline deck checks and independent, development-only ngspice comparisons."""
from copy import deepcopy
from decimal import Decimal
import json
import math
import shutil
import subprocess
import sys
from unittest.mock import patch

import pytest

from circuitgen import SpiceModel
from circuitgen.cli import main
from circuitgen._exports import ExportError, ImageOptions, SpiceOptions, encode_netlist, export_netlist
from circuitgen._netlist_json import load_netlist


@pytest.fixture
def loop():
    return load_netlist("examples/layout_optimization.json")


@pytest.fixture
def rc():
    return load_netlist("examples/rc_low_pass.json")


def deck(data, reference="C", phases=None):
    return encode_netlist(data, output_format="spice",
                          spice=SpiceOptions(reference, {} if phases is None else phases))


def test_dc_file_offline_without_rendering(loop, tmp_path):
    original = deepcopy(loop)
    path = tmp_path / "two-sources.CIR"
    with (patch("circuitgen._exports.make_svg_from_netlist", side_effect=AssertionError("drawing")),
          patch("circuitgen.ai._post_json", side_effect=AssertionError("network")),
          patch("subprocess.run", side_effect=AssertionError("simulator"))):
        result = export_netlist(loop, output=path, spice=SpiceOptions("C"))
    assert loop == original
    assert result.net_map == {"A": "1", "B": "2", "C": "0"}
    assert result.device_map == {"V1": "V1", "V2": "V2", "R1": "R1"}
    assert result.diagnostics == ()
    assert path.read_bytes() == b"CircuitGen\nR1 1 2 1E+3\nV1 1 0 DC 9E+0\nV2 2 0 DC 3E+0\n.end\n"
    assert path.read_bytes() == result.content.encode()


def test_case_collisions_polarity_and_input_order(loop):
    loop["components"][1]["id"] = "v1"
    for net in loop["nets"]:
        net["pins"] = [ref.replace("V2.", "v1.") for ref in reversed(net["pins"])]
    loop["nets"][0]["name"] = "GND"
    loop["nets"][1]["name"] = "gnd"
    result = deck(loop)
    assert result.net_map == {"C": "0", "GND": "1", "gnd": "2"}
    assert result.device_map["V1"] == "V1"
    assert result.device_map["v1"] == "V2"
    assert "V2 2 0 DC 3E+0" in result.content
    assert "gnd" not in result.content.lower()
    loop["components"].reverse()
    loop["nets"].reverse()
    assert deck(loop) == result
    with pytest.raises(ExportError, match="reference_net"):
        deck(loop, None)


@pytest.mark.parametrize("value, expected", [
    ("1m", "1e-3"), ("1M", "1e6"), ("1Meg", "1e6"), ("1MEGΩ", "1e6"),
    ("4k7", "4700"), ("2R2", "2.2"), ("1M5", "1.5e6"), ("1m5", ".0015"),
    ("3.3 kΩ", "3300"), ("22 ohms", "22"), ("1e3", "1000"),
    ("1.234567890123456789 Ω", "1.234567890123456789"),
])
def test_resistance_scaling(loop, value, expected):
    loop["components"][2]["value"] = value
    assert Decimal(deck(loop).content.splitlines()[1].split()[-1]) == Decimal(expected)


@pytest.mark.parametrize("value", [
    "", "0", "-1", "1 A", "3V", "1k 2", "1f", "1 00Ω", "1k ±5%", "10k/1W", "NaN", "inf",
    "1e999", "1e-999", "{x}", "1k .include x", ".control", "1;quit", "1.0$command", "@file",
])
def test_bad_value_cannot_overwrite(loop, value, tmp_path):
    loop["components"][2]["value"] = value
    path = tmp_path / "test.cir"
    path.write_bytes(b"original")
    with pytest.raises(ExportError) as exc:
        export_netlist(loop, output=path, spice=SpiceOptions("C"), overwrite=True)
    assert exc.value.diagnostic.component == "R1"
    assert exc.value.diagnostic.field == "value"
    assert exc.value.diagnostic.code == ("invalid_value" if value else "missing_field")
    assert path.read_bytes() == b"original"


def test_explicit_farad_and_femtofarad(rc):
    for label, expected in [("1 F", "1E+0"), ("1 fF", "1E-15")]:
        rc["components"][2]["value"] = label
        assert f"C1 2 0 {expected}" in deck(rc, "RETURN", {"V1": 0}).content


def test_inductor_and_signed_dc(loop):
    loop["components"][2].update(type="inductor", value="47 µH")
    loop["components"][1]["value"] = "-500 mV"
    result = deck(loop)
    assert result.device_map["R1"] == "L1"
    assert "L1 1 2 4.7E-5" in result.content
    assert "V2 2 0 DC -5.00E-1" in result.content


def test_ac_requires_explicit_phase_and_magnitude(rc):
    with pytest.raises(ExportError) as exc:
        deck(rc, "RETURN")
    assert exc.value.diagnostic.field == "ac_phase_degrees"
    text = deck(rc, "RETURN", {"V1": -90}).content
    assert "V1 1 0 DC 0 AC 1E+0 -90" in text
    assert "C1 2 0 1.00E-7" in text
    for value in ("12VAC", "50 Hz", "0 V", "sin(1 2 3)", "1VDC"):
        rc["components"][0]["value"] = value
        with pytest.raises(ExportError) as exc:
            deck(rc, "RETURN", {"V1": 0})
        assert exc.value.diagnostic.code == "invalid_value"


@pytest.mark.parametrize("phases", [{"V1": True}, {"V1": float("nan")}, {"V1": float("inf")},
                                    {"V1": "0 .include x"}, {"C1": 0}, {"unknown": 0}])
def test_invalid_phase_options(rc, phases):
    with pytest.raises(ExportError) as exc:
        deck(rc, "RETURN", phases)
    assert exc.value.diagnostic.code == "invalid_option"


def test_all_bridge_connections_are_traceable():
    data = load_netlist("examples/wheatstone.json")
    result = deck(data, "BOTTOM")
    lines = {row[0]: row[1:3] for row in map(str.split, result.content.splitlines()[1:-1])}
    assert len(lines) == len(data["components"])
    nets = {ref: row["name"] for row in data["nets"] for ref in row["pins"]}
    for part in data["components"]:
        cid = part["id"]
        pins = ("p", "n") if part["type"] == "battery" else ("a", "b")
        expected = [result.net_map[nets[f"{cid}.{pin}"]] for pin in pins]
        assert lines[result.device_map[cid]] == expected


def test_ground_markers_and_reference_conflicts(loop):
    with pytest.raises(ExportError, match="existing reference"):
        deck(loop, "NOPE")
    loop["components"].append({"id": "G1", "type": "ground", "value": "", "pins": ["ref"]})
    with pytest.raises(ExportError, match="connected pin"):
        deck(loop, None)
    loop["nets"][2]["pins"].append("G1.ref")
    assert deck(loop, None) == deck(loop, "C")
    assert deck(loop, None).net_map["C"] == "0"
    with pytest.raises(ExportError, match="conflicts"):
        deck(loop, "B")
    loop["components"].append({"id": "G2", "type": "ground", "value": ""})
    loop["nets"][0]["pins"].append("G2.gnd")
    with pytest.raises(ExportError, match="conflicts"):
        deck(loop, None)


def test_rejects_open_pins_and_shorts(loop):
    loop["nets"][0]["pins"].remove("R1.a")
    with pytest.raises(ExportError) as exc:
        deck(loop)
    assert exc.value.diagnostic.pin == "a"
    loop["nets"][1]["pins"].append("R1.a")
    with pytest.raises(ExportError, match="Both pins"):
        deck(loop)


def test_dc_path_warnings(loop):
    loop["components"].append({"id": "C1", "type": "capacitor", "value": "22nF"})
    loop["nets"][0]["pins"].append("C1.a")
    loop["nets"].append({"name": "FLOAT", "pins": ["C1.b"]})
    result = deck(loop)
    assert {(d.code, d.net) for d in result.diagnostics} == {
        ("floating_net", "FLOAT"), ("dangling_net", "FLOAT"),
    }


@pytest.mark.parametrize("kind, code", [
    ("led", "missing_model"), ("diode", "missing_model"), ("switch", "unsupported_component"),
    ("custom", "unsupported_component"),
])
def test_unsupported_parts_never_omitted(loop, kind, code):
    loop["components"][2].update(type=kind, pins=["a", "b"], value=".include example")
    with pytest.raises(ExportError) as exc:
        deck(loop)
    assert exc.value.diagnostic.code == code
    assert exc.value.diagnostic.component == "R1"


def test_option_isolation_and_validation(loop):
    with pytest.raises(ExportError, match="Image options"):
        encode_netlist(loop, output_format="spice", image=ImageOptions())
    with pytest.raises(ExportError, match="SpiceOptions"):
        encode_netlist(loop, output_format="json", spice=SpiceOptions("C"))
    loop["nets"][0]["pins"].append("R1.bad")
    with pytest.raises(ExportError) as exc:
        deck(loop, None)
    assert exc.value.diagnostic.code == "invalid_netlist"


def _find_ngspice():
    # Windows distributions can ship a GUI and a separate console executable.
    if sys.platform == "win32":
        console = shutil.which("ngspice_con.exe")
        if console:
            return console
    return shutil.which("ngspice")


@pytest.mark.parametrize("platform, console, expected", [
    ("win32", "ngspice_con.exe", "ngspice_con.exe"),
    ("win32", None, "ngspice"),
    ("linux", "ngspice_con.exe", "ngspice"),
    ("darwin", "ngspice_con.exe", "ngspice"),
])
def test_ngspice_executable_preference(platform, console, expected):
    binaries = {"ngspice_con.exe": console, "ngspice": "ngspice"}
    with patch.object(sys, "platform", platform), patch.object(shutil, "which", binaries.get):
        assert _find_ngspice() == expected


def _simulate(tmp_path, result, analysis):
    binary = _find_ngspice()
    if not binary:
        pytest.skip("Install ngspice to run independent deck checks")
    # Only trusted test fixtures get analysis commands. Never run customer netlists.
    path = tmp_path / "fixture.cir"
    path.write_text(result.content.removesuffix(".end\n") + analysis + "\n.end\n", encoding="ascii")
    run = subprocess.run([binary, "-n", "-b", path.name], cwd=tmp_path, timeout=15,
                         capture_output=True, text=True, check=False)
    log = run.stdout + run.stderr
    assert run.returncode == 0 and "error" not in log.lower(), log
    rows = [line.split()[1:] for line in run.stdout.splitlines() if line.split()[:1] == ["0"]]
    assert len(rows) == 1, log
    return [float(value) for value in rows[0]]


def test_ngspice_dc_operating_point(loop, tmp_path):
    values = _simulate(tmp_path, deck(loop), ".op\n.print op v(1) v(2) i(V1)")
    assert values == pytest.approx([9, 3, -0.006])


def test_ngspice_ac_cutoff(rc, tmp_path):
    frequency = 1 / (2 * math.pi * 1600 * 100e-9)
    result = deck(rc, "RETURN", {"V1": 0})
    values = _simulate(tmp_path, result, f".ac lin 1 {frequency} {frequency}\n.print ac vm(2)")
    assert values == pytest.approx([frequency, math.sqrt(0.5)], rel=1e-5)


def _current_loop(value="2 mA"):
    return {
        "components": [{"id": "I1", "type": "current_source", "value": value},
                       {"id": "R1", "type": "resistor", "value": "1 kΩ"}],
        "nets": [{"name": "GND", "pins": ["I1.p", "R1.b"]},
                 {"name": "OUT", "pins": ["I1.n", "R1.a"]}],
    }


@pytest.mark.parametrize("value,expected", [("2 mA", 2), ("-2 mA", -2), ("0 A", 0)])
def test_ngspice_ideal_current_source(tmp_path, value, expected):
    result = deck(_current_loop(value), "GND")
    assert result.device_map["I1"] == "I1"
    assert result.diagnostics == ()
    assert _simulate(tmp_path, result, ".op\n.print op v(1)") == pytest.approx([expected])


def test_invalid_current_units():
    with pytest.raises(ExportError, match="expected A"):
        deck(_current_loop("2 mV"), "GND")


def _custom_load():
    data = _current_loop()
    data["components"][1] = {"id": "R1", "type": "custom_load", "value": "test load",
                             "pins": ["a", "b"]}
    return data


def test_subcircuit_binding_and_ngspice(tmp_path):
    (tmp_path / "test models.lib").write_text(
        ".subckt TESTLOAD return input\nR1 input return 2k\n.ends TESTLOAD\n", encoding="ascii")
    binding = SpiceModel("TESTLOAD", ("b", "a"))
    data = _custom_load()
    original = deepcopy(data)
    result = encode_netlist(data, output_format="spice",
                            spice=SpiceOptions("GND", models={"R1": binding}, libraries=("test models.lib",)))
    assert data == original
    assert result.device_map["R1"] == "X1"
    assert '.include "test models.lib"\n' in result.content
    assert "X1 0 1 TESTLOAD\n" in result.content
    assert _simulate(tmp_path, result, ".op\n.print op v(1)") == pytest.approx([4])


def test_bjt_model_binding_and_ngspice(tmp_path):
    (tmp_path / "bjt.lib").write_text(".model QTEST NPN(IS=1e-15 BF=100)\n", encoding="ascii")
    data = {
        "components": [
            {"id": "V1", "type": "dc_source", "value": "5 V"},
            {"id": "V2", "type": "dc_source", "value": "0.7 V"},
            {"id": "R1", "type": "resistor", "value": "1 kΩ"},
            {"id": "Q1", "type": "npn", "value": "NPN"},
        ],
        "nets": [
            {"name": "GND", "pins": ["V1.n", "V2.n", "Q1.E"]},
            {"name": "SUPPLY", "pins": ["V1.p", "R1.a"]},
            {"name": "BASE", "pins": ["V2.p", "Q1.B"]},
            {"name": "COLLECTOR", "pins": ["Q1.C", "R1.b"]},
        ],
    }
    result = encode_netlist(data, output_format="spice", spice=SpiceOptions(
        "GND", models={"Q1": SpiceModel("QTEST", ("C", "B", "E"), "Q")}, libraries=("bjt.lib",)))
    assert "Q1 2 1 0 QTEST\n" in result.content
    [collector] = _simulate(tmp_path, result, ".op\n.print op v(2)")
    assert 4.0 < collector < 4.8


@pytest.mark.parametrize(("binding", "libraries"), [
    (SpiceModel("LOAD", ("a", "b")), ()),
    (SpiceModel("LOAD", ("a", "b")), ('models.lib"\n.end',)),
    (SpiceModel("LOAD\n.end", ("a", "b")), ("models.lib",)),
    (SpiceModel("LOAD", ("a", "unknown")), ("models.lib",)),
    (SpiceModel("LOAD", ("a",), "D"), ("models.lib",)),
])
def test_invalid_bindings_leave_output_untouched(tmp_path, binding, libraries):
    output = tmp_path / "model.cir"
    output.write_bytes(b"previous output")
    with pytest.raises(ExportError) as error:
        export_netlist(_custom_load(), output=output, overwrite=True, spice=SpiceOptions(
            "GND", models={"R1": binding}, libraries=libraries))
    assert error.value.diagnostic.code == "invalid_option"
    assert output.read_bytes() == b"previous output"


def test_cli_spice_model_file(tmp_path):
    input_path = tmp_path / "source.json"
    input_path.write_text(json.dumps(_custom_load()), encoding="utf-8")
    binding_path = tmp_path / "models.json"
    binding_path.write_text(json.dumps({
        "libraries": ["models.lib"], "models": {"R1": {"name": "TESTLOAD", "pins": ["b", "a"]}},
    }), encoding="utf-8")
    output = tmp_path / "output.cir"
    args = ["export", str(input_path), "-o", str(output), "--reference-net", "GND",
            "--spice-models", str(binding_path)]
    assert main(args) == 0
    assert "X1 0 1 TESTLOAD" in output.read_text(encoding="ascii")
    binding_path.write_text('{"libraries":[],"libraries":[],"models":{}}', encoding="utf-8")
    assert main([*args, "--force"]) == 1
    assert "X1 0 1 TESTLOAD" in output.read_text(encoding="ascii")
