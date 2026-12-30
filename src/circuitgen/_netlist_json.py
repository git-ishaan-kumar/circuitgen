"""UTF-8 JSON for CircuitGen's unversioned components/nets schema."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, NoReturn

from .engine import validate_model


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    # json.loads otherwise silently keeps only the last value for each key.
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field: {key!r}.")
        result[key] = value
    return result


def _reject_lone_surrogates(data: Any) -> None:
    # Escaped lone surrogates decode but cannot be saved as UTF-8 labels, and
    # editors/formatters silently replace them. Check every string, including
    # keys and strings nested inside lists, not just direct object values.
    pending = [data]
    while pending:
        value = pending.pop()
        if isinstance(value, str):
            try:
                value.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise ValueError(
                    "Netlist JSON contains a lone surrogate, which is not valid Unicode text."
                ) from exc
        elif isinstance(value, dict):
            pending.extend(value)
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)


def _invalid_constant(token: str) -> NoReturn:
    raise ValueError(f"Invalid JSON number: {token}.")


def parse_json(text: str) -> dict[str, Any]:
    """Decode an object before the caller's structural validation and ERC."""
    try:
        data = json.loads(text, object_pairs_hook=_unique_fields, parse_constant=_invalid_constant)
        _reject_lone_surrogates(data)
    except RecursionError as exc:
        raise ValueError("Netlist JSON is nested too deeply.") from exc
    if not isinstance(data, dict):
        raise ValueError("Netlist JSON must be a top-level dictionary/object.")
    return data


def load_netlist(path: str | Path) -> dict[str, Any]:
    """Validate a JSON file without normalizing values or requiring a layout."""
    data = parse_json(Path(path).expanduser().read_text(encoding="utf-8"))
    validate_model(data)
    return data


def format_json(data: dict[str, Any]) -> str:
    """Format supplied fields in input order, including optional pin lists."""
    return json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
