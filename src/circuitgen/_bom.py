"""Offline BOM for validated CircuitGen netlists.

Schema version 1 contains items, unknown and excluded arrays. Each row
preserves its references and original values. Decimal quantities and
deviations are JSON strings to preserve precision across consumers.
"""
from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from dataclasses import asdict, dataclass, fields
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from typing import Any, Mapping

from .engine import validate_model
from .values import _E_SERIES, _exact_passive_quantity

_IDEAL = frozenset(("dc_source", "ac_source", "current_source"))
_VIRTUAL = frozenset(("ground", "label", "net_label", "virtual_connection"))
_PHYSICAL = frozenset((
    "resistor", "capacitor", "inductor", "diode", "led", "switch", "lamp", "fuse",
    "npn", "pnp", "nmos", "pmos", "opamp", "ne555", "arduino_uno",
    "raspberry_pi", "esp32", "raspberry_pi_pico",
    "button", "potentiometer", "buzzer", "servo",
))
# Published IEC 60063 decade, expressed as integer hundredths:
# https://www.vishay.com/docs/28372/e-series.pdf
_E96 = (
    100, 102, 105, 107, 110, 113, 115, 118, 121, 124, 127, 130,
    133, 137, 140, 143, 147, 150, 154, 158, 162, 165, 169, 174,
    178, 182, 187, 191, 196, 200, 205, 210, 215, 221, 226, 232,
    237, 243, 249, 255, 261, 267, 274, 280, 287, 294, 301, 309,
    316, 324, 332, 340, 348, 357, 365, 374, 383, 392, 402, 412,
    422, 432, 442, 453, 464, 475, 487, 499, 511, 523, 536, 549,
    562, 576, 590, 604, 619, 634, 649, 665, 681, 698, 715, 732,
    750, 768, 787, 806, 825, 845, 866, 887, 909, 931, 953, 976,
)
_SERIES = {name: tuple(Decimal(str(value)) for value in values)
           for name, values in _E_SERIES.items()}
_SERIES["E96"] = tuple(Decimal(value).scaleb(-2) for value in _E96)
_PASSIVES = frozenset(("resistor", "capacitor", "inductor"))
_MIN_SUGGESTION_DECADE = -30
_MAX_SUGGESTION_DECADE = 30


@dataclass(frozen=True)
class PartMetadata:
    """Optional per-reference information external to the netlist schema."""

    manufacturer: str | None = None
    part_number: str | None = None
    footprint: str | None = None
    tolerance: str | None = None
    rating: str | None = None
    physical: bool | None = None


@dataclass(frozen=True)
class BomComponent:
    reference: str
    value: str
    pins: tuple[str, ...]


@dataclass(frozen=True)
class BomSuggestion:
    series: str
    value: str
    deviation_percent: str


@dataclass(frozen=True)
class BomRow:
    kind: str
    components: tuple[BomComponent, ...]
    quantity: int
    nominal_value: str | None
    unit: str | None
    metadata: PartMetadata
    reason: str | None = None
    suggestion: BomSuggestion | None = None
    suggestion_reason: str | None = None


@dataclass(frozen=True)
class BomResult:
    items: tuple[BomRow, ...]
    unknown: tuple[BomRow, ...]
    excluded: tuple[BomRow, ...]
    series: str | None = None
    schema_version: int = 1


def _classification(kind: str, metadata: PartMetadata) -> tuple[str, str | None]:
    if kind in _VIRTUAL:
        return "excluded", "virtual_or_reference"
    if kind in _IDEAL:
        return "excluded", "ideal_source"
    if metadata.physical is False:
        return "excluded", "marked_nonphysical"
    if kind in _PHYSICAL or metadata.physical is True:
        return "items", None
    return "unknown", "ambiguous_source" if kind == "battery" else "unknown_physical_status"


def _validate_metadata(metadata: Mapping[str, PartMetadata], refs: set[str]) -> None:
    for reference, data in metadata.items():
        if reference not in refs or not isinstance(data, PartMetadata):
            raise ValueError("BOM metadata must map existing references to PartMetadata objects.")
        if data.physical is not None and type(data.physical) is not bool:
            raise ValueError("BOM physical status must be a boolean or None.")
        for field in fields(data):
            if field.name == "physical":
                continue
            value = getattr(data, field.name)
            if value is not None:
                if not isinstance(value, str) or not value.strip() or len(value) > 256:
                    raise ValueError(f"Invalid BOM metadata field: {field.name}.")
                value.encode("utf-8")


def _decimal_text(value: Decimal) -> str:
    if not value:
        return "0"
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _suggest(kind: str, nominal: Decimal | None, series: str | None
             ) -> tuple[BomSuggestion | None, str | None]:
    if series is None:
        return None, None
    if kind not in _PASSIVES:
        return None, "not_a_supported_passive"
    if nominal is None:
        return None, "value_is_not_a_positive_passive_quantity"
    decade = nominal.adjusted()
    if not _MIN_SUGGESTION_DECADE <= decade <= _MAX_SUGGESTION_DECADE:
        return None, "value_is_outside_suggestion_range"
    with localcontext() as context:
        context.prec = max(32, len(nominal.as_tuple().digits) + 5)
        candidates = (base.scaleb(exponent) for exponent in range(decade - 1, decade + 2)
                      for base in _SERIES[series])
        chosen = min(candidates, key=lambda value: (abs(value - nominal), value))
        deviation = (100 * (chosen - nominal) / nominal).quantize(
            Decimal(".000001"), rounding=ROUND_HALF_EVEN)
    return BomSuggestion(series, _decimal_text(chosen), _decimal_text(deviation)), None


