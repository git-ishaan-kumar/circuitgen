"""DC operating-point analysis by modified nodal analysis (MNA).

The solver is deterministic and offline. It models ideal resistors,
independent DC voltage sources (``battery`` and ``dc_source``), independent
DC current sources, capacitors as open circuits, and inductors as shorts
(a 0 V branch) at DC steady state. Every other component type -- diodes,
LEDs, transistors, op-amps, switches, lamps, fuses, AC sources, and custom
parts -- is rejected with an explicit unsupported-component error rather
than approximated, because the netlist carries no device model parameters
for them.

Current directions follow the SPICE export convention: a voltage or current
source current flows from its ``p`` terminal to its ``n`` terminal through
the source, so a source supplying power reports a negative branch current.
Resistor, capacitor, and inductor currents flow from ``a`` to ``b``.

The reference (0 V) net is the net connected to a ``ground`` component, or
the net named by ``reference_net``. As elsewhere in CircuitGen, a net merely
named ``GND`` is only a label and does not by itself establish a reference.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from .engine import CircuitError, validate_model
from .values import parse_component_quantity

_VOLTAGE_SOURCES = frozenset(("battery", "dc_source"))
# kind -> (first pin, second pin, expected unit, value must be positive)
_TWO_TERMINAL = {
    "resistor": ("a", "b", "Ω", True),
    "capacitor": ("a", "b", "F", True),
    "inductor": ("a", "b", "H", True),
    "battery": ("p", "n", "V", False),
    "dc_source": ("p", "n", "V", False),
    "current_source": ("p", "n", "A", False),
}
# Kinds that provide a DC conduction path for floating-net detection.
# Capacitors are open and current sources have infinite impedance at DC.
_CONDUCTIVE = frozenset(("resistor", "inductor")) | _VOLTAGE_SOURCES


class DcAnalysisError(CircuitError):
    """A netlist cannot be solved for a DC operating point.

    ``code`` is a stable machine-readable category; the message is the
    human-readable explanation.
    """

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class DcComponentCurrent:
    """Current through one component, in amperes.

    Direction is ``a`` to ``b`` for resistors, capacitors, and inductors,
    and ``p`` to ``n`` through the source for voltage and current sources.
    """

    reference: str
    kind: str
    current: float


@dataclass(frozen=True)
class DcOperatingPointResult:
    """Solved DC operating point.

    ``node_voltages`` maps every net name to its voltage in volts relative
    to ``reference_net`` (which is 0.0). ``branch_currents`` maps each
    voltage source and inductor reference to its MNA branch current in
    amperes. ``component_currents`` covers every non-ground component.
    """

    reference_net: str
    node_voltages: dict[str, float]
    branch_currents: dict[str, float]
    component_currents: tuple[DcComponentCurrent, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "reference_net": self.reference_net,
            "node_voltages": dict(self.node_voltages),
            "branch_currents": dict(self.branch_currents),
            "component_currents": [
                {"reference": entry.reference, "kind": entry.kind,
                 "current_a": entry.current}
                for entry in self.component_currents
            ],
        }

    def format_text(self) -> str:
        lines = [f"DC operating point (reference: {self.reference_net})",
                 "Node voltages:"]
        width = max((len(name) for name in self.node_voltages), default=0)
        for name, voltage in self.node_voltages.items():
            lines.append(f"  {name:<{width}}  {_format_quantity(voltage, 'V')}")
        lines.append("Component currents (a to b; p to n through sources):")
        width = max((len(entry.reference) for entry in self.component_currents),
                    default=0)
        for entry in self.component_currents:
            lines.append(
                f"  {entry.reference:<{width}}  "
                f"{_format_quantity(entry.current, 'A')}  ({entry.kind})")
        return "\n".join(lines)


def _format_quantity(value: float, unit: str) -> str:
    if value == 0:
        return f"0 {unit}"
    for prefix, scale in (("G", 1e9), ("M", 1e6), ("k", 1e3), ("", 1.0),
                          ("m", 1e-3), ("µ", 1e-6), ("n", 1e-9), ("p", 1e-12)):
        scaled = value / scale
        if 1 <= abs(scaled) < 1000:
            return f"{scaled:.6g} {prefix}{unit}"
    return f"{value:.6g} {unit}"


def _clean(value: float) -> float:
    return 0.0 if value == 0 else value


def _component_value(cid: str, kind: str, text: str, unit: str,
                     positive: bool) -> float:
    if not text.strip():
        raise DcAnalysisError(
            "missing_value",
            f"{cid} ({kind}) needs a value for DC analysis, e.g. in {unit}.")
    parsed = parse_component_quantity(kind, text)
    if parsed is None or parsed[1] != unit or not math.isfinite(parsed[0]):
        raise DcAnalysisError(
            "invalid_value",
            f"{cid} ({kind}) value {text!r} is not a single quantity in {unit}.")
    magnitude = parsed[0]
    if positive and magnitude <= 0:
        hint = (" Model a short circuit with a 0 V dc_source instead."
                if kind == "resistor" else "")
        raise DcAnalysisError(
            "invalid_value",
            f"{cid} ({kind}) requires a positive value in {unit}; "
            f"got {text!r}.{hint}")
    return magnitude


def _reference_net(model, reference_net: str | None) -> str:
    if reference_net is not None:
        if not isinstance(reference_net, str) or reference_net not in model.nets:
            raise DcAnalysisError(
                "invalid_reference",
                f"Reference net {reference_net!r} is not a net in this netlist.")
    reference = reference_net
    for cid, part in model.components.items():
        if part.kind != "ground":
            continue
        if len(part.pins) != 1:
            raise DcAnalysisError(
                "unconnected_terminal",
                f"Ground {cid} needs its terminal connected to a net.")
        net = next(iter(part.pins.values()))
        if reference is not None and reference != net:
            raise DcAnalysisError(
                "conflicting_reference",
                f"Ground {cid} on net {net} conflicts with reference net "
                f"{reference}.")
        reference = net
    if reference is None:
        raise DcAnalysisError(
            "no_reference",
            "No ground reference: connect a ground component or select a "
            "reference net (reference_net / --reference-net). A net named "
            "GND is only a label and does not establish a reference.")
    return reference


def _solve_linear(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Gaussian elimination with scaled partial pivoting (pure Python)."""
    size = len(rhs)
    rows = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    scales = [max((abs(value) for value in row), default=0.0) for row in matrix]
    for column in range(size):
        pivot = max(range(column, size),
                    key=lambda i: abs(rows[i][column]) / scales[i] if scales[i] else 0.0)
        ratio = abs(rows[pivot][column]) / scales[pivot] if scales[pivot] else 0.0
        if ratio <= 1e-12:
            raise DcAnalysisError(
                "singular_matrix",
                "The circuit equations are singular: check for a loop of "
                "voltage sources or inductors, parallel unequal voltage "
                "sources, or a subcircuit with no DC path to the reference.")
        rows[column], rows[pivot] = rows[pivot], rows[column]
        scales[column], scales[pivot] = scales[pivot], scales[column]
        pivot_value = rows[column][column]
        for i in range(column + 1, size):
            factor = rows[i][column] / pivot_value
            if factor:
                for j in range(column, size + 1):
                    rows[i][j] -= factor * rows[column][j]
    solution = [0.0] * size
    for i in range(size - 1, -1, -1):
        residual = rows[i][size] - sum(rows[i][j] * solution[j]
                                        for j in range(i + 1, size))
        solution[i] = residual / rows[i][i]
    if not all(math.isfinite(value) for value in solution):
        raise DcAnalysisError(
            "singular_matrix",
            "The circuit equations did not produce a finite operating point; "
            "check for conflicting ideal sources or extreme component values.")
    # Backward-stable elimination leaves a tiny scaled residual; a large one
    # means the system was too ill-conditioned to trust.
    for i in range(size):
        residual = abs(sum(matrix[i][j] * solution[j] for j in range(size)) - rhs[i])
        scale = sum(abs(matrix[i][j]) * abs(solution[j]) for j in range(size)) \
            + abs(rhs[i])
        if residual > 1e-6 * scale + 1e-300:
            raise DcAnalysisError(
                "singular_matrix",
                "The circuit equations are too ill-conditioned to solve "
                "reliably; check for conflicting ideal sources or extreme "
                "component values.")
    return solution


