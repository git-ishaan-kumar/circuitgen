"""Internal netlist export dispatch. Legacy image APIs keep their own defaults."""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Literal

from ._netlist_json import format_json
from ._output import write_atomic
from .engine import CircuitError, CircuitModel, make_svg_from_netlist, validate_model
from .export import OUTPUT_FORMATS, SchematicStyle, encode_schematic
from .values import normalize_netlist_values


@dataclass(frozen=True)
class ExportDiagnostic:
    code: Literal[
        "unsupported_format", "missing_format", "format_conflict", "invalid_option",
        "invalid_netlist", "unsupported_component", "missing_field",
        "serialization_failed", "invalid_path", "already_exists", "write_failed",
    ]
    message: str
    component: str | None = None
    pin: str | None = None
    net: str | None = None
    field: str | None = None


class ExportError(CircuitError):
    def __init__(self, diagnostic: ExportDiagnostic):
        self.diagnostic = diagnostic
        super().__init__(diagnostic.message)


@dataclass(frozen=True)
class ExportResult:
    output_format: str
    content: str | bytes
    diagnostics: tuple[ExportDiagnostic, ...] = ()
    output_path: Path | None = None


@dataclass(frozen=True)
class ImageOptions:
    optimize: bool = False
    color: str = "#000000"
    style: SchematicStyle | None = None


@dataclass(frozen=True)
class ExportInput:
    # Keep the original values and explicit pin declarations alongside connectivity.
    data: dict[str, Any]
    model: CircuitModel


@dataclass(frozen=True)
class Format:
    name: str
    extension: str
    media_type: str
    image: bool = False
    encoder: Callable[[ExportInput, str, ImageOptions | None], ExportResult] | None = None

    @property
    def can_export(self) -> bool:
        return self.encoder is not None


def _image(source: ExportInput, name: str, options: ImageOptions | None) -> ExportResult:
    options = options or ImageOptions()
    svg = make_svg_from_netlist(
        normalize_netlist_values(source.data), optimize=options.optimize, color=options.color,
    )
    if options.style:
        svg = options.style.apply(svg)
    return ExportResult(name, encode_schematic(svg, name))


def _json(source: ExportInput, name: str, options: ImageOptions | None) -> ExportResult:
    return ExportResult(name, format_json(source.data))


# Readers can be registered independently by format name. Recognition alone
# must never enable a download or imply that a format can be imported.
_IMAGE_TYPES = {"svg": "image/svg+xml", "png": "image/png", "pdf": "application/pdf"}
FORMATS = (
    *(Format(name, f".{name}", _IMAGE_TYPES[name], image=True, encoder=_image)
      for name in OUTPUT_FORMATS),
    Format("json", ".json", "application/json", encoder=_json),
    Format("kicad", ".kicad_sch", "application/octet-stream"),
    Format("spice", ".cir", "application/octet-stream"),
)


def resolve_format(output_format: str | None = None, output: Path | None = None) -> Format:
    """Resolve explicit identifiers and filename suffixes independently."""
    selected = None
    if output_format is not None:
        if isinstance(output_format, str):
            selected = next((f for f in FORMATS if f.name == output_format.lower()), None)
        if selected is None:
            raise ExportError(ExportDiagnostic("unsupported_format", "Unknown export format."))
    if output is not None:
        if not output.name or output.name.endswith(".") or "\x00" in str(output):
            raise ExportError(ExportDiagnostic("invalid_path", "Expected an output filename."))
        suffix = output.suffix.lower()
        if suffix:
            inferred = next((f for f in FORMATS if f.extension == suffix), None)
            if inferred is None:
                raise ExportError(ExportDiagnostic("unsupported_format", f"Unknown extension {suffix}."))
            if selected and inferred != selected:
                raise ExportError(ExportDiagnostic(
                    "format_conflict", f"Format {selected.name} conflicts with {suffix}."))
            selected = inferred
    if selected is None:
        raise ExportError(ExportDiagnostic("missing_format", "Specify a format or file extension."))
    return selected


def _encode(data: dict[str, Any], target: Format, image: ImageOptions | None) -> ExportResult:
    if image is not None and not isinstance(image, ImageOptions):
        raise ExportError(ExportDiagnostic("invalid_option", "Expected ImageOptions."))
    if image is not None and not target.image:
        raise ExportError(ExportDiagnostic(
            "invalid_option", f"Image options do not apply to {target.name}."))
    if target.encoder is None:
        raise ExportError(ExportDiagnostic(
            "unsupported_format", f"Export to {target.name} is unavailable."))
    try:
        source = ExportInput(data, validate_model(data))
    except CircuitError as exc:
        raise ExportError(ExportDiagnostic("invalid_netlist", str(exc))) from exc
    try:
        result = target.encoder(source, target.name, image)
        if isinstance(result.content, str):
            # Text must be deliverable as UTF-8 even for in-memory downloads.
            result.content.encode("utf-8")
        return result
    except ExportError:
        raise
    except (CircuitError, ValueError, RuntimeError, OSError) as exc:
        raise ExportError(ExportDiagnostic("serialization_failed", str(exc))) from exc


def encode_netlist(data: dict[str, Any], *, output_format: str,
                   image: ImageOptions | None = None) -> ExportResult:
    return _encode(data, resolve_format(output_format), image)


def export_netlist(data: dict[str, Any], *, output: str | Path,
                   output_format: str | None = None, overwrite: bool = False,
                   image: ImageOptions | None = None) -> ExportResult:
    """Serialize before touching the destination. Never infer an image fallback."""
    if not isinstance(overwrite, bool):
        raise ExportError(ExportDiagnostic("invalid_option", "overwrite must be a boolean."))
    if isinstance(output, str) and not output.strip():
        raise ExportError(ExportDiagnostic("invalid_path", "Expected an output filename."))
    try:
        path = Path(output).expanduser()
    except (TypeError, RuntimeError) as exc:
        raise ExportError(ExportDiagnostic("invalid_path", str(exc))) from exc
    target = resolve_format(output_format, path)
    result = _encode(data, target, image)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ExportError(ExportDiagnostic("write_failed", str(exc))) from exc
    try:
        write_atomic(path, result.content, overwrite=overwrite)
    except FileExistsError as exc:
        raise ExportError(ExportDiagnostic("already_exists", f"File already exists: {path}")) from exc
    except OSError as exc:
        raise ExportError(ExportDiagnostic("write_failed", str(exc))) from exc
    return replace(result, output_path=path)
