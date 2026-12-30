"""Desktop export adapters using CircuitGen's existing encoders."""
from pathlib import Path

from circuitgen import ImageOptions, SchematicStyle, SpiceOptions, bom, bom_csv, bom_json, export_netlist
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
