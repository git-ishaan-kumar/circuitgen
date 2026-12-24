"""Editable single-sheet KiCad schematics (20250114, tested with KiCad 10).

Original CircuitGen symbols are embedded in lib_symbols. KiCad can open,
edit and resave the sheet without installing a library. ERC can report
lib_symbol_issues because CircuitGen is not in the library table. Updating
symbols from a library requires a separate matching library.

The _PARTS table defines the supported subset and logical pin numbering.
Pins use passive electrical types. No package pinout, footprint, part
number, power flags or simulation model is inferred. Review these before
PCB design. Unsupported kinds fail before layout. Remapped references
retain the input ID as a hidden CircuitGen_ID field. Single-sheet labels
keep net names verbatim (KiCad prefixes local names with / in XML).

Format: https://dev-docs.kicad.org/en/file-formats/sexpr-schematic/
"""
from __future__ import annotations

from dataclasses import replace
from itertools import pairwise
import json
import math
import re
from uuid import NAMESPACE_URL, uuid5

from ._exports import ExportDiagnostic, ExportError, ExportInput, ExportResult
from .engine import CircuitModel
from .routing import RoutedCircuit, route_model, verify_display_connectivity
from .symbols import SymbolSpec, pin_positions

# Prefix and logical pin names in KiCad number order. Diodes use K=1, A=2.
_PARTS = {
    "resistor": ("R", "ab"), "capacitor": ("C", "ab"), "inductor": ("L", "ab"),
    "diode": ("D", "ba"), "led": ("D", "ba"), "switch": ("SW", "ab"),
    "battery": ("BT", "pn"), "dc_source": ("V", "pn"), "ac_source": ("V", "pn"),
    "npn": ("Q", "BCE"),
}
_STROKE = "(stroke (width 0.254) (type default)) (fill (type none))"
_FONT = "(font (size 1.0 1.0))"


def _mm(units: float) -> str:
    return f"{units * 2.54:.5f}".rstrip("0").rstrip(".")


def _xy(x: float, y: float) -> str:
    return f"{_mm(x)} {_mm(y)}"


def _line(*points) -> str:
    pts = " ".join(f"(xy {_xy(x, y)})" for x, y in points)
    return f"(polyline (pts {pts}) {_STROKE})"


def _graphics(kind: str) -> str:
    """Library coordinates use positive Y upwards. Leads end one unit from center."""
    if kind == "resistor":
        return _line((-1, 0), (-.75, .45), (-.25, -.45), (.25, .45), (.75, -.45), (1, 0))
    if kind == "capacitor":
        return "\n".join(_line((s, 0), (s*.2, 0)) + _line((s*.2, -.75), (s*.2, .75))
                         for s in (-1, 1))
    if kind == "inductor":
        return "\n".join(
            f"(arc (start {_xy(x, 0)}) (mid {_xy(x+.25, .25)}) (end {_xy(x+.5, 0)}) {_STROKE})"
            for x in (-1, -.5, 0, .5))
    if kind in ("diode", "led"):
        body = (_line((-1, 0), (1, 0)) + _line((-.5, .55), (.5, 0), (-.5, -.55), (-.5, .55))
                + _line((.5, .55), (.5, -.55)))
        if kind == "led":
            for x in (-.2, .28):
                body += _line((x, .46), (x+.4, .86), (x+.2, .86))
                body += _line((x+.4, .86), (x+.4, .66))
        return body
    if kind == "switch":
        return (_line((-1, 0), (-.65, 0), (.6, .65)) + _line((.65, 0), (1, 0))
                + "".join(f"(circle (center {_xy(x, 0)}) (radius 0.254) {_STROKE})"
                          for x in (-.65, .65)))
    if kind == "battery":
        return (_line((0, 1), (0, .2)) + _line((-1, .2), (1, .2))
                + _line((0, -1), (0, -.2)) + _line((-.5, -.2), (.5, -.2)))
    if kind == "npn":
        return (_line((-1, 0), (-.4, 0)) + _line((-.4, 1), (-.4, -1))
                + _line((1, 1), (-.4, .3)) + _line((-.4, -.3), (1, -1))
                + _line((.48, -.97), (1, -1), (.7, -.55)))
    circle = f"(circle (center 0 0) (radius 2.54) {_STROKE})"
    if kind == "dc_source":
        return (circle + _line((-.25, .45), (.25, .45)) + _line((0, .2), (0, .7))
                + _line((-.25, -.45), (.25, -.45)))
    if kind == "ac_source":
        return circle + _line(*[(i/10, .35*math.sin(i*math.pi/7)) for i in range(-7, 8)])
    raise ValueError(f"Missing KiCad geometry for {kind}")


