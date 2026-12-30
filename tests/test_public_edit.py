import io
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from circuitgen import EditResult, edit, load_netlist
from circuitgen import ai
from circuitgen.cli import main

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "rc_low_pass.json"
PROVIDER = ["--provider", "gemini", "--model", "test-model"]


@pytest.fixture
def request_edit(monkeypatch, tmp_path):
    monkeypatch.setenv("CIRCUITGEN_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(ai, "resolve_api_key", lambda *_: ("test", "mock"))
    monkeypatch.setattr(
        "circuitgen.tui.services.credentials.CredentialService.resolve_key",
        lambda *_: ("test", "mock"),
    )
    adapter = Mock(return_value=json.dumps({
        "version": 1, "operations": [{"op": "set_value", "id": "R1", "value": "3.3 kΩ"}],
    }))
    monkeypatch.setattr(ai, "_gemini", adapter)
    return adapter


def test_public_edit_returns_independent_candidate(request_edit):
    original = load_netlist(EXAMPLE)
    result = edit(original, "Set R1 to 3.3 kΩ", provider="gemini", model="test-model")
    assert isinstance(result, EditResult)
    assert result.netlist != original
    assert result.changes[0].after["value"] == "3.3 kΩ"
    assert result.changes[0].before["value"] == original["components"][1]["value"]
    request_edit.assert_called_once()


@pytest.mark.parametrize("extension", ["json", "svg", "png", "pdf", "kicad_sch", "cir"])
def test_cli_exports_candidate(request_edit, tmp_path, capsys, extension):
    output = tmp_path / f"edited circuit ü.{extension}"
    options = ["--reference-net", "RETURN", "--ac-phase", "V1=0"] if extension == "cir" else []
    assert main(["edit", str(EXAMPLE), "Set R1 to 3.3 kΩ", *PROVIDER,
                 "-o", str(output), "--json", *options]) == 0
    captured = capsys.readouterr()
    status = json.loads(captured.out)
    assert status["ok"]
    assert status["changes"][0]["after"]["value"] == "3.3 kΩ"
    assert "electrical" in status
    assert captured.err == ""
    assert output.stat().st_size > 0
    if extension == "json":
        assert load_netlist(output)["components"][1]["value"] == "3.3 kΩ"
    request_edit.assert_called_once()


def test_cli_stdin_and_stdout(request_edit, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(EXAMPLE.read_text(encoding="utf-8")))
    assert main(["edit", "--stdin", "Set R1 to 3.3 kΩ", *PROVIDER, "-o", "-"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["components"][1]["value"] == "3.3 kΩ"
    assert "Changed component R1" in captured.err


def test_preflight_and_overwrite(request_edit, tmp_path, capsys):
    original = tmp_path / "original.json"
    original.write_bytes(EXAMPLE.read_bytes())
    output = tmp_path / "edited.json"
    output.write_text("keep me", encoding="utf-8")
    args = ["edit", str(original), "Set R1 to 3.3 kΩ", *PROVIDER]
    assert main([*args, "-o", str(output)]) == 1
    assert main([*args, "-o", str(original), "--force"]) == 1
    assert main([*args, "-o", str(output), "--force", "--format", "svg"]) == 1
    assert main([*args, "-o", "-", "--format", "pdf"]) == 1
    assert original.read_bytes() == EXAMPLE.read_bytes()
    assert output.read_text(encoding="utf-8") == "keep me"
    assert capsys.readouterr().out == ""
    request_edit.assert_not_called()
    assert main([*args, "-o", str(output), "--force"]) == 0
    assert load_netlist(output)["components"][1]["value"] == "3.3 kΩ"


@pytest.mark.parametrize(("response", "code"), [
    ("bad JSON", "invalid_proposal"),
    ('{"version":1,"operations":[{"op":"remove_component","id":"R1"}]}', "invalid_candidate"),
    (ai.ProviderRequestError("provider timed out", kind="timeout"), "provider_error"),
])
def test_cli_failure_leaves_destination_untouched(request_edit, tmp_path, capsys, response, code):
    if isinstance(response, Exception):
        request_edit.side_effect = response
    else:
        request_edit.return_value = response
    output = tmp_path / "edited.json"
    output.write_text("keep me", encoding="utf-8")
    assert main(["edit", str(EXAMPLE), "Edit R1", *PROVIDER,
                 "-o", str(output), "--force", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["error"]["code"] == code
    assert output.read_text(encoding="utf-8") == "keep me"

@pytest.mark.parametrize("source", [EXAMPLE, str(EXAMPLE), EXAMPLE.read_text(encoding="utf-8")])
def test_edit_accepts_file_and_json_inputs(request_edit, source):
    result = edit(source, "Set R1 to 3.3 kOhm", provider="gemini", model="test-model")
    assert result.changes
    request_edit.assert_called_once()


def test_direct_edit_opens_editor(monkeypatch):
    launch = Mock(return_value=0)
    monkeypatch.setattr("circuitgen.cli.launch_tui", launch)
    assert main(["edit", str(EXAMPLE)]) == 0
    assert launch.call_args.kwargs["edit_path"] == EXAMPLE

def test_edit_rejects_malformed_json_before_provider(request_edit):
    with pytest.raises(ValueError):
        edit('{"components":', "Change R1", provider="gemini", model="test-model")
    request_edit.assert_not_called()
