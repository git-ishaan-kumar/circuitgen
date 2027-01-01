"""Standalone HTML design reports for validated CircuitGen netlists.

The report is a single self-contained HTML document: the schematic is
embedded as inline SVG, styling is one inline ``<style>`` block, and there
are no scripts, images, fonts, links, or other external assets, so the file
works offline and can be archived or shared as-is. Output is deterministic
for a given netlist and options; no timestamp is embedded.

Every value that originates in the netlist or in caller-supplied options
(title, component values, part metadata, electrical findings) is escaped
before it reaches the document. The embedded SVG comes from the regular
rendering pipeline, which escapes its own labels; it is the only markup
inserted verbatim.

Electrical findings are the conservative checks from :mod:`circuitgen.erc`.
They do not simulate the circuit or guarantee that a physical build is safe.
"""
from __future__ import annotations

from decimal import Decimal
from html import escape
from typing import TYPE_CHECKING, Any, Mapping

if TYPE_CHECKING:
    from ._exports import ExportInput, ExportResult, ImageOptions

from ._bom import BomResult, BomRow, PartMetadata, _reference_key, build_bom
from ._version import __version__
from .engine import CircuitModel, make_svg_from_netlist
from .erc import ERCReport, check_model
from .export import SchematicStyle
from .values import normalize_netlist_values

DEFAULT_TITLE = "CircuitGen design report"
MAX_TITLE_LENGTH = 200
_SERIES = ("E6", "E12", "E24", "E96")

_CATEGORY_LABELS = {"items": "Item", "unknown": "Unknown", "excluded": "Excluded"}
_REASON_LABELS = {
    "virtual_or_reference": "Virtual or reference element",
    "ideal_source": "Ideal source",
    "marked_nonphysical": "Marked non-physical",
    "ambiguous_source": "Ambiguous physical status (source)",
    "unknown_physical_status": "Unknown physical status",
    "not_a_supported_passive": "No preferred-value suggestion for this type",
    "value_is_not_a_positive_passive_quantity":
        "No preferred-value suggestion for this value",
    "value_is_outside_suggestion_range":
        "Value outside the preferred-value suggestion range",
}
_METADATA_LABELS = (
    ("manufacturer", "Manufacturer"),
    ("part_number", "Part number"),
    ("footprint", "Footprint"),
    ("tolerance", "Tolerance"),
    ("rating", "Rating"),
)

_CSS = """
:root{color-scheme:light dark;--bg:#f4f5f7;--surface:#ffffff;--text:#1a1d21;
--muted:#5a6270;--border:#d5d9e0;--accent:#0b5cad;--error:#b3261e;
--warning:#8a5a00;--info:#0b5cad}
@media (prefers-color-scheme:dark){:root{--bg:#14171b;--surface:#1d2127;
--text:#e8eaed;--muted:#a3abb8;--border:#363d47;--accent:#7db8ec;
--error:#f2b8b5;--warning:#f5cf8a;--info:#7db8ec}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
line-height:1.5}
main{max-width:64rem;margin:0 auto;padding:2rem 1rem 3rem}
h1{font-size:1.75rem;line-height:1.2;margin:0 0 .5rem;overflow-wrap:anywhere}
h2{font-size:1.2rem;margin:0 0 .75rem}
section{background:var(--surface);border:1px solid var(--border);
border-radius:.5rem;padding:1.25rem;margin-top:1.25rem}
.summary{color:var(--muted);margin:0}
.schematic{background:#ffffff;border:1px solid var(--border);border-radius:.375rem;
padding:1rem;overflow-x:auto;text-align:center}
.schematic svg{max-width:100%;height:auto}
.table-wrap{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:.925rem}
th,td{border-bottom:1px solid var(--border);padding:.45rem .6rem;
text-align:left;vertical-align:top;overflow-wrap:anywhere}
thead th{border-bottom:2px solid var(--border);white-space:nowrap}
tbody tr:last-child th,tbody tr:last-child td{border-bottom:none}
.severity{font-weight:600;white-space:nowrap}
.sev-error{color:var(--error)}
.sev-warning{color:var(--warning)}
.sev-info{color:var(--info)}
.note{color:var(--muted)}
footer{color:var(--muted);font-size:.875rem;margin-top:1.5rem}
@media print{body{background:#ffffff}main{max-width:none;padding:0}
section{border:none;border-radius:0;padding:0 0 1rem;break-inside:avoid}
tr{break-inside:avoid}}
""".strip()