def solve_dc_operating_point(data: dict[str, Any], *,
                             reference_net: str | None = None
                             ) -> DcOperatingPointResult:
    """Solve the DC operating point of a validated netlist dictionary."""
    model = validate_model(data)

    unsupported = [f"{cid} ({part.kind})" for cid, part in model.components.items()
                   if part.kind not in _TWO_TERMINAL and part.kind != "ground"]
    if unsupported:
        raise DcAnalysisError(
            "unsupported_component",
            "DC analysis does not support: " + ", ".join(unsupported) +
            ". Supported types are resistor, capacitor, inductor, battery, "
            "dc_source, current_source, and ground; nonlinear or active "
            "parts need device models the netlist does not carry.")

    reference = _reference_net(model, reference_net)

    # Resolve terminals and values before stamping anything.
    devices = []  # (cid, kind, first net, second net, value)
    unconnected = []
    for cid, part in model.components.items():
        if part.kind == "ground":
            continue
        first_pin, second_pin, unit, positive = _TWO_TERMINAL[part.kind]
        missing = [f"{cid}.{pin}" for pin in (first_pin, second_pin)
                   if pin not in part.pins]
        if missing:
            unconnected.extend(missing)
            continue
        value = _component_value(cid, part.kind, part.value, unit, positive)
        first, second = part.pins[first_pin], part.pins[second_pin]
        if first == second and (part.kind in _VOLTAGE_SOURCES
                                or part.kind == "inductor"):
            raise DcAnalysisError(
                "singular_matrix",
                f"{cid} ({part.kind}) has both terminals on net {first}; "
                "its branch current is undetermined.")
        devices.append((cid, part.kind, first, second, value))
    if unconnected:
        raise DcAnalysisError(
            "unconnected_terminal",
            "Unconnected terminal(s) for DC analysis: "
            + ", ".join(unconnected) + ".")

    # Every net needs a DC conduction path to the reference, otherwise its
    # voltage is undetermined (capacitor- or current-source-coupled nets).
    neighbours: dict[str, set[str]] = {name: set() for name in model.nets}
    for _cid, kind, first, second, _value in devices:
        if kind in _CONDUCTIVE:
            neighbours[first].add(second)
            neighbours[second].add(first)
    reached = {reference}
    pending = [reference]
    while pending:
        for net in neighbours[pending.pop()]:
            if net not in reached:
                reached.add(net)
                pending.append(net)
    floating = [name for name in model.nets if name not in reached]
    if floating:
        raise DcAnalysisError(
            "floating_net",
            "No DC path to reference net " + reference + " for net(s): "
            + ", ".join(floating) +
            ". Capacitors are open circuits and current sources do not "
            "provide a DC path, so these node voltages are undetermined.")

    node_index = {name: index for index, name in enumerate(
        name for name in model.nets if name != reference)}
    branches = [device for device in devices
                if device[1] in _VOLTAGE_SOURCES or device[1] == "inductor"]
    branch_index = {device[0]: len(node_index) + index
                    for index, device in enumerate(branches)}
    size = len(node_index) + len(branches)
    matrix = [[0.0] * size for _ in range(size)]
    rhs = [0.0] * size

    def stamp(node: str, column: int, coefficient: float) -> None:
        if node in node_index:
            matrix[node_index[node]][column] += coefficient

    for cid, kind, first, second, value in devices:
        if kind == "resistor":
            conductance = 1.0 / value
            for node, other in ((first, second), (second, first)):
                if node in node_index:
                    stamp(node, node_index[node], conductance)
                    if other in node_index:
                        stamp(node, node_index[other], -conductance)
        elif kind == "current_source":
            # Current flows p -> n through the source, leaving node p.
            if first in node_index:
                rhs[node_index[first]] -= value
            if second in node_index:
                rhs[node_index[second]] += value
        elif kind in _VOLTAGE_SOURCES or kind == "inductor":
            column = branch_index[cid]
            stamp(first, column, 1.0)
            stamp(second, column, -1.0)
            if first in node_index:
                matrix[column][node_index[first]] += 1.0
            if second in node_index:
                matrix[column][node_index[second]] -= 1.0
            rhs[column] = value if kind in _VOLTAGE_SOURCES else 0.0
        # Capacitors are open circuits at DC: no stamp.

    solution = _solve_linear(matrix, rhs) if size else []

    node_voltages = {
        name: 0.0 if name == reference
        else _clean(solution[node_index[name]])
        for name in model.nets
    }
    branch_currents = {cid: _clean(solution[branch_index[cid]])
                       for cid, *_rest in branches}
    component_currents = []
    for cid, kind, first, second, value in devices:
        if kind == "resistor":
            current = (node_voltages[first] - node_voltages[second]) / value
        elif kind == "capacitor":
            current = 0.0
        elif kind == "current_source":
            current = value
        else:  # voltage source or inductor branch
            current = branch_currents[cid]
        component_currents.append(
            DcComponentCurrent(cid, kind, _clean(current)))
    return DcOperatingPointResult(reference, node_voltages, branch_currents,
                                  tuple(component_currents))
