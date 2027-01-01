"""Offline contracts for the internal netlist dispatcher."""
from dataclasses import replace
import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from circuitgen import export, render
from circuitgen import _exports as dispatch
from circuitgen._exports import (
    ExportDiagnostic, ExportError, ImageOptions, encode_netlist, export_netlist, resolve_format,
)
from circuitgen.tui.services.file_io import FileIOService


@pytest.fixture
def data():
    return json.loads(Path("examples/led.json").read_text(encoding="utf-8"))


def test_capabilities_keep_image_contract():
    assert export.OUTPUT_FORMATS == ("svg", "png", "pdf")
    assert tuple(f.name for f in dispatch.FORMATS if f.can_export) == (
        *export.OUTPUT_FORMATS, "json", "html", "kicad", "spice")
    assert len({f.extension for f in dispatch.FORMATS}) == len(dispatch.FORMATS)
    assert resolve_format("svg").media_type == "image/svg+xml"
    assert resolve_format("html").media_type == "text/html"
    with pytest.raises(ValueError):
        export.normalize_format("json")


@pytest.mark.parametrize("name, suffix", [
    ("svg", ".svg"), ("png", ".png"), ("pdf", ".pdf"),
    ("json", ".json"), ("html", ".html"), ("kicad", ".kicad_sch"), ("spice", ".cir"),
])
def test_detection(name, suffix):
    filename = Path("layout.v2" + suffix.upper())
    expected = resolve_format(name)
    assert resolve_format(output=filename) == expected
    assert resolve_format(name.upper(), filename) == expected
    assert resolve_format(name, Path("layout")) == expected


@pytest.mark.parametrize("name, path, code", [
    (None, "layout", "missing_format"),
    ("png", "layout.svg", "format_conflict"),
    ("svg", "layout.cir", "format_conflict"),
    ("webp", "layout.svg", "unsupported_format"),
    ("svg", "layout.unknown", "unsupported_format"),
    ("", "layout.svg", "unsupported_format"),
    ("svg", "layout.", "invalid_path"),
    ("svg", "", "invalid_path"),
])
def test_invalid_requests(name, path, code):
    with pytest.raises(ExportError) as error:
        export_netlist({}, output=path, output_format=name)
    assert error.value.diagnostic.code == code


def test_unregistered_encoder_never_falls_back_to_images(data, tmp_path, monkeypatch):
    target = replace(resolve_format("kicad"), encoder=None)
    monkeypatch.setattr(dispatch, "FORMATS", (target,))
    path = tmp_path / "out.kicad_sch"
    with patch.object(dispatch, "make_svg_from_netlist") as draw:
        with pytest.raises(ExportError) as error:
            export_netlist(data, output=path)
        assert error.value.diagnostic.code == "unsupported_format"
        with pytest.raises(ExportError) as error:
            export_netlist(data, output=path, image=ImageOptions())
        assert error.value.diagnostic.code == "invalid_option"
    draw.assert_not_called()
    assert not path.exists()


@pytest.mark.parametrize("name", export.OUTPUT_FORMATS)
def test_offline_exports_match_legacy_render(data, tmp_path, name):
    options = ImageOptions(color="#102030", style=export.SchematicStyle(background="white"))
    path = tmp_path / "new" / ("schematic." + name)
    with patch("circuitgen.ai._post_json", side_effect=AssertionError("network")):
        result = export_netlist(data, output=path, image=options)
    assert result.output_format == name
    assert result.output_path == path
    expected = render(data, output_format=name, style=options.style, color=options.color)
    assert result.content == expected
    assert path.read_bytes() == (expected.encode() if isinstance(expected, str) else expected)


def test_default_svg_and_explicit_extensionless_path(data, tmp_path):
    result = encode_netlist(data, output_format="SVG")
    assert result.content == render(data)
    assert result.output_path is None
    path = tmp_path / "schematic"
    assert export_netlist(data, output=path, output_format="svg").content == result.content


@pytest.mark.parametrize("code", ["missing_field", "unsupported_component"])
def test_encoder_gets_raw_values_and_model_and_preserves_diagnostic(data, code, monkeypatch):
    diagnostic = ExportDiagnostic(code, "Cannot export R1", component="R1", field="value")

    def encoder(source, name, image):
        assert name == "spice" and image is None
        assert source.data["components"][1]["value"] == "4k7"
        assert source.model.components["R1"].value == "4.7 kΩ"
        raise ExportError(diagnostic)

    data["components"][1]["value"] = "4k7"
    monkeypatch.setattr(dispatch, "FORMATS", (replace(resolve_format("spice"), encoder=encoder),))
    with patch.object(dispatch, "make_svg_from_netlist") as draw:
        with pytest.raises(ExportError) as error:
            encode_netlist(data, output_format="spice")
    assert error.value.diagnostic == diagnostic
    draw.assert_not_called()


