"""Circuit-only ngspice 44.2 decks from structurally validated netlists.

The serializer emits no analysis commands. Add analysis to a copy in the
simulator. There is no support for external models, directives or waveforms.

R, C and L use a,b order, with positive values in ohms, farads and henries.
Battery and DC voltage sources use p,n order and signed volts. For ac_source
supply a positive voltage magnitude and an explicit phase in degrees per ID
in SpiceOptions.ac_phase_degrees. This specifies a small signal at zero DC
bias. The reference must be selected by net name or connected ground markers
that all agree. Only that net becomes 0. Reference markers emit no device.

Bare numbers use base units. Supported unit suffixes are Ω, Ω, ohm, ohms, R,
F, H, V and DC-only VDC. Scale prefixes are f (with unit), p, n, u/µ/μ, m,
k/K, M/meg, G and T. Resistors also accept 4k7, 2R2 and similar notation.
CircuitGen M is mega and m is milli. Emit scientific notation because raw
ngspice interprets M as milli. Values are parsed before display normalization.
"""
from __future__ import annotations

from collections import Counter
from decimal import Decimal, InvalidOperation
import math
import re

from ._exports import ExportDiagnostic, ExportError, ExportInput, ExportResult, SpiceOptions
from .engine import CircuitModel, Component


_PREFIX = {"resistor": "R", "capacitor": "C", "inductor": "L",
           "battery": "V", "dc_source": "V", "ac_source": "V"}
_MODELED = {"diode", "led", "npn", "pnp", "nmos", "pmos", "opamp", "ne555"}
_UNITS = {"R": ("Ω", "Ω", "ohm", "ohms", "R"), "C": ("F",), "L": ("H",), "V": ("V", "VDC")}
_SCALE = {"": 0, "f": -15, "p": -12, "n": -9, "u": -6, "µ": -6, "μ": -6,
          "m": -3, "k": 3, "K": 3, "M": 6, "G": 9, "T": 12, "meg": 6}
_QUANTITY = re.compile(r"([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)\s*([a-zA-ZΩΩµμ]*)")
_RKM = re.compile(r"([0-9]+)([RkKMm])([0-9]+)(Ω|Ω|ohms?)?")


def _quantity(text: str, prefix: str) -> Decimal:
    """Parse CircuitGen notation, never a SPICE expression or a display substring."""
    text = text.strip()
    rkm = _RKM.fullmatch(text) if prefix == "R" else None
    if rkm:
        whole, marker, fraction, _ = rkm.groups()
        number = f"{whole}.{fraction}"
        scale = "" if marker == "R" else marker
    else:
        match = _QUANTITY.fullmatch(text)
        if not match:
            raise ValueError("expected a single numeric quantity")
        number, suffix = match.groups()
        scale = suffix
        for unit in _UNITS[prefix]:
            if suffix.endswith(unit):
                scale = suffix[:-len(unit)]
                break
        if suffix == "f":
            raise ValueError("ambiguous f suffix, specify a unit such as F or fF")
        if scale.lower() == "meg":
            scale = "meg"
        if scale not in _SCALE:
            raise ValueError(f"expected {_UNITS[prefix][0]} or a compatible scale suffix")
    # Shift the exponent without rounding the original significant digits.
    sign, digits, exponent = Decimal(number).as_tuple()
    value = Decimal((sign, digits, exponent + _SCALE[scale]))
    magnitude = float(value)
    if not math.isfinite(magnitude) or (value and not magnitude):
        raise ValueError("quantity outside the simulator's numeric range")
    if prefix != "V" and value <= 0:
        raise ValueError("passive components require a positive value")
    return value if value else Decimal(0)


def _value(part: Component, raw: str, options: SpiceOptions) -> str:
    if not raw.strip():
        raise ExportError(ExportDiagnostic("missing_field", f"{part.cid} needs a value.",
                                           component=part.cid, field="value"))
    try:
        if part.kind == "ac_source" and raw.strip().endswith("VDC"):
            raise ValueError("expected a small-signal voltage magnitude")
        value = _quantity(raw, _PREFIX[part.kind])
        if part.kind == "ac_source" and value <= 0:
            raise ValueError("AC magnitude must be positive")
    except (ValueError, InvalidOperation) as exc:
        raise ExportError(ExportDiagnostic("invalid_value", f"{part.cid}: {exc}.",
                                           component=part.cid, field="value")) from exc
    if part.kind == "ac_source":
        if part.cid not in options.ac_phase_degrees:
            raise ExportError(ExportDiagnostic(
                "missing_field", f"Specify a small-signal phase in degrees for {part.cid}.",
                component=part.cid, field="ac_phase_degrees"))
        phase = options.ac_phase_degrees[part.cid]
        if type(phase) not in (float, int) or not math.isfinite(float(Decimal(phase))):
            raise ExportError(ExportDiagnostic(
                "invalid_option", f"Expected a finite phase in degrees for {part.cid}.",
                component=part.cid, field="ac_phase_degrees"))
        return f"DC 0 AC {value:E} {phase}"
    if part.kind in ("battery", "dc_source"):
        return f"DC {value:E}"
    return f"{value:E}"


