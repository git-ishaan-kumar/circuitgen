"""JSON interchange must preserve the source circuit independently of layout."""
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from circuitgen import CircuitError, generate, validate
from circuitgen._exports import ExportError, ImageOptions, encode_netlist, export_netlist
from circuitgen._netlist_json import load_netlist, parse_json
from circuitgen.ai import _parse_netlist
from circuitgen.cli import main
from circuitgen.tui.screens.render import write_outputs
from circuitgen.tui.services.file_io import FileIOService


@pytest.mark.parametrize("source", sorted(Path("examples").glob("*.json")), ids=lambda p: p.stem)
def test_examples_round_trip_without_rendering(source, tmp_path):
    expected = json.loads(source.read_text(encoding="utf-8"))
    path = tmp_path / source.name
    with (patch("circuitgen.ai._post_json", side_effect=AssertionError("network")),
          patch("circuitgen._exports.make_svg_from_netlist", side_effect=AssertionError("layout"))):
        data = load_netlist(source)
        result = export_netlist(data, output=path)
        assert result.output_format == "json"
        assert load_netlist(path) == expected == data
        assert path.read_bytes() == result.content.encode("utf-8")
        assert encode_netlist(load_netlist(path), output_format="JSON").content == result.content


def test_original_values_pin_order_and_unicode_survive(tmp_path):
    data = {
        "components": [
            {"id": "R1", "type": "resistor", "value": "4k7", "pins": ["b", "a"]},
            {"id": "C1", "type": "capacitor", "value": "1.234567890123456 µF"},
            {"id": "U1", "type": "sensor", "value": 'Δ温度 "Ω" 🔌', "pins": ["OUT", "IN", "NC"]},
        ],
        "nets": [
            {"name": "A", "pins": ["R1.a", "C1.a", "U1.IN"]},
            {"name": "B", "pins": ["R1.b", "C1.b", "U1.OUT"]},
        ],
    }
    original = deepcopy(data)
    assert validate(data).model.components["R1"].value != "4k7"
    path = tmp_path / "温度.json"
    export_netlist(data, output=path)
    assert load_netlist(path) == original == data
    expected = (json.dumps(original, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    assert path.read_bytes() == expected
    sidecar = tmp_path / "copy.json"
    assert write_outputs("<svg/>", tmp_path / "copy.svg", data, sidecar, set()) == (True, "")
    assert sidecar.read_bytes() == expected


def test_generated_result_is_exportable_without_another_request(tmp_path):
    draft = load_netlist("examples/led.json")
    with patch("circuitgen.api.generate_netlist", return_value=draft) as provider:
        result = generate("LED circuit", provider="mock", model="mock", output=None)
        path = tmp_path / "generated"
        export_netlist(result.netlist, output=path, output_format="json")
        assert load_netlist(path) == result.netlist
    provider.assert_called_once()


def test_json_preserves_structurally_valid_erc_errors():
    data = load_netlist("examples/erc_issues.json")
    assert validate(data).electrical_report.errors
    assert parse_json(encode_netlist(data, output_format="json").content) == data


@pytest.mark.parametrize("location, key", [
    ("root", "version"), ("root", "schema_version"), ("root", "extra"),
    ("components", "footprint"), ("nets", "label"),
])
def test_unknown_fields_are_never_discarded(tmp_path, location, key):
    data = load_netlist("examples/led.json")
    row = data if location == "root" else data[location][0]
    row[key] = "2.0"
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    original = path.read_bytes()
    with pytest.raises(CircuitError):
        load_netlist(path)
    with pytest.raises(ExportError) as error:
        export_netlist(data, output=path, overwrite=True)
    assert error.value.diagnostic.code == "invalid_netlist"
    assert path.read_bytes() == original


@pytest.mark.parametrize("text", [
    "[]", "null", "{", '{"components":[],"components":[]}',
    '{"components":[{"value":"1","value":"2"}]}',
    '{"components":NaN}', '{"nets":Infinity}', '{"nets":-Infinity}',
    r'{"components":[{"value":"\ud800"}]}',
    r'{"components":[{"pins":["\ud800"]}]}',
    r'{"nets":[{"pins":[["\udc00"]]}]}',
    r'{"components":[],"nets":[],"extra":[["\ud800"]]}',
    r'{"\ud800":[]}',
    "[" * 2000 + "]" * 2000,
])
def test_invalid_json_rejected_by_file_cli_and_paste(tmp_path, text, capsys):
    path = tmp_path / "bad.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        load_netlist(path)
    assert FileIOService.parse_json_netlist(text)[1]
    with patch("sys.stdin", io.StringIO(text)):
        assert main(["validate", "--stdin", "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["structural"]["errors"]
    assert not report["valid"]


def test_bad_encoding_and_syntax_location(tmp_path):
    path = tmp_path / "bad.json"
    path.write_bytes(b'{"components":"\xff"}')
    with pytest.raises(UnicodeDecodeError):
        load_netlist(path)
    with pytest.raises(json.JSONDecodeError) as error:
        parse_json('{\n  broken')
    assert (error.value.lineno, error.value.colno) == (2, 3)


def test_lone_surrogates_nested_in_lists_are_rejected_not_formatted():
    # Formatting used to accept these, then silently replace the surrogate.
    for text in (
        r'{"components":[{"id":"D1","type":"led","pins":["\ud800"]}],"nets":[]}',
        r'{"components":[],"nets":[{"name":"A","pins":[["\udfff"]]}]}',
    ):
        with pytest.raises(ValueError, match="lone surrogate"):
            parse_json(text)
    # A well-formed surrogate pair is a real character and stays valid.
    assert parse_json(r'{"components":[],"nets":[],"label":"\ud83d\udd0c"}')["label"] == "🔌"


def test_json_disallows_image_options():
    with pytest.raises(ExportError) as error:
        encode_netlist(load_netlist("examples/led.json"), output_format="json", image=ImageOptions())
    assert error.value.diagnostic.code == "invalid_option"


def test_generated_json_rejects_duplicate_connections():
    with pytest.raises(CircuitError, match="valid netlist JSON"):
        _parse_netlist('{"components":[],"nets":[],"nets":[]}', "mock")
