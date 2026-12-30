"""Offline operations on snapshots of the desktop editor, independent of Qt."""
from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from circuitgen import NetlistRenderError, SchematicStyle, ValidationResult, render, validate
from circuitgen._netlist_json import parse_json
from circuitgen._output import write_atomic

from .exports import ink_for_style


@dataclass(frozen=True)
class Document:
    path: Path | None
    source: str
    netlist: dict[str, Any] | None
    validation: ValidationResult
    svg: str = ""
    render_error: str = ""
    error_line: int | None = None


def check_document(path: Path | None, source: str, *, draw: bool = False,
                   style: SchematicStyle | None = None, foreground: str | None = None,
                   optimize: bool = False) -> Document:
    """Keep malformed drafts editable and never let layout failures mask ERC."""
    try:
        netlist = parse_json(source)
    except ValueError as exc:
        line = exc.lineno if isinstance(exc, json.JSONDecodeError) else None
        return Document(path, source, None, ValidationResult(False, [str(exc)]), error_line=line)

    document = Document(path, source, netlist, validate(netlist))
    if not draw or not document.validation.valid:
        return document
    try:
        if style is None and foreground is None and not optimize:
            svg = render(netlist)
        else:
            svg = render(netlist, style=style, color=foreground or ink_for_style(style or SchematicStyle()),
                         optimize=optimize)
        return replace(document, svg=svg)
    except NetlistRenderError as exc:
        return replace(document, render_error=str(exc))


def editor_text(source: str) -> str:
    # Qt uses paragraph separators for newlines. Escape literal separators
    # inside JSON strings so a label can make the round trip through the editor.
    return source.replace("\u2029", "\\u2029")


def open_document(path: Path, *, draw: bool = False,
                  style: SchematicStyle | None = None, foreground: str | None = None,
                   optimize: bool = False) -> Document:
    # Read once so we can show the original formatting, even for invalid JSON.
    # utf-8-sig accepts a byte-order mark from other editors. The decoded editor
    # source and any later save simply omit the BOM.
    return check_document(
        path,
        editor_text(path.read_text(encoding="utf-8-sig")),
        draw=draw,
        style=style,
        foreground=foreground,
        optimize=optimize,
    )


def save_document(
    path: Path, source: str, *, overwrite: bool, original: str | None = None,
) -> Document:
    document = check_document(path, source)
    if document.validation.valid:
        if original is not None:
            try:
                # Match open_document: a BOM alone is not an external edit.
                current = editor_text(path.read_text(encoding="utf-8-sig"))
            except FileNotFoundError as exc:
                raise ValueError(
                    "The file was deleted or moved. "
                    "Use Save as to keep your edits in a separate file."
                ) from exc
            except UnicodeDecodeError as exc:
                raise ValueError(
                    "The file changed on disk and is no longer valid UTF-8. "
                    "Use Save as to keep your edits in a separate file."
                ) from exc
            if current != original:
                raise ValueError("The file changed on disk. Use Save as to keep your edits in a separate file.")
        write_atomic(path.resolve(), source, overwrite=overwrite)
    return document
