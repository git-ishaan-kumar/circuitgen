"""Circuit-only ngspice 44.2 decks from structurally validated netlists.

The serializer emits no analysis commands. Add analysis to a copy in the
simulator. Model bindings can refer to explicitly supplied trusted libraries.
Netlist values are never interpreted as directives or waveforms.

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

from ._exports import ExportDiagnostic, ExportError, ExportInput, ExportResult, SpiceModel, SpiceOptions
from .engine import CircuitModel, Component


_PREFIX = {"resistor": "R", "capacitor": "C", "inductor": "L",
           "battery": "V", "dc_source": "V", "ac_source": "V", "current_source": "I"}
_MODELED = {"diode", "led", "npn", "pnp", "nmos", "pmos", "opamp", "ne555"}
_UNITS = {"R": ("Ω", "Ω", "ohm", "ohms", "R"), "C": ("F",), "L": ("H",),
          "V": ("V", "VDC"), "I": ("A",)}
_MODEL_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
_MODEL_ARITY = {"D": (2,), "Q": (3, 4), "M": (4,)}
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
    if prefix in ("R", "C", "L") and value <= 0:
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
    if part.kind in ("battery", "dc_source", "current_source"):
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
                 terminals: Counter[str], *, modeled: bool = False) -> tuple[ExportDiagnostic, ...]:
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
                "floating_net",
                (f"No DC path from {net} to the reference through known ideal elements. "
                 "Check model connectivity in the simulator." if modeled
                 else f"No DC path from {net} to the reference."), net=net))
        if node != "0" and terminals[node] == 1:
            warnings.append(ExportDiagnostic(
                "dangling_net", f"Only one device terminal on {net}.", net=net))
    return tuple(warnings)


def _validate_bindings(model: CircuitModel, options: SpiceOptions) -> None:
    def invalid(message: str, cid: str | None = None, field: str = "models") -> ExportError:
        return ExportError(ExportDiagnostic("invalid_option", message, component=cid, field=field))

    if not isinstance(options.libraries, tuple) or any(
        not isinstance(path, str) or not path.strip() or len(path) > 1024
        or any(not 32 <= ord(char) <= 126 or char == '"' for char in path)
        or path.endswith("\\") for path in options.libraries
    ):
        raise invalid("Provide quoted-safe ASCII SPICE library paths.", field="libraries")
    if not isinstance(options.models, dict):
        raise invalid("SPICE models must map component IDs to bindings.")
    if options.models and not options.libraries:
        raise invalid("Supply a trusted SPICE library for model bindings.", field="libraries")
    for cid, binding in options.models.items():
        if cid not in model.components or model.components[cid].kind == "ground":
            raise invalid("Model bindings must name existing non-ground components.")
        if (not isinstance(binding, SpiceModel) or not isinstance(binding.name, str)
                or not _MODEL_NAME.fullmatch(binding.name)
                or not isinstance(binding.primitive, str) or binding.primitive not in ("D", "Q", "M", "X")
                or not isinstance(binding.pins, tuple) or not 1 <= len(binding.pins) <= 128
                or any(not isinstance(pin, str) for pin in binding.pins)):
            raise invalid(f"Invalid SPICE model binding for {cid}.", cid)
        if binding.primitive != "X" and len(binding.pins) not in _MODEL_ARITY[binding.primitive]:
            raise invalid(f"Wrong terminal count for {binding.primitive} model on {cid}.", cid)
        if set(binding.pins) != set(model.symbols[cid].pin_names):
            raise invalid(f"Model binding for {cid} must cover every logical pin.", cid)
        if cid in options.ac_phase_degrees:
            raise invalid(f"AC phase cannot be applied to a model-bound source ({cid}).", cid)


def serialize(source: ExportInput) -> ExportResult:
    model = source.model
    options = source.spice or SpiceOptions()
    if not isinstance(options.ac_phase_degrees, dict) or any(
        cid not in model.components or model.components[cid].kind != "ac_source"
        for cid in options.ac_phase_degrees
    ):
        raise ExportError(ExportDiagnostic(
            "invalid_option", "Phase settings must name AC voltage sources.", field="ac_phase_degrees"))
    _validate_bindings(model, options)

    parts = sorted(model.components.values(), key=lambda part: part.cid)
    for part in parts:
        if part.cid in options.models:
            continue
        if part.kind in _MODELED:
            raise ExportError(ExportDiagnostic(
                "missing_model", f"{part.cid} needs a verified {part.kind} model. "
                "Supply an explicit model binding and library.", component=part.cid))
        if part.kind not in _PREFIX and part.kind != "ground":
            raise ExportError(ExportDiagnostic(
                "unsupported_component",
                f"SPICE export needs a subcircuit binding for {part.kind} ({part.cid}).",
                component=part.cid))

    reference = _reference(model, options)
    nodes = {reference: "0"}
    for net in sorted(model.nets):
        if net != reference:
            nodes[net] = str(len(nodes))

    # Only explicit, validated export options can supply a model name or include.
    raw = {row["id"]: row["value"] for row in source.data["components"]}
    lines = ["CircuitGen", *(f'.include "{path}"' for path in dict.fromkeys(options.libraries))]
    devices = {}
    counts = Counter()
    edges = {node: set() for node in nodes.values()}
    terminals = Counter()
    for part in parts:
        if part.kind == "ground":
            continue
        binding = options.models.get(part.cid)
        prefix = binding.primitive if binding else _PREFIX[part.kind]
        pins = binding.pins if binding else ("p", "n") if prefix in ("I", "V") else ("a", "b")
        for pin in pins:
            if pin not in part.pins:
                raise ExportError(ExportDiagnostic(
                    "invalid_connection", f"Connect {part.cid}.{pin} before export.",
                    component=part.cid, pin=pin))
        connected = tuple(nodes[part.pins[pin]] for pin in pins)
        if binding is None and connected[0] == connected[1]:
            raise ExportError(ExportDiagnostic(
                "invalid_connection", f"Both pins of {part.cid} share a net.",
                component=part.cid, net=part.pins[pins[0]]))
        if binding is None and prefix not in ("C", "I"):
            first, second = connected
            edges[first].add(second)
            edges[second].add(first)
        terminals.update(connected)
        counts[prefix] += 1
        devices[part.cid] = f"{prefix}{counts[prefix]}"
        value = binding.name if binding else _value(part, raw[part.cid], options)
        lines.append(f"{devices[part.cid]} {' '.join(connected)} {value}")
    warnings = _diagnostics(nodes, edges, terminals, modeled=bool(options.models))
    lines.append(".end")
    return ExportResult("spice", "\n".join(lines) + "\n", warnings,
                        device_map=devices, net_map=nodes)