def _library(symbol: SymbolSpec) -> str:
    kind = symbol.kind
    prefix, order = _PARTS[kind]
    pins = []
    for pin in symbol.pins:
        if abs(pin.y) == 2:
            angle = 270 if pin.y < 0 else 90
        else:
            angle = 0 if pin.x < 0 else 180
        number = order.index(pin.name) + 1
        pins.append(f'(pin passive line (at {_xy(pin.x, -pin.y)} {angle}) (length 2.54) '
                    f'(name "{pin.name}" (effects {_FONT})) (number "{number}" (effects {_FONT})))')
    return f'''(symbol "CircuitGen:{kind}"
      (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes))
      (exclude_from_sim yes) (in_bom yes) (on_board yes)
      (property "Reference" "{prefix}" (at 0 7.62 0) (effects {_FONT}))
      (property "Value" "{kind}" (at 0 -7.62 0) (effects {_FONT}))
      (symbol "{kind}_0_1" {_graphics(kind)})
      (symbol "{kind}_1_1" {" ".join(pins)}))'''


def _layout(model: CircuitModel) -> RoutedCircuit:
    # Select orientations with the normal router. Snap centers, never independent
    # wire ends, and route again so all tracks land on KiCad's 1.27 mm grid.
    routed = route_model(model)
    placement = routed.placement
    moved = {}
    for cid, item in placement.symbols.items():
        x, y = round(item.x*2)/2, round(item.y*2)/2
        positions = pin_positions(model.symbols[cid], x, y, item.rotation, item.mirror)
        moved[cid] = replace(item, x=x, y=y, pin_positions=positions)
    if moved != placement.symbols:
        routed = route_model(model, replace(placement, symbols=moved))
    verify_display_connectivity(model, routed)
    return routed


def _references(model: CircuitModel) -> dict[str, str]:
    refs = {}
    used = set()
    for cid, part in model.components.items():
        if part.kind not in _PARTS:
            raise ExportError(ExportDiagnostic("unsupported_component",
                              f"No KiCad mapping for {cid} ({part.kind}).", component=cid))
        if re.fullmatch("[A-Za-z]+[1-9][0-9]{0,7}", cid) and cid.upper() not in used:
            refs[cid] = cid
            used.add(cid.upper())
    for cid, part in model.components.items():
        if cid not in refs:
            prefix = _PARTS[part.kind][0]
            number = 1
            while f"{prefix}{number}" in used:
                number += 1
            refs[cid] = f"{prefix}{number}"
            used.add(refs[cid])
    return refs


def _segments(paths, junctions):
    # Split a compressed trunk at its own branch points only. A crossing
    # between different nets must remain inside both unsplit segments.
    for path in paths:
        for a, b in pairwise(path):
            lo, hi = sorted((a, b))
            cuts = [p for p in junctions if lo < p < hi and
                    (a[0] == b[0] == p[0] or a[1] == b[1] == p[1])]
            yield from pairwise([lo, *sorted(cuts), hi])


def _sheet(routed: RoutedCircuit) -> tuple[int, int, str]:
    """Translate into positive coordinates with clearance for the sheet frame."""
    points = [p for paths in routed.paths.values() for path in paths for p in path]
    for item in routed.placement.symbols.values():
        for sign in (-1, 1):
            points.append((item.x + sign*item.half_width, item.y + sign*item.half_height))
    xs, ys = zip(*points)
    width = math.ceil(max(xs)) - math.floor(min(xs))
    height = math.ceil(max(ys)) - math.floor(min(ys))
    ox, oy = 15 - math.floor(min(xs)), 15 - math.floor(min(ys))
    # Reserve extra space below the circuit for the KiCad title block.
    paper = f'(paper "User" {_xy(max(116, width+30), max(82, height+55))})'
    return ox, oy, paper


