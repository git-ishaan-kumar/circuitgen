"""Desktop document state and its offline loading operation."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from circuitgen import ValidationResult, load_netlist, validate


@dataclass(frozen=True)
class Document:
    path: Path
    netlist: dict[str, Any]
    validation: ValidationResult


def open_document(path: Path) -> Document:
    netlist = load_netlist(path)
    return Document(path, netlist, validate(netlist))