def validate_title(title: Any) -> str:
    """Return the stripped report title, or raise ValueError."""
    if not isinstance(title, str):
        raise ValueError("Report title must be a string.")
    title = title.strip()
    if not title:
        raise ValueError("Report title must not be empty.")
    if len(title) > MAX_TITLE_LENGTH:
        raise ValueError(f"Report title must be at most {MAX_TITLE_LENGTH} characters.")
    if any(ord(char) < 32 or ord(char) == 127 for char in title):
        raise ValueError("Report title must not contain control characters.")
    title.encode("utf-8")
    return title


def validate_series(series: Any) -> str | None:
    """Return the normalized preferred-value series name, or raise ValueError."""
    if series is None:
        return None
    if not isinstance(series, str) or series.upper() not in _SERIES:
        raise ValueError("Report series must be E6, E12, E24, or E96.")
    return series.upper()


def _text(value: Any) -> str:
    return escape(str(value), quote=True)


def _table(headers: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    """Build a table from pre-escaped cell markup; first cell is a row header."""
    head = "".join(f'<th scope="col">{_text(header)}</th>' for header in headers)
    body = []
    for row in rows:
        cells = [f'<th scope="row">{row[0]}</th>']
        cells.extend(f"<td>{cell}</td>" for cell in row[1:])
        body.append("<tr>" + "".join(cells) + "</tr>")
    return ('<div class="table-wrap"><table><thead><tr>' + head
            + "</tr></thead><tbody>" + "".join(body) + "</tbody></table></div>")


def _component_rows(model: CircuitModel) -> list[tuple[str, ...]]:
    rows = []
    for cid in sorted(model.components, key=_reference_key):
        component = model.components[cid]
        pins = ", ".join(
            f"{_text(pin)} &rarr; {_text(component.pins[pin])}"
            if pin in component.pins else f"{_text(pin)} &rarr; (unconnected)"
            for pin in model.symbols[cid].pin_names
        )
        rows.append((_text(cid), _text(component.kind), _text(component.value), pins))
    return rows


def _bom_details(row: BomRow) -> str:
    details = []
    for field, label in _METADATA_LABELS:
        value = getattr(row.metadata, field)
        if value is not None:
            details.append(f"{label}: {_text(value)}")
    if row.nominal_value is not None:
        details.append(f"Nominal: {_text(row.nominal_value)} {_text(row.unit or '')}".rstrip())
    if row.suggestion is not None:
        deviation = f"{Decimal(row.suggestion.deviation_percent):+f}"
        details.append(
            f"{_text(row.suggestion.series)} suggestion: "
            f"{_text(row.suggestion.value)} {_text(row.unit or '')} "
            f"({_text(deviation)}%)".replace("  ", " ")
        )
    for reason in (row.reason, row.suggestion_reason):
        if reason:
            details.append(_text(_REASON_LABELS.get(reason, reason)))
    return "; ".join(details) if details else "&mdash;"


def _bom_rows(result: BomResult) -> list[tuple[str, ...]]:
    rows = []
    for category in ("items", "unknown", "excluded"):
        for row in getattr(result, category):
            references = ", ".join(_text(item.reference) for item in row.components)
            if len(row.components) == 1:
                values = _text(row.components[0].value)
            else:
                values = "; ".join(
                    f"{_text(item.reference)}: {_text(item.value)}"
                    for item in row.components
                )
            rows.append((
                references,
                _text(_CATEGORY_LABELS[category]),
                _text(row.kind),
                str(row.quantity),
                values,
                _bom_details(row),
            ))
    return rows


def _erc_section(report: ERCReport) -> str:
    summary = (
        f"{len(report.errors)} error(s), {len(report.warnings)} warning(s), "
        f"{len(report.infos)} info message(s)."
    )
    if not report.issues:
        body = '<p class="note">No issues detected by the implemented checks.</p>'
    else:
        rows = []
        for issue in report.issues:
            severity = _text(issue.severity)
            rows.append((
                f'<span class="severity sev-{severity}">{_text(issue.severity.title())}</span>',
                _text(issue.code),
                _text(", ".join(issue.refs)) if issue.refs else "&mdash;",
                _text(issue.message),
                _text(issue.suggestion) if issue.suggestion else "&mdash;",
            ))
        body = _table(("Severity", "Code", "References", "Finding", "Suggestion"), rows)
    return (
        "<section><h2>Electrical rule checks</h2>"
        f'<p class="note">{_text(summary)} These conservative checks do not '
        "simulate the circuit or guarantee that a physical build is safe.</p>"
        + body + "</section>"
    )


def _net_rows(model: CircuitModel) -> list[tuple[str, ...]]:
    return [
        (_text(name), str(len(pins)), _text(", ".join(pins)))
        for name, pins in sorted(model.nets.items())
    ]


def build_html_report(
    data: dict[str, Any],
    model: CircuitModel,
    *,
    title: str = DEFAULT_TITLE,
    series: str | None = None,
    metadata: Mapping[str, PartMetadata] | None = None,
    optimize: bool = False,
    color: str = "#000000",
    style: SchematicStyle | None = None,
) -> str:
    """Build a standalone HTML design report for a validated netlist.

    ``data`` is the original netlist dictionary (used for original BOM
    values) and ``model`` its validated form. Raises ValueError for an
    invalid title, series, or part metadata, and CircuitError when the
    schematic cannot be drawn; a report is never emitted without its
    schematic.
    """
    title = validate_title(title)
    series = validate_series(series)
    bom = build_bom(data, metadata=metadata, series=series)
    report = check_model(model)
    svg = make_svg_from_netlist(
        normalize_netlist_values(data), optimize=optimize, color=color)
    if style is not None:
        svg = style.apply(svg)

    summary = (
        f"{len(model.components)} component(s) &middot; {len(model.nets)} net(s) "
        f"&middot; ERC: {len(report.errors)} error(s), "
        f"{len(report.warnings)} warning(s), {len(report.infos)} info message(s)"
    )
    sections = [
        f"<header><h1>{_text(title)}</h1>"
        f'<p class="summary">{summary}</p></header>',
        '<section><h2>Schematic</h2><div class="schematic">' + svg + "</div></section>",
        "<section><h2>Components</h2>" + _table(
            ("Reference", "Type", "Value", "Pin connections"),
            _component_rows(model)) + "</section>",
        "<section><h2>Bill of materials</h2>"
        '<p class="note">Physical items, components of unknown physical status, '
        "and excluded ideal or virtual elements are listed together with their "
        "status. Original values are preserved.</p>" + _table(
            ("References", "Status", "Type", "Qty", "Values", "Details"),
            _bom_rows(bom)) + "</section>",
        _erc_section(report),
        "<section><h2>Nets</h2>" + _table(
            ("Net", "Pins", "Connected pins"), _net_rows(model)) + "</section>",
        f"<footer><p>Generated by CircuitGen {_text(__version__)}. "
        "This standalone report embeds its schematic and styling and loads no "
        "external assets. Review the circuit, component ratings, and physical "
        "pinouts before building it.</p></footer>",
    ]
    return (
        "<!doctype html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta http-equiv="Content-Security-Policy" '
        'content="default-src \'none\'; style-src \'unsafe-inline\'">\n'
        f"<title>{_text(title)}</title>\n<style>\n{_CSS}\n</style>\n</head>\n"
        "<body>\n<main>\n" + "\n".join(sections) + "\n</main>\n</body>\n</html>\n"
    )


def serialize(source: ExportInput, image: ImageOptions | None = None) -> ExportResult:
    """Encode an ExportInput as an HTML report ExportResult."""
    from ._exports import ExportResult, ImageOptions, ReportOptions

    image = image or ImageOptions()
    options = source.report or ReportOptions()
    content = build_html_report(
        source.data,
        source.model,
        title=options.title,
        series=options.series,
        metadata=options.metadata,
        optimize=image.optimize,
        color=image.color,
        style=image.style,
    )
    return ExportResult("html", content)
