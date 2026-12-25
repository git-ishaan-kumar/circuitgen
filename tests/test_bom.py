import csv
import io
import json
from copy import deepcopy
from decimal import Decimal
from unittest.mock import patch

import pytest

from circuitgen._bom import PartMetadata, _safe_cell, bom_csv, bom_json, bom_table, build_bom
from circuitgen.engine import CircuitError
from circuitgen.values import _exact_passive_quantity


def netlist(*parts):
    rows = [{"id": ref, "type": kind, "value": value, **extra}
            for ref, kind, value, extra in parts]
    return {"components": rows,
            "nets": [{"name": "NODE", "pins": [
                f"{row['id']}.{row.get('pins', ['gnd' if row['type'] == 'ground' else 'a'])[0]}"
                for row in rows if row["type"] not in ("battery", "dc_source", "ac_source", "current_source")
            ]}]}


@pytest.mark.parametrize(("kind", "raw", "expected", "unit"), [
    ("resistor", "1 kΩ", "1000", "Ω"),
    ("resistor", "4k7", "4700", "Ω"),
    ("resistor", "1.000000000000000001 kΩ", "1000.000000000000001", "Ω"),
    ("capacitor", "0.1 μF", ".0000001", "F"),
    ("capacitor", "100 nF", ".0000001", "F"),
    ("inductor", "2m2", ".0022", "H"),
])
def test_precise_value_conversion(kind, raw, expected, unit):
    assert _exact_passive_quantity(kind, raw) == (Decimal(expected), unit)


@pytest.mark.parametrize("raw", ["0 Ω", "-10 Ω", "NaN", "1 F", "1 2 Ω", "10 Ω 1%", "1e999999 Ω"])
def test_unusable_values_are_preserved(raw):
    result = build_bom(netlist(("R1", "resistor", raw, {})), series="E24")
    row = result.items[0]
    assert row.components[0].value == raw
    assert row.nominal_value is None and row.suggestion is None
    assert row.suggestion_reason == "value_is_not_a_positive_passive_quantity"


def test_group_same_identified_part_and_preserve_original_spellings():
    data = netlist(("R10", "resistor", "1k", {}), ("R2", "resistor", "1000 Ω", {}),
                   ("R3", "resistor", "1k", {}), ("R4", "resistor", "1k", {}),
                   ("R5", "resistor", "1k", {}), ("R6", "resistor", "1k", {}))
    identity = PartMetadata("Example", "EX-1K", "0603", "1%", "0.1 W")
    metadata = {
        "R2": identity, "R10": identity,
        "R3": PartMetadata("Example", "EX-1K", "0805", "1%", "0.1 W"),
        "R4": PartMetadata("Example", "EX-1K", "0603", "1%", "0.25 W"),
        "R5": PartMetadata("Example", "EX-1K", "0603", "1%"),
        "R6": PartMetadata("Example", "EX-1K", "0603", "5%", "0.1 W"),
    }
    result = build_bom(data, metadata=metadata)
    assert [row.quantity for row in result.items] == [2, 1, 1, 1, 1]
    assert [(item.reference, item.value) for item in result.items[0].components] == [
        ("R2", "1000 Ω"), ("R10", "1k"),
    ]
    assert result.items[0].metadata == identity


def test_nominal_value_does_not_establish_part_identity():
    data = netlist(("R1", "resistor", "1k", {}), ("R2", "resistor", "1000 Ω", {}))
    assert [row.quantity for row in build_bom(data).items] == [1, 1]


def test_classification_and_explicit_custom_identity():
    data = netlist(("R1", "resistor", "1k", {}), ("I1", "current_source", "1 mA", {}),
                   ("B1", "battery", "9 V", {}), ("G1", "ground", "", {}),
                   ("L1", "net_label", "", {"pins": ["signal"]}),
                   ("U1", "soil_sensor", "probe", {"pins": ["DATA"]}),
                   ("U2", "soil_sensor", "probe", {"pins": ["DATA"]}))
    result = build_bom(data, metadata={"U2": PartMetadata(part_number="P2", physical=True)})
    assert {row.kind for row in result.items} == {"resistor", "soil_sensor"}
    assert {row.reason for row in result.unknown} == {"ambiguous_source", "unknown_physical_status"}
    assert [row.kind for row in result.excluded] == ["current_source", "ground", "net_label"]
    assert sum(row.quantity for row in (*result.items, *result.unknown, *result.excluded)) == 7


@pytest.mark.parametrize(("series", "raw", "expected", "deviation"), [
    ("E6", "1250 Ω", "1000", "-20"),
    ("E12", "1190 Ω", "1200", "0.840336"),
    ("E24", "9.9k", "10000", "1.010101"),
    ("E96", "4.98k", "4990", "0.200803"),
    ("E96", "1e-30 Ω", "0.000000000000000000000000000001", "0"),
])
def test_preferred_values(series, raw, expected, deviation):
    row = build_bom(netlist(("R1", "resistor", raw, {})), series=series).items[0]
    assert (row.suggestion.value, row.suggestion.deviation_percent) == (expected, deviation)
    assert row.metadata.tolerance is None
    assert row.components[0].value == raw


def test_suggestions_are_optional_and_bounded():
    data = netlist(("R1", "resistor", "1e31 Ω", {}), ("D1", "diode", "1N4148", {}))
    assert all(row.suggestion is None for row in build_bom(data).items)
    reasons = {row.suggestion_reason for row in build_bom(data, series="E24").items}
    assert reasons == {"not_a_supported_passive", "value_is_outside_suggestion_range"}


def test_serialization_is_stable_offline_and_keeps_raw_values():
    data = netlist(("R2", "resistor", "1250 Ω", {}),
                   ("S1", "custom", '=SUM(1,2), "sensor"', {"pins": ["OUT"]}))
    original = deepcopy(data)
    metadata = {"S1": PartMetadata(part_number='@quoted,"part"', rating="line 1\nline 2")}
    with patch("urllib.request.urlopen", side_effect=AssertionError("network access")):
        result = build_bom(data, metadata=metadata, series="E6")
    assert data == original
    data["components"].reverse()
    assert bom_json(result) == bom_json(build_bom(data, metadata=metadata, series="E6"))
    payload = json.loads(bom_json(result))
    assert payload["schema_version"] == 1
    rows = list(csv.DictReader(io.StringIO(bom_csv(result), newline="")))
    assert rows[0]["deviation_percent"] == "-20"
    assert json.loads(rows[1]["original_values"])["S1"] == original["components"][1]["value"]
    assert json.loads(rows[1]["metadata"])["part_number"] == metadata["S1"].part_number
    assert "R2" in bom_table(result)


@pytest.mark.parametrize("cell", ["=1", " +1", "\tvalue", "\u200b@name", "\rvalue", "-anything"])
def test_sheet_formula_cells_are_neutralized(cell):
    assert _safe_cell(cell) == "'" + cell


def test_invalid_schema_and_metadata_fail_before_returning_bom():
    with pytest.raises(CircuitError):
        build_bom({"components": [], "nets": []})
    data = netlist(("R1", "resistor", "1k", {}))
    with pytest.raises(ValueError, match="existing references"):
        build_bom(data, metadata={"R2": PartMetadata()})
    with pytest.raises(ValueError, match="Choose E6"):
        build_bom(data, series="E192")
