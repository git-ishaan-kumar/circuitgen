"""Public exports and direct CLI contracts, without live providers."""
from io import StringIO
from pathlib import Path
import json
from unittest.mock import patch

import pytest

from circuitgen import (
    CircuitError, ExportDiagnostic, ExportError, ExportResult, ImageOptions,
    SpiceOptions, encode_netlist, export, export_netlist, from_netlist, generate_netlist, load_netlist,
)
from circuitgen.cli import main
from circuitgen.tui.services.config import AppConfig, ConfigService
from circuitgen.tui.services.credentials import CredentialService


FILTER = "examples/rc_low_pass.json"


@pytest.mark.parametrize("name, suffix", [
    ("json", "json"), ("html", "html"), ("kicad", "kicad_sch"), ("spice", "cir"),
    ("svg", "svg"), ("png", "png"), ("pdf", "pdf"),
])
def test_offline_file_and_memory_exports(name, suffix, tmp_path, capsys):
    assert export.OUTPUT_FORMATS == ("svg", "png", "pdf")
    path = tmp_path / "new directory" / f"filter.{suffix}"
    options = {}
    flags = []
    if name == "spice":
        options["spice"] = SpiceOptions(reference_net="RETURN", ac_phase_degrees={"V1": -45})
        flags = ["--reference-net", "RETURN", "--ac-phase", "V1=-45"]
    elif name in export.OUTPUT_FORMATS:
        options["image"] = ImageOptions(color="#336699", optimize=True)
        flags = ["--color", "336699", "--optimize"]
    with (patch.object(ConfigService, "load", side_effect=AssertionError),
          patch.object(CredentialService, "resolve_key", side_effect=AssertionError),
          patch("circuitgen.ai._post_json", side_effect=AssertionError)):
        data = load_netlist(FILTER)
        result = encode_netlist(data, output_format=name, **options)
        assert isinstance(result, ExportResult)
        assert result.output_path is None
        assert main(["export", FILTER, "-o", str(path), "--json", *flags]) == 0
    out, err = capsys.readouterr()
    assert not err
    status = json.loads(out)
    assert status == {"ok": True, "output_format": name, "output_path": str(path),
                      "net_map": result.net_map, "device_map": result.device_map, "diagnostics": []}
    if name == "spice":
        assert status["net_map"]["RETURN"] == "0"
        assert " -45" in result.content
    payload = result.content
    if name == "pdf":
        # A PDF can include a creation timestamp.
        assert path.read_bytes().startswith(b"%PDF") and payload.startswith(b"%PDF")
    else:
        assert path.read_bytes() == (payload.encode() if isinstance(payload, str) else payload)


def test_stdin_and_overwrite(tmp_path, monkeypatch, capsys):
    path = tmp_path / "saved"
    data = load_netlist("examples/led.json")
    args = ["export", "--stdin", "-o", str(path), "--format", "JSON", "-q"]
    path.write_bytes(b"original")
    monkeypatch.setattr("sys.stdin", StringIO(json.dumps(data)))
    assert main(args) == 1
    assert "--force" in capsys.readouterr().err
    assert path.read_bytes() == b"original"
    monkeypatch.setattr("sys.stdin", StringIO(json.dumps(data)))
    assert main([*args, "--force"]) == 0
    assert capsys.readouterr() == ("", "")
    assert load_netlist(path) == data


def test_generated_netlist_uses_same_exporter(tmp_path, capsys):
    path = tmp_path / "proposal.kicad_sch"
    prompt = "A 9 V battery in series with a 360 ohm resistor and a red LED"
    with patch("circuitgen.ai._gemini", return_value=json.dumps(load_netlist("examples/led.json"))):
        draft = generate_netlist(prompt, provider="gemini", model="test", api_key="mock")
    expected = export_netlist(draft, output=tmp_path / "expected.kicad_sch")
    config = AppConfig(default_provider="gemini", model_mode="manual", explicit_model="test")
    with (patch.object(ConfigService, "load", return_value=config),
          patch.object(CredentialService, "resolve_key", return_value=("mock", "environment")),
          patch("circuitgen.ai.generate_netlist", return_value=draft) as generate):
        assert main(["export", "--description", prompt, "-o", str(path)]) == 0
    assert generate.call_args.args == (prompt,)
    assert generate.call_args.kwargs["model"] == "test"
    assert "Saved" in capsys.readouterr().out
    assert path.read_text(encoding="utf-8") == expected.content


