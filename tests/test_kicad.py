"""Native KiCad export contracts and optional independent KiCad CLI checks."""
from copy import deepcopy
from dataclasses import replace
import os
import re
import shutil
import subprocess
from unittest.mock import patch
import xml.etree.ElementTree as ET

import pytest

from circuitgen import _kicad
from circuitgen._exports import ExportError, ImageOptions, encode_netlist, export_netlist
from circuitgen._netlist_json import load_netlist
from circuitgen.engine import validate_model
from circuitgen.routing import _crossover_map
from circuitgen.symbols import pin_positions


def _encode(data):
    return encode_netlist(data, output_format="kicad")


def _crossing():
    # K3,3 cannot be drawn without a crossing. Each edge is a resistor.
    return {
        "components": [{"id": f"R{i}{j}", "type": "resistor", "value": "1k"}
                       for i in range(3) for j in range(3)],
        "nets": [{"name": f"A{i}", "pins": [f"R{i}{j}.a" for j in range(3)]}
                 for i in range(3)] +
                [{"name": f"B{j}", "pins": [f"R{i}{j}.b" for i in range(3)]}
                 for j in range(3)],
    }


def _parallel():
    return {
        "components": [{"id": cid, "type": kind, "value": "1"}
                       for cid, kind in (("L1", "inductor"), ("R1", "resistor"),
                                         ("r1", "resistor"), ("load", "resistor"))],
        "nets": [{"name": pin.upper(), "pins": [f"{cid}.{pin}" for cid in ("L1", "R1", "r1", "load")]}
                 for pin in "ab"],
    }


def test_native_file_and_stable_ids(tmp_path):
    data = load_netlist("examples/led.json")
    original = deepcopy(data)
    path = tmp_path / "editable.kicad_sch"
    with (patch("circuitgen._exports.make_svg_from_netlist", side_effect=AssertionError),
          patch("subprocess.run", side_effect=AssertionError)):
        result = export_netlist(data, output=path)
    assert data == original
    assert result.content == _encode(data).content
    assert result.content.encode() == path.read_bytes()
    assert result.output_format == "kicad"
    text = result.content
    assert text.startswith("(kicad_sch (version 20250114)")
    assert text.count("(lib_id ") == text.count("(instances ") == 3
    assert text.count("(wire ") == text.count("(label ") == 3
    assert "(image " not in text
    ids = re.findall(r'\(uuid "([a-f0-9-]{36})"\)', text)
    assert len(ids) == len(set(ids)) == 16
    assert text.count(f'(path "/{ids[0]}"') == 3
    with pytest.raises(ExportError, match="Image options"):
        encode_netlist(data, output_format="kicad", image=ImageOptions())


def test_preserve_values_and_escape_text():
    data = load_netlist("examples/led.json")
    before = _encode(data).content
    data["components"][2]["value"] = 'red "A" \\ Ω'
    after = _encode(data).content
    assert r'(property "Value" "red \"A\" \\ Ω"' in after
    assert re.findall(r'\(uuid "[^"]+"', before) == re.findall(r'\(uuid "[^"]+"', after)


def test_remapping_and_parallel_connections():
    result = _encode(_parallel())
    assert result.device_map == {"L1": "L1", "R1": "R1", "r1": "R2", "load": "R3"}
    assert '(property "CircuitGen_ID" "load"' in result.content
    assert "(junction " in result.content
    assert result.net_map == {"A": "A", "B": "B"}


def test_junction_splits_only_its_own_trunk():
    trunk = (((0, 1), (6, 1)),)
    assert list(_kicad._segments(trunk, [(2, 1), (5, 1)])) == [
        ((0, 1), (2, 1)), ((2, 1), (5, 1)), ((5, 1), (6, 1))]
    assert list(_kicad._segments((((3, 0), (3, 2)),), ())) == [((3, 0), (3, 2))]


def test_branch_wires_end_at_native_junctions_on_grid():
    text = _encode(load_netlist("examples/wheatstone.json")).content
    junctions = re.findall(r'\(junction \(at ([\d.]+ [\d.]+)\)', text)
    endpoints = re.findall(r'\(xy ([\d.]+ [\d.]+)\)', text.split("(wire ", 1)[1])
    assert len(junctions) == 4
    assert sorted(endpoints.count(j) for j in junctions) == [2, 2, 3, 3]
    for point in endpoints:
        for coordinate in point.split():
            units = float(coordinate) / 1.27
            assert units == pytest.approx(round(units))