def _reference(model: CircuitModel, options: SpiceOptions) -> str:
    reference = options.reference_net
    if reference is not None and (not isinstance(reference, str) or reference not in model.nets):
        raise ExportError(ExportDiagnostic("invalid_reference", "Select an existing reference net.",
                                           field="reference_net"))
    for cid, part in model.components.items():
        if part.kind != "ground":
            continue
        if len(model.symbols[cid].pins) != 1 or len(part.pins) != 1:
            raise ExportError(ExportDiagnostic(
                "invalid_reference", f"Ground {cid} needs one connected pin.", component=cid))
        net = next(iter(part.pins.values()))
        if reference is not None and reference != net:
            raise ExportError(ExportDiagnostic(
                "invalid_reference", f"Ground {cid} on {net} conflicts with reference {reference}.",
                component=cid, net=net))
        reference = net
    if reference is None:
        raise ExportError(ExportDiagnostic(
            "missing_field", "Select reference_net or connect a ground component.", field="reference_net"))
    return reference


def _diagnostics(nodes: dict[str, str], edges: dict[str, set[str]],
                 terminals: Counter[str]) -> tuple[ExportDiagnostic, ...]:
    # Capacitors are open at DC. This reachability check does not prove convergence.
    reached = set()
    pending = ["0"]
    while pending:
        node = pending.pop()
        if node not in reached:
            reached.add(node)
            pending.extend(edges[node] - reached)
    warnings = []
    for net, node in nodes.items():
        if not terminals[node]:
            raise ExportError(ExportDiagnostic(
                "invalid_connection", f"Net {net} has no device terminals.", net=net))
        if node not in reached:
            warnings.append(ExportDiagnostic(
                "floating_net", f"No DC path from {net} to the reference.", net=net))
        if node != "0" and terminals[node] == 1:
            warnings.append(ExportDiagnostic(
                "dangling_net", f"Only one device terminal on {net}.", net=net))
    return tuple(warnings)


def serialize(source: ExportInput) -> ExportResult:
    model = source.model
    options = source.spice or SpiceOptions()
    if not isinstance(options.ac_phase_degrees, dict) or any(
        cid not in model.components or model.components[cid].kind != "ac_source"
        for cid in options.ac_phase_degrees
    ):
        raise ExportError(ExportDiagnostic(
            "invalid_option", "Phase settings must name AC voltage sources.", field="ac_phase_degrees"))

    parts = sorted(model.components.values(), key=lambda part: part.cid)
    for part in parts:
        if part.kind in _MODELED:
            raise ExportError(ExportDiagnostic(
                "missing_model", f"{part.cid} needs a verified {part.kind} model. "
                "Model-based devices are not supported in this exporter.", component=part.cid))
        if part.kind not in _PREFIX and part.kind != "ground":
            raise ExportError(ExportDiagnostic(
                "unsupported_component", f"SPICE export does not support {part.kind} ({part.cid}).",
                component=part.cid))

    reference = _reference(model, options)
    nodes = {reference: "0"}
    for net in sorted(model.nets):
        if net != reference:
            nodes[net] = str(len(nodes))

    # Never interpolate user IDs, labels, or directives into simulator input.
    raw = {row["id"]: row["value"] for row in source.data["components"]}
    lines = ["CircuitGen"]
    devices = {}
    counts = Counter()
    edges = {node: set() for node in nodes.values()}
    terminals = Counter()
    for part in parts:
        if part.kind == "ground":
            continue
        prefix = _PREFIX[part.kind]
        pins = ("p", "n") if prefix == "V" else ("a", "b")
        for pin in pins:
            if pin not in part.pins:
                raise ExportError(ExportDiagnostic(
                    "invalid_connection", f"Connect {part.cid}.{pin} before export.",
                    component=part.cid, pin=pin))
        first, second = (nodes[part.pins[pin]] for pin in pins)
        if first == second:
            raise ExportError(ExportDiagnostic(
                "invalid_connection", f"Both pins of {part.cid} share a net.",
                component=part.cid, net=part.pins[pins[0]]))
        if prefix != "C":
            edges[first].add(second)
            edges[second].add(first)
        terminals.update((first, second))
        counts[prefix] += 1
        devices[part.cid] = f"{prefix}{counts[prefix]}"
        value = _value(part, raw[part.cid], options)
        lines.append(f"{devices[part.cid]} {first} {second} {value}")
    warnings = _diagnostics(nodes, edges, terminals)
    lines.append(".end")
    return ExportResult("spice", "\n".join(lines) + "\n", warnings,
                        device_map=devices, net_map=nodes)