def _reference_key(reference: str) -> tuple:
    # Valid references start with a letter, so alternating fields compare
    # like types. Keep exact spelling as the final tie breaker.
    tokens = re.split(r"([0-9]+)", reference.casefold())
    return tuple(int(value) if i % 2 else value for i, value in enumerate(tokens)), reference


def build_bom(netlist: dict[str, Any], *, metadata: Mapping[str, PartMetadata] | None = None,
              series: str | None = None) -> BomResult:
    """Derive a BOM without mutating input, drawing a circuit or using a provider."""
    model = validate_model(netlist)
    if series is not None:
        if not isinstance(series, str) or series.upper() not in _SERIES:
            raise ValueError("Choose E6, E12, E24, or E96 for BOM suggestions.")
        series = series.upper()
    metadata = {} if metadata is None else metadata
    if not isinstance(metadata, Mapping):
        raise ValueError("BOM metadata must be a mapping by component reference.")
    _validate_metadata(metadata, set(model.components))
    groups: dict[tuple, list[BomComponent]] = {}
    for row in sorted(netlist["components"], key=lambda row: _reference_key(row["id"])):
        ref, kind, raw = row["id"], row["type"], row["value"]
        raw.encode("utf-8")
        details = metadata.get(ref, PartMetadata())
        category, reason = _classification(kind, details)
        nominal = _exact_passive_quantity(kind, raw)
        # A nominal value alone provides no evidence of equivalent parts.
        # Group only an explicit manufacturer/part identity and matching specs.
        groupable = (category == "items" and details.manufacturer and details.part_number
                     and (nominal is not None or raw.strip() and kind not in _PASSIVES))
        pins = model.symbols[ref].pin_names
        key = (category, kind, nominal, details, reason, pins,
               None if nominal is not None else raw, None if groupable else ref)
        groups.setdefault(key, []).append(BomComponent(ref, raw, pins))

    categories: dict[str, list[BomRow]] = {"items": [], "unknown": [], "excluded": []}
    for (category, kind, nominal, details, reason, _, _, _), components in groups.items():
        value, unit = nominal if nominal is not None else (None, None)
        suggestion, why = _suggest(kind, value, series) if category == "items" else (None, None)
        categories[category].append(BomRow(
            kind, tuple(components), len(components),
            _decimal_text(value) if value is not None else None, unit, details, reason, suggestion, why,
        ))
    for rows in categories.values():
        rows.sort(key=lambda row: (
            row.kind, row.nominal_value is None, Decimal(row.nominal_value or "0"),
            _reference_key(row.components[0].reference),
        ))
    return BomResult(items=tuple(categories["items"]), unknown=tuple(categories["unknown"]),
                     excluded=tuple(categories["excluded"]), series=series)


def bom_json(result: BomResult) -> str:
    return json.dumps(asdict(result), ensure_ascii=False, indent=2) + "\n"


def _safe_cell(text: str) -> str:
    # Spreadsheet apps can skip leading spaces and invisible control characters.
    stripped = text
    while stripped and (stripped[0].isspace() or unicodedata.category(stripped[0]).startswith("C")):
        stripped = stripped[1:]
    if text.startswith(("\t", "\r", "\n")) or stripped.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def bom_csv(result: BomResult) -> str:
    """One CSV row per BOM group, including unknown and excluded components."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(("category", "kind", "quantity", "references", "original_values",
                     "nominal_value", "unit", "metadata", "reason", "series",
                     "suggested_value", "deviation_percent", "suggestion_reason"))
    for category in ("items", "unknown", "excluded"):
        for row in getattr(result, category):
            suggestion = row.suggestion
            cells = (
                category, row.kind, row.quantity,
                " ".join(item.reference for item in row.components),
                json.dumps({item.reference: item.value for item in row.components}, ensure_ascii=False),
                row.nominal_value, row.unit, json.dumps(asdict(row.metadata), ensure_ascii=False),
                row.reason, suggestion.series if suggestion else result.series,
                suggestion.value if suggestion else None,
            )
            writer.writerow([
                *(_safe_cell(str(value)) if value is not None else "" for value in cells),
                suggestion.deviation_percent if suggestion else "", row.suggestion_reason or "",
            ])
    return buffer.getvalue()


def bom_table(result: BomResult) -> str:
    """Render a plain-text table for terminal consumers."""
    rows = [("Status", "Type", "Qty", "References", "Values", "Details")]
    for category in ("items", "unknown", "excluded"):
        for row in getattr(result, category):
            values = ", ".join(json.dumps(item.value, ensure_ascii=False)[1:-1]
                               for item in row.components)
            values = "".join(f"\\u{ord(char):04x}" if unicodedata.category(char).startswith("C")
                             else char for char in values)
            detail = row.reason or row.suggestion_reason or ""
            if row.suggestion:
                suggestion = row.suggestion
                detail = (f"{suggestion.series}: {suggestion.value} {row.unit} "
                          f"({Decimal(suggestion.deviation_percent):+f}%)")
            rows.append((category, row.kind, str(row.quantity),
                         ", ".join(item.reference for item in row.components), values, detail))
    widths = [max(map(len, column)) for column in zip(*rows)]
    lines = ["  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip() for row in rows]
    return "\n".join(lines) + "\n"