def test_validation_and_unsupported_parts_preserve_destination(tmp_path):
    data = load_netlist("examples/led.json")
    path = tmp_path / "existing.kicad_sch"
    path.write_bytes(b"previous project")
    data["components"][2].update(type="custom", pins=["a", "b"])
    with pytest.raises(ExportError) as error:
        export_netlist(data, output=path, overwrite=True)
    assert error.value.diagnostic.code == "unsupported_component"
    assert error.value.diagnostic.component == "D1"
    data["nets"][0]["pins"].append("R1.bad")
    with pytest.raises(ExportError) as error:
        export_netlist(data, output=path, overwrite=True)
    assert error.value.diagnostic.code == "invalid_netlist"
    assert path.read_bytes() == b"previous project"


@pytest.fixture
def cli(tmp_path):
    binary = shutil.which("kicad-cli")
    if not binary:
        pytest.skip("Install KiCad 10 and add kicad-cli to PATH for independent checks")
    env = os.environ.copy()
    for key in ("KICAD_CONFIG_HOME", "KICAD_DOCUMENTS_HOME", "KICAD_CACHE_HOME"):
        directory = tmp_path / key
        directory.mkdir()
        env[key] = str(directory)

    def run(*args):
        result = subprocess.run([binary, "sch", *args, "test.kicad_sch"], cwd=tmp_path,
                                capture_output=True, env=env, timeout=60)
        assert result.returncode == 0, result.stdout + result.stderr

    return run


def _compare_xml(cli, tmp_path, data, *, edit=False):
    path = tmp_path / "test.kicad_sch"
    result = export_netlist(data, output=path)
    if edit:
        # Make an independent native field edit, then have KiCad read and
        # rewrite the sheet before comparing all values and terminal groups.
        data = deepcopy(data)
        assert data["components"][0]["value"] == "5 V"
        data["components"][0]["value"] = "6 V"
        path.write_text(result.content.replace('(property "Value" "5 V"', '(property "Value" "6 V"'),
                        encoding="utf-8")
        cli("upgrade", "--force")
        saved = path.read_text(encoding="utf-8")
        assert '(generator "eeschema")' in saved
        assert '(property "CircuitGen_ID" "RB"' in saved
        assert "(wire" in saved and "(junction" in saved
    cli("export", "netlist", "--format", "kicadxml", "-o", "test.xml")
    xml = ET.parse(tmp_path / "test.xml")
    components = {c["id"]: c for c in data["components"]}
    assert {c.attrib["ref"]: c.findtext("value") for c in xml.findall("./components/comp")} == {
        result.device_map[cid]: c["value"] for cid, c in components.items()}
    # Independent expected numbering, including reversed diode polarity.
    def terminal(ref):
        cid, pin = ref.split(".")
        kind = components[cid]["type"]
        order = {"battery": "pn", "ac_source": "pn", "dc_source": "pn",
                 "led": "ba", "diode": "ba", "npn": "BCE"}.get(kind, "ab")
        return result.device_map[cid], str(order.index(pin) + 1)

    actual = {n.attrib["name"].removeprefix("/"):
              sorted((p.attrib["ref"], p.attrib["pin"]) for p in n.findall("node"))
              for n in xml.findall("./nets/net")}
    assert actual == {result.net_map[n["name"]]: sorted(map(terminal, n["pins"])) for n in data["nets"]}


def test_versioned_filter_connections(cli, tmp_path):
    data = load_netlist("tests/fixtures/exports/v1/loaded_filter.json")
    _compare_xml(cli, tmp_path, data)


@pytest.mark.parametrize("example", [
    "led", "rc_low_pass", "wheatstone", "bridge_rectifier", "transistor_switch",
    "parallel", "crossing",
])
def test_kicad_extracts_source_connections(cli, tmp_path, example):
    if example == "crossing":
        data = _crossing()
        assert _crossover_map(_kicad._layout(validate_model(data)))
    elif example == "parallel":
        data = _parallel()
    else:
        data = load_netlist(f"examples/{example}.json")
    _compare_xml(cli, tmp_path, data, edit=example == "transistor_switch")


def test_kicad_erc(cli, tmp_path):
    export_netlist(load_netlist("examples/wheatstone.json"), output=tmp_path / "test.kicad_sch")
    cli("erc", "--severity-error", "--exit-code-violations", "-o", "test.rpt")


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
def test_mirrored_transistor_pin_order(cli, tmp_path, angle):
    data = {"components": [{"id": "Q1", "type": "npn", "value": "NPN"}],
            "nets": [{"name": pin, "pins": [f"Q1.{pin}"]} for pin in "BCE"]}
    model = validate_model(data)
    routed = _kicad._layout(model)
    item = routed.placement.symbols["Q1"]
    pins = pin_positions(model.symbols["Q1"], item.x, item.y, angle, True)
    part = replace(item, rotation=angle, mirror=True, pin_positions=pins)
    placement = replace(routed.placement, symbols={"Q1": part})
    with patch.object(_kicad, "_layout", return_value=replace(routed, placement=placement)):
        _compare_xml(cli, tmp_path, data)
