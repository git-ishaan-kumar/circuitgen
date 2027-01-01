"""Desktop export adapters using CircuitGen's existing encoders."""
from pathlib import Path

from circuitgen import BomResult, ImageOptions, SchematicStyle, SpiceOptions, bom, bom_csv, bom_json, export_netlist
from circuitgen._netlist_json import parse_json
from circuitgen._output import write_atomic

EXPORT_GROUPS = (
    ("SCHEMATIC", (("SVG", "svg", "svg"), ("PNG", "png", "png"), ("PDF", "pdf", "pdf"),
                   ("KiCad", "kicad", "kicad_sch"))),
    ("NETLIST", (("JSON", "json", "json"), ("SPICE", "spice", "cir"))),
    ("BILL OF MATERIALS", (("CSV", "bom-csv", "csv"), ("JSON", "bom-json", "json"))),
)


def ink_for_style(style: SchematicStyle) -> str:
    background = style.background
    if background == "black":
        return "#ffffff"
    if background.startswith("#"):
        red, green, blue = (int(background[i:i + 2], 16) for i in (1, 3, 5))
        if 299 * red + 587 * green + 114 * blue < 128000:
            return "#ffffff"
    return "#000000"


# Destination protection and atomic BOM saving adapted from TheElephantCoder's PR #111.
def _is_source(destination: Path, source: Path | None) -> bool:
    if source is None:
        return False
    try:
        if destination.resolve() == source.expanduser().resolve():
            return True
        return destination.exists() and source.exists() and destination.samefile(source)
    except (OSError, RuntimeError) as exc:
        raise ValueError("Could not verify that the destination differs from the source netlist.") from exc


def check_destination(destination: Path, source: Path | None) -> None:
    """Reject folders and the source netlist before any overwrite prompt."""
    if destination.is_dir():
        raise ValueError("Choose a file, not a folder.")
    if _is_source(destination, source):
        raise ValueError("Choose a different file to preserve the original netlist.")


def bom_destination(path: str | Path, output_format: str) -> Path:
    """Normalize a chosen BOM filename to the requested CSV/JSON format."""
    if output_format not in ("csv", "json"):
        raise ValueError("BOM files must be CSV or JSON.")
    destination = Path(path).expanduser()
    if destination.is_dir():
        raise ValueError("Choose a file, not a folder.")
    if not destination.name or destination.name.endswith(".") or "\x00" in str(destination):
        raise ValueError("Enter a filename.")
    suffix = destination.suffix.lower()
    if suffix == f".{output_format}":
        return destination
    if suffix in (".csv", ".json"):
        return destination.with_suffix(f".{output_format}")
    return destination.with_name(destination.name + f".{output_format}")


def save_bom(result: BomResult, path: str | Path, output_format: str, *,
             overwrite: bool = False, source: Path | None = None) -> Path:
    """Write a BOM as CSV or JSON atomically; never replace the source."""
    destination = bom_destination(path, output_format)
    check_destination(destination, source)
    if destination.exists() and not overwrite:
        raise ValueError(f"File already exists: {destination}")
    content = bom_csv(result) if output_format == "csv" else bom_json(result)
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        write_atomic(destination, content, overwrite=overwrite)
    except FileExistsError as exc:
        raise ValueError(f"File already exists: {destination}") from exc
    return destination


def export_source(source: str, path: Path, format_name: str, style: SchematicStyle,
                  *, overwrite: bool, spice: SpiceOptions | None = None,
                  foreground: str | None = None, optimize: bool = False) -> Path:
    data = parse_json(source)
    if format_name in ("bom-csv", "bom-json"):
        result = bom(data)
        write_atomic(path, bom_csv(result) if format_name == "bom-csv" else bom_json(result),
                     overwrite=overwrite)
    else:
        image = (ImageOptions(color=foreground or ink_for_style(style), style=style, optimize=optimize)
                 if format_name in ("svg", "png", "pdf") else None)
        export_netlist(data, output=path, output_format=format_name, image=image, spice=spice,
                       overwrite=overwrite)
    return path