@pytest.mark.parametrize("file, flags, code", [
    ("out.json", ["--format", "spice"], "format_conflict"),
    ("out.json", ["--color", "#000000"], "invalid_option"),
    ("out.svg", ["--color", "bad"], "invalid_option"),
    ("out.png", ["--reference-net", "A"], "invalid_option"),
    ("out.cir", ["--ac-phase", "V1=nan"], "invalid_option"),
    ("out.cir", ["--ac-phase", "V1=0", "--ac-phase", "V1=5"], "invalid_option"),
    ("out.cir", ["--ac-phase", "V1"], "invalid_option"),
    ("out", [], "missing_format"),
    ("out.xyz", [], "unsupported_format"),
    ("existing.json", [], "already_exists"),
])
def test_preflight_before_ai(tmp_path, capsys, file, flags, code):
    (tmp_path / "existing.json").write_bytes(b"original")
    with patch.object(ConfigService, "load", side_effect=AssertionError):
        assert main(["export", "--description", "LED", "-o", str(tmp_path / file), "--json", *flags]) == 1
    out, err = capsys.readouterr()
    assert not err
    assert json.loads(out)["error"]["code"] == code
    assert (tmp_path / "existing.json").read_bytes() == b"original"


def test_structured_error_and_no_output(tmp_path, capsys):
    path = tmp_path / "filter.cir"
    with pytest.raises(ExportError) as exc:
        export_netlist(load_netlist(FILTER), output=path)
    assert isinstance(exc.value, CircuitError)
    assert isinstance(exc.value.diagnostic, ExportDiagnostic)
    assert exc.value.diagnostic.field == "reference_net"
    assert main(["export", FILTER, "-o", str(path), "--reference-net", "RETURN", "--json"]) == 1
    error = json.loads(capsys.readouterr().out)["error"]
    assert error["code"] == "missing_field" and error["component"] == "V1"
    assert not path.exists()


@pytest.mark.parametrize("image", [
    ImageOptions(optimize="false"), ImageOptions(style={}), ImageOptions(color="invalid"),
])
def test_invalid_image_options_report_domain_errors(image):
    with pytest.raises(ExportError) as exc:
        encode_netlist(load_netlist(FILTER), output_format="svg", image=image)
    assert exc.value.diagnostic.code == "invalid_option"


def test_directory_is_never_replaced(tmp_path, capsys):
    directory = tmp_path / "out.json"
    directory.mkdir()
    with pytest.raises(ExportError) as exc:
        export_netlist(load_netlist(FILTER), output=directory, overwrite=True)
    assert exc.value.diagnostic.code == "invalid_path"
    assert main(["export", FILTER, "-o", str(directory), "--force", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "invalid_path"
    assert directory.is_dir()


def test_spice_warning_survives_quiet(tmp_path, capsys, monkeypatch):
    data = load_netlist(FILTER)
    data["components"][1]["type"] = "capacitor"
    data["components"][1]["value"] = "10 nF"
    monkeypatch.setattr("sys.stdin", StringIO(json.dumps(data)))
    args = ["export", "--stdin", "-o", str(tmp_path / "filter.cir"), "--reference-net",
            "RETURN", "--ac-phase", "V1=0", "--quiet"]
    assert main(args) == 0
    out, err = capsys.readouterr()
    assert not out and "No DC path from OUTPUT" in err


def test_export_help_and_input_errors(tmp_path, capsys, monkeypatch):
    assert main(["help", "export"]) == 0
    assert "--reference-net" in capsys.readouterr().out
    args = ["export", "--stdin", "-o", str(tmp_path / "out.json")]
    with pytest.raises(SystemExit) as exc:
        main([*args, FILTER])
    assert exc.value.code == 2
    capsys.readouterr()
    monkeypatch.setattr("sys.stdin", StringIO("{"))
    assert main([*args, "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "input_error"


def test_format_conflicts_and_legacy_image_precedence(tmp_path, capsys):
    path = tmp_path / "output.png"
    data = load_netlist(FILTER)
    with pytest.raises(ExportError) as error:
        export_netlist(data, output=path, output_format="svg")
    assert error.value.diagnostic.code == "format_conflict"
    assert main(["export", FILTER, "--format", "svg", "-o", str(path), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "format_conflict"
    assert not path.exists()
    with pytest.warns(UserWarning, match="Writing SVG image data to a .png file"):
        result = from_netlist(data, output=path, output_format="svg")
    assert path.read_text(encoding="utf8") == result.svg
    result.save(path)
    assert path.read_bytes().startswith(b"\x89PNG")


@pytest.mark.parametrize("default, expected", [("png", "png"), ("json", "svg"), ("spice", "svg")])
def test_automation_image_defaults(tmp_path, monkeypatch, default, expected):
    source = str(Path(FILTER).resolve())
    monkeypatch.chdir(tmp_path)
    config = AppConfig(output_format=default)
    with (patch.object(ConfigService, "load", return_value=config),
          patch("builtins.input", side_effect=AssertionError)):
        assert main(["render", source]) == 0
        assert (tmp_path / f"circuit.{expected}").is_file()
        assert main(["render", source, "-o", "explicit.pdf"]) == 0
        assert (tmp_path / "explicit.pdf").read_bytes().startswith(b"%PDF")
        assert from_netlist(load_netlist(source), output=None).output_format == "svg"
        assert main(["export", source, "-o", "copy.json"]) == 0
        assert load_netlist("copy.json") == load_netlist(source)
