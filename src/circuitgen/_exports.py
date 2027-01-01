"""Netlist export dispatch. Legacy image APIs keep their own defaults."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Literal, Mapping

from ._bom import PartMetadata
from ._html_report import DEFAULT_TITLE, validate_series, validate_title
from ._netlist_json import format_json
from ._output import write_atomic
from .colors import normalize_color
from .engine import CircuitError, CircuitModel, make_svg_from_netlist, validate_model
from .export import OUTPUT_FORMATS, SchematicStyle, encode_schematic
from .values import normalize_netlist_values


@dataclass(frozen=True)
class ExportDiagnostic:
    code: Literal[
        "unsupported_format", "missing_format", "format_conflict", "invalid_option",
        "invalid_netlist", "unsupported_component", "missing_field",
        "invalid_value", "invalid_reference", "missing_model", "invalid_connection",
        "floating_net", "dangling_net", "serialization_failed", "invalid_path", "already_exists", "write_failed",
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
    """Encoded output, nonfatal diagnostics and original-to-exported name maps."""

    output_format: str
    content: str | bytes
    diagnostics: tuple[ExportDiagnostic, ...] = ()
    output_path: Path | None = None
    device_map: dict[str, str] = field(default_factory=dict)
    net_map: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ImageOptions:
    optimize: bool = False
    color: str = "#000000"
    style: SchematicStyle | None = None


@dataclass(frozen=True)
class SpiceModel:
    """Bind a named library model to logical pins in simulator terminal order."""

    name: str
    pins: tuple[str, ...]
    primitive: Literal["D", "Q", "M", "X"] = "X"


@dataclass(frozen=True)
class SpiceOptions:
    reference_net: str | None = None
    # Explicitly opt each AC voltage source into small-signal analysis.
    # Its netlist value supplies the magnitude in volts.
    ac_phase_degrees: dict[str, float] = field(default_factory=dict)
    models: dict[str, SpiceModel] = field(default_factory=dict)
    libraries: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReportOptions:
    """Options for the standalone HTML design report.

    ``metadata`` supplies optional per-reference part information for the
    report's bill of materials, keyed by component reference. ``series``
    adds informational preferred-value suggestions (E6, E12, E24, or E96).
    Schematic appearance is controlled separately with ImageOptions.
    """

    title: str = DEFAULT_TITLE
    series: str | None = None
    metadata: Mapping[str, PartMetadata] | None = None


@dataclass(frozen=True)
class ExportInput:
    # Keep the original values and explicit pin declarations alongside connectivity.
    data: dict[str, Any]
    model: CircuitModel
    spice: SpiceOptions | None = None
    report: ReportOptions | None = None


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


def _html(source: ExportInput, name: str, options: ImageOptions | None) -> ExportResult:
    from ._html_report import serialize

    return serialize(source, options)


def _spice(source: ExportInput, name: str, options: ImageOptions | None) -> ExportResult:
    from ._spice import serialize

    return serialize(source)


def _kicad(source: ExportInput, name: str, options: ImageOptions | None) -> ExportResult:
    from ._kicad import serialize

    return serialize(source)


# Readers can be registered independently by format name. Recognition alone
# must never enable a download or imply that a format can be imported.
_IMAGE_TYPES = {"svg": "image/svg+xml", "png": "image/png", "pdf": "application/pdf"}
FORMATS = (
    *(Format(name, f".{name}", _IMAGE_TYPES[name], image=True, encoder=_image)
      for name in OUTPUT_FORMATS),
    Format("json", ".json", "application/json", encoder=_json),
    Format("html", ".html", "text/html", encoder=_html),
    Format("kicad", ".kicad_sch", "application/octet-stream", encoder=_kicad),
    Format("spice", ".cir", "application/octet-stream", encoder=_spice),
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


def check_options(target: Format, image: ImageOptions | None,
                  spice: SpiceOptions | None,
                  report: ReportOptions | None = None,
                  ) -> tuple[ImageOptions | None, ReportOptions | None]:
    """Reject incompatible settings before drawing or requesting an AI draft."""
    if spice is not None and (target.name != "spice" or not isinstance(spice, SpiceOptions)):
        raise ExportError(ExportDiagnostic("invalid_option", "SpiceOptions require SPICE output."))
    if report is not None and (target.name != "html" or not isinstance(report, ReportOptions)):
        raise ExportError(ExportDiagnostic("invalid_option", "ReportOptions require HTML output."))
    if report is not None:
        if report.metadata is not None and not isinstance(report.metadata, Mapping):
            raise ExportError(ExportDiagnostic(
                "invalid_option", "Report metadata must be a mapping by component reference.",
                field="metadata"))
        for field, validate, value in (
            ("title", validate_title, report.title),
            ("series", validate_series, report.series),
        ):
            try:
                report = replace(report, **{field: validate(value)})
            except ValueError as exc:
                raise ExportError(
                    ExportDiagnostic("invalid_option", str(exc), field=field)) from exc
    if image is not None and not isinstance(image, ImageOptions):
        raise ExportError(ExportDiagnostic("invalid_option", "Expected ImageOptions."))
    # Image options also style the schematic embedded in an HTML report.
    if image is not None and not target.image and target.name != "html":
        raise ExportError(ExportDiagnostic(
            "invalid_option", f"Image options do not apply to {target.name}."))
    if image is not None:
        if not isinstance(image.optimize, bool) or (
            image.style is not None and not isinstance(image.style, SchematicStyle)
        ):
            raise ExportError(ExportDiagnostic("invalid_option", "Expected a boolean optimize and a SchematicStyle."))
        try:
            image = replace(image, color=normalize_color(image.color))
        except ValueError as exc:
            raise ExportError(ExportDiagnostic("invalid_option", str(exc), field="color")) from exc
    if target.encoder is None:
        raise ExportError(ExportDiagnostic(
            "unsupported_format", f"Export to {target.name} is unavailable."))
    return image, report


def _encode(data: dict[str, Any], target: Format, image: ImageOptions | None,
            spice: SpiceOptions | None,
            report: ReportOptions | None = None) -> ExportResult:
    image, report = check_options(target, image, spice, report)
    assert target.encoder is not None
    try:
        source = ExportInput(data, validate_model(data), spice, report)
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
                   image: ImageOptions | None = None,
                   spice: SpiceOptions | None = None,
                   report: ReportOptions | None = None) -> ExportResult:
    """Encode a netlist dictionary in memory. Raise ExportError on failure.

    ImageOptions apply to image formats and to the schematic embedded in
    an HTML report. SpiceOptions require SPICE output and ReportOptions
    require HTML output.
    """
    return _encode(data, resolve_format(output_format), image, spice, report)


def resolve_output(output: str | Path, output_format: str | None, overwrite: bool) -> tuple[Path, Format]:
    """Check a destination without creating files. The writer still enforces no-clobber."""
    if not isinstance(overwrite, bool):
        raise ExportError(ExportDiagnostic("invalid_option", "overwrite must be a boolean."))
    if isinstance(output, str) and not output.strip():
        raise ExportError(ExportDiagnostic("invalid_path", "Expected an output filename."))
    try:
        path = Path(output).expanduser()
        target = resolve_format(output_format, path)
        if path.is_dir():
            raise ExportError(ExportDiagnostic("invalid_path", "Expected an output file, not a directory."))
        if not overwrite and path.exists():
            raise ExportError(ExportDiagnostic("already_exists", f"File already exists: {path}"))
    except (TypeError, RuntimeError, OSError, ValueError) as exc:
        raise ExportError(ExportDiagnostic("invalid_path", str(exc))) from exc
    return path, target


def export_netlist(data: dict[str, Any], *, output: str | Path,
                   output_format: str | None = None, overwrite: bool = False,
                   image: ImageOptions | None = None,
                   spice: SpiceOptions | None = None,
                   report: ReportOptions | None = None) -> ExportResult:
    """Export a validated dictionary atomically, inferring the format from the suffix.

    Use output_format for an extensionless path. Existing files require
    overwrite=True. ExportError.diagnostic describes a failed export.
    """
    path, target = resolve_output(output, output_format, overwrite)
    result = _encode(data, target, image, spice, report)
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
