"""Public API, direct CLI, and interactive BOM integration tests."""
from __future__ import annotations

import asyncio
import csv
import io
import json
from unittest.mock import patch

import pytest
from textual.widgets import Static

from circuitgen import BomResult, PartMetadata, bom, load_netlist
from circuitgen.cli import main
from circuitgen.tui.app import CircuitGenApp
from circuitgen.tui.screens.bom import BomScreen
from circuitgen.tui.screens.edit import EditScreen
from circuitgen.tui.screens.render import RenderSuccessScreen
from circuitgen.tui.services.config import AppConfig, ConfigService
from circuitgen.tui.widgets import SelectableMenu


SOURCE = "examples/led.json"


def test_public_bom_api_returns_shared_result_and_optional_suggestions():
    data = load_netlist(SOURCE)
    result = bom(data, metadata={"R1": PartMetadata("Example", "R-330")}, series="E24")
    assert isinstance(result, BomResult)
    resistor = next(row for row in result.items if row.kind == "resistor")
    assert resistor.metadata.part_number == "R-330"
    assert resistor.suggestion is not None
    assert resistor.components[0].value == data["components"][1]["value"]


def test_public_api_keeps_ambiguous_and_excluded_components_when_no_physical_items():
    data = {
        "components": [
            {"id": "B1", "type": "battery", "value": "9 V"},
            {"id": "I1", "type": "current_source", "value": "1 mA"},
        ],
        "nets": [
            {"name": "P", "pins": ["B1.p", "I1.p"]},
            {"name": "N", "pins": ["B1.n", "I1.n"]},
        ],
    }
    result = bom(data)
    assert not result.items
    assert result.unknown[0].reason == "ambiguous_source"
    assert result.excluded[0].reason == "ideal_source"


def test_direct_cli_table_and_machine_readable_stdout(capsys):
    with patch("urllib.request.urlopen", side_effect=AssertionError("BOM must be offline")):
        assert main(["bom", SOURCE]) == 0
        table = capsys.readouterr().out
        assert "References" in table and "R1" in table
        assert main(["bom", SOURCE, "--format", "json", "--series", "E24"]) == 0
        payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == 1 and payload["series"] == "E24"


def test_direct_cli_csv_json_files_and_overwrite(tmp_path, capsys):
    csv_path, json_path = tmp_path / "bom.csv", tmp_path / "bom.json"
    assert main(["bom", SOURCE, "-o", str(csv_path)]) == 0
    assert "Saved" in capsys.readouterr().out
    assert next(csv.DictReader(io.StringIO(csv_path.read_text(encoding="utf-8"))))["category"] == "items"
    assert main(["bom", SOURCE, "-o", str(json_path), "--series", "E12", "-q"]) == 0
    assert capsys.readouterr().out == ""
    assert json.loads(json_path.read_text(encoding="utf-8"))["series"] == "E12"
    assert main(["bom", SOURCE, "-o", str(json_path)]) == 1
    assert "--force" in capsys.readouterr().err
    assert main(["bom", SOURCE, "-o", str(json_path), "--force", "--format", "csv"]) == 1
    assert "conflicts" in capsys.readouterr().err


def test_direct_cli_reads_stdin_and_rejects_invalid_input(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(load_netlist(SOURCE))))
    assert main(["bom", "--stdin", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["schema_version"] == 1
    monkeypatch.setattr("sys.stdin", io.StringIO('{"components": [], "nets": []}'))
    assert main(["bom", "--stdin"]) == 1
    assert "Error:" in capsys.readouterr().err


def test_direct_cli_rejects_unsupported_output_path_and_format(tmp_path, capsys):
    assert main(["bom", SOURCE, "-o", str(tmp_path / "parts.txt")]) == 1
    assert ".csv or .json" in capsys.readouterr().err
    with pytest.raises(SystemExit) as error:
        main(["bom", SOURCE, "--format", "xml"])
    assert error.value.code == 2


def test_bom_command_help_is_available(capsys):
    assert main(["help", "bom"]) == 0
    output = capsys.readouterr().out
    assert "bill of materials" in output.lower()
    assert "--series" in output


def test_interactive_review_and_render_success_offer_shared_bom_screen(tmp_path):
    data = load_netlist(SOURCE)
    config = AppConfig(default_output_dir=str(tmp_path))

    async def run():
        app = CircuitGenApp()
        async with app.run_test() as pilot:
            review = EditScreen(data, str(tmp_path), "led.svg", selected="svg", config=config)
            app.push_screen(review)
            await pilot.pause()
            keys = {item.key for item in review.query_one(SelectableMenu).items}
            assert "bom" in keys
            review.query_one(SelectableMenu).selected_index = next(
                i for i, item in enumerate(review.query_one(SelectableMenu).items) if item.key == "bom"
            )
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(app.screen, BomScreen)
            assert "R1" in str(app.screen.query_one("#bom-preview").query_one(Static).content)

        app = CircuitGenApp()
        async with app.run_test() as pilot:
            success = RenderSuccessScreen(
                tmp_path / "led.svg", SOURCE, len(data["components"]), len(data["nets"]), data,
            )
            app.push_screen(success)
            await pilot.pause()
            assert "bom" in {item.key for item in success.query_one("#render-success-menu", SelectableMenu).items}

    with patch.object(ConfigService, "load", return_value=config):
        asyncio.run(run())