def test_validation_precedes_serialization_and_directory_creation(data, tmp_path):
    data["nets"][0]["pins"].append("R1.missing")
    path = tmp_path / "missing" / "invalid.svg"
    with patch.object(dispatch, "make_svg_from_netlist") as draw:
        with pytest.raises(ExportError, match="Unknown terminal") as error:
            export_netlist(data, output=path)
    assert error.value.diagnostic.code == "invalid_netlist"
    draw.assert_not_called()
    assert not path.parent.exists()


def test_failures_preserve_destination(data, tmp_path):
    path = tmp_path / "existing.svg"
    path.write_bytes(b"original")
    for target, failure, code in [
        ("circuitgen._exports.encode_schematic", RuntimeError("encoder"), "serialization_failed"),
        ("circuitgen._output.os.fsync", OSError("disk full"), "write_failed"),
        ("circuitgen._output.os.replace", OSError("locked"), "write_failed"),
    ]:
        with patch(target, side_effect=failure), pytest.raises(ExportError) as error:
            export_netlist(data, output=path, overwrite=True)
        assert error.value.diagnostic.code == code
        assert error.value.__cause__ is failure
        assert path.read_bytes() == b"original"
        assert list(tmp_path.iterdir()) == [path]


def test_explicit_overwrite_and_no_clobber(data, tmp_path):
    path = tmp_path / "out.svg"
    path.write_bytes(b"original")
    with pytest.raises(ExportError) as error:
        export_netlist(data, output=path)
    assert error.value.diagnostic.code == "already_exists"
    assert path.read_bytes() == b"original"
    export_netlist(data, output=path, overwrite=True)
    assert path.read_text(encoding="utf-8") == render(data)


def test_no_hard_link_support_fails_closed(data, tmp_path):
    with patch("circuitgen._output.os.link", side_effect=OSError("no hard links")):
        with pytest.raises(ExportError) as error:
            export_netlist(data, output=tmp_path / "a.svg")
    assert error.value.diagnostic.code == "write_failed"
    assert not list(tmp_path.iterdir())


def test_tui_keeps_save_contract(tmp_path):
    path = tmp_path / "out.json"
    assert FileIOService.save_output("Ω", path, False) == (True, str(path))
    assert not FileIOService.save_output("overwrite", path, False)[0]
    assert path.read_bytes() == "Ω".encode()
    assert FileIOService.save_output(b"updated", path) == (True, str(path))
    assert path.read_bytes() == b"updated"


def test_competing_writer_keeps_its_file(data, tmp_path):
    path = tmp_path / "out.svg"
    original_link = os.link

    def compete(temporary, destination):
        destination.write_bytes(b"another writer")
        original_link(temporary, destination)

    with patch("circuitgen._output.os.link", side_effect=compete):
        with pytest.raises(ExportError) as error:
            export_netlist(data, output=path)
    assert error.value.diagnostic.code == "already_exists"
    assert path.read_bytes() == b"another writer"
    assert list(tmp_path.iterdir()) == [path]


def test_parent_file_is_not_an_overwrite_prompt(data, tmp_path):
    parent = tmp_path / "file"
    parent.write_bytes(b"existing")
    with pytest.raises(ExportError) as error:
        export_netlist(data, output=parent / "child.svg")
    assert error.value.diagnostic.code == "write_failed"
    assert parent.read_bytes() == b"existing"


def test_invalid_text_fails_before_writing(data, tmp_path):
    path = tmp_path / "new" / "out.svg"
    with patch.object(dispatch, "encode_schematic", return_value="\ud800"):
        with pytest.raises(ExportError) as error:
            export_netlist(data, output=path)
    assert error.value.diagnostic.code == "serialization_failed"
    assert not path.parent.exists()


def test_overwrite_requires_explicit_boolean(data, tmp_path):
    path = tmp_path / "out.svg"
    path.write_bytes(b"existing")
    with pytest.raises(ExportError) as error:
        export_netlist(data, output=path, overwrite="false")
    assert error.value.diagnostic.code == "invalid_option"
    assert path.read_bytes() == b"existing"


def test_invalid_options_rejected_before_drawing(data):
    with pytest.raises(ExportError) as error:
        encode_netlist(data, output_format="svg", image={})
    assert error.value.diagnostic.code == "invalid_option"