def serialize(source: ExportInput) -> ExportResult:
    model = source.model
    refs = _references(model)
    routed = _layout(model)
    items = routed.placement.symbols
    values = {row["id"]: row["value"] for row in source.data["components"]}
    # A value edit or JSON reordering should not change sheet and device IDs.
    identity = (sorted((cid, part.kind) for cid, part in model.components.items()),
                sorted((name, sorted(pins)) for name, pins in model.nets.items()))
    root = uuid5(NAMESPACE_URL, "circuitgen:" + json.dumps(identity))
    ox, oy, paper = _sheet(routed)

    def uid(key: str) -> str:
        return f'(uuid "{uuid5(root, key)}")'

    def point(p: tuple[float, float]) -> str:
        return _xy(p[0]+ox, p[1]+oy)

    lines = ['(kicad_sch (version 20250114) (generator "circuitgen")',
             f'(uuid "{root}")', paper, '(lib_symbols']
    libraries = {s.kind: s for s in model.symbols.values()}
    lines.extend(_library(s) for s in libraries.values())
    lines.append(")")

    for net, paths in routed.paths.items():
        junctions = routed.junctions[net]
        segments = list(_segments(paths, junctions))
        for i, (a, b) in enumerate(segments):
            lines.append(f'(wire (pts (xy {point(a)}) (xy {point(b)})) '
                         f'(stroke (width 0) (type default)) {uid(f"wire:{net}:{i}")})')
        for i, p in enumerate(junctions):
            lines.append(f'(junction (at {point(p)}) (diameter 0) (color 0 0 0 0) '
                         f'{uid(f"junction:{net}:{i}")})')
        if segments:
            a, b = max(segments, key=lambda pair: math.dist(*pair))
            anchor, angle = (a, 0) if a[1] == b[1] else (b, 90)
        else:
            cid, pin = model.nets[net][0].split(".")
            anchor, angle = items[cid].pin_positions[pin], 0
        lines.append(f'(label "{net}" (at {point(anchor)} {angle}) '
                     f'(effects {_FONT} (justify left bottom)) {uid("label:"+net)})')

    for cid, item in items.items():
        kind = model.components[cid].kind
        ref = refs[cid]
        angle = -item.rotation % 360
        # CircuitGen reflects local X before rotating. KiCad mirrors in sheet
        # coordinates after rotation, so a quarter-turn swaps the mirror axis.
        mirror = ""
        if item.mirror:
            mirror = "(mirror x)" if angle % 180 else "(mirror y)"
        lines.append(f'(symbol (lib_id "CircuitGen:{kind}") (at {point((item.x, item.y))} {angle}) '
                     f'{mirror} (unit 1) (exclude_from_sim yes) (in_bom yes) (on_board yes) '
                     f'{uid("symbol:"+cid)}')
        for key, text, dx, dy in (
            ("Reference", ref, item.title_x, item.title_y),
            ("Value", values[cid], item.value_x, item.value_y),
        ):
            pos = point((item.x+dx, item.y+dy))
            justify = {"start": "(justify left)", "end": "(justify right)"}.get(item.label_anchor, "")
            lines.append(f'(property "{key}" {json.dumps(text, ensure_ascii=False)} '
                         f'(at {pos} {angle % 180}) (effects {_FONT} {justify}))')
        if cid != ref:
            lines.append(f'(property "CircuitGen_ID" "{cid}" (at {point((item.x, item.y))} 0) '
                         f'(effects {_FONT} (hide yes)))')
        for i in range(1, len(_PARTS[kind][1])+1):
            lines.append(f'(pin "{i}" {uid(f"pin:{cid}:{i}")})')
        lines.append(f'(instances (project "" (path "/{root}" (reference "{ref}") (unit 1)))))')
    lines.append('(sheet_instances (path "/" (page "1"))) (embedded_fonts no))')
    return ExportResult("kicad", "\n".join(lines)+"\n", device_map=refs,
                        net_map={net: net for net in model.nets})
