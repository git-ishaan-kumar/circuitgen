"""Offline semantic diff for validated CircuitGen netlists.

Components are matched by exact ``id`` and nets by exact ``name``; there is
no fuzzy or rename detection, so a renamed component or net appears as a
removal plus an addition (and, for a net, connection changes on its pins).
Duplicate or missing identifiers are rejected by structural validation
before any comparison happens.

Comparison is order-insensitive: reordering components, nets, the pins
inside a net, or a component's declared pin list does not produce a diff.
Component values compare semantically where CircuitGen understands them,
so ``1 kΩ``, ``1000 Ω`` and ``1k`` are the same resistor value; values it
does not understand compare as exact text after surrounding whitespace is
ignored. Snapshots preserve each side's original value text.

Schema version 1 contains ``identical``, a ``summary`` of added, removed
and changed counts, and ``components`` and ``nets`` change arrays. In a
connection change, a ``null`` net means the pin is unconnected or, when the
pin is also listed in ``pins_added``/``pins_removed``, that the pin itself
only exists on one side.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal

from ._bom import _reference_key
from .engine import CircuitError, CircuitModel, validate_model
from .values import _exact_passive_quantity, format_component_value, parse_component_quantity

Status = Literal["added", "removed", "changed"]


@dataclass(frozen=True)
class ComponentSnapshot:
    """One side of a component change, with its original value text."""

    reference: str
    type: str
    value: str
    # (pin, net) for every declared pin in declared order; net is None when
    # the pin is not connected to any net.
    connections: tuple[tuple[str, str | None], ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "reference": self.reference,
            "type": self.type,
            "value": self.value,
            "connections": dict(self.connections),
        }


@dataclass(frozen=True)
class ConnectionChange:
    """A pin whose net differs; None means unconnected or absent (see pins_added)."""

    pin: str
    before: str | None
    after: str | None


@dataclass(frozen=True)
class ComponentChange:
    """An added, removed or changed component.

    ``changed_fields`` names what differs for a changed component, drawn
    from ``type``, ``value``, ``pins`` and ``connections``. It is empty for
    added and removed components, whose snapshot carries the full record.
    """

    reference: str
    status: Status
    before: ComponentSnapshot | None
    after: ComponentSnapshot | None
    changed_fields: tuple[str, ...] = ()
    connection_changes: tuple[ConnectionChange, ...] = ()
    pins_added: tuple[str, ...] = ()
    pins_removed: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "reference": self.reference,
            "status": self.status,
            "changed_fields": list(self.changed_fields),
            "before": self.before.as_dict() if self.before is not None else None,
            "after": self.after.as_dict() if self.after is not None else None,
            "connection_changes": [
                {"pin": change.pin, "before": change.before, "after": change.after}
                for change in self.connection_changes
            ],
            "pins_added": list(self.pins_added),
            "pins_removed": list(self.pins_removed),
        }


@dataclass(frozen=True)
class NetChange:
    """An added, removed or changed net; pin lists are sorted references."""

    name: str
    status: Status
    before: tuple[str, ...] | None
    after: tuple[str, ...] | None
    pins_added: tuple[str, ...] = ()
    pins_removed: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "before": list(self.before) if self.before is not None else None,
            "after": list(self.after) if self.after is not None else None,
            "pins_added": list(self.pins_added),
            "pins_removed": list(self.pins_removed),
        }


@dataclass(frozen=True)
class NetlistDiff:
    """Semantic differences between two netlists, in reference order."""

    components: tuple[ComponentChange, ...] = ()
    nets: tuple[NetChange, ...] = ()
    schema_version: int = 1

    @property
    def identical(self) -> bool:
        """True when the two netlists are semantically identical."""
        return not self.components and not self.nets

    @property
    def total_changes(self) -> int:
        return len(self.components) + len(self.nets)

    def as_dict(self) -> dict[str, Any]:
        def counts(changes: tuple) -> dict[str, int]:
            return {
                status: sum(change.status == status for change in changes)
                for status in ("added", "removed", "changed")
            }

        return {
            "schema_version": self.schema_version,
            "identical": self.identical,
            "summary": {
                "components": counts(self.components),
                "nets": counts(self.nets),
                "total_changes": self.total_changes,
            },
            "components": [change.as_dict() for change in self.components],
            "nets": [change.as_dict() for change in self.nets],
        }

    def format_text(self) -> str:
        """Render a ``+``/``-``/``~`` listing, components before nets."""
        if self.identical:
            return "No differences: the netlists are semantically identical."
        lines = [
            f"Netlist diff: {len(self.components)} component change(s), "
            f"{len(self.nets)} net change(s)"
        ]
        lines.extend(_component_line(change) for change in self.components)
        lines.extend(_net_line(change) for change in self.nets)
        return "\n".join(lines)

    __str__ = format_text


def _quoted(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _connections_text(snapshot: ComponentSnapshot) -> str:
    return ", ".join(
        f"{pin}={net if net is not None else '(unconnected)'}"
        for pin, net in snapshot.connections
    )


def _component_line(change: ComponentChange) -> str:
    if change.status in ("added", "removed"):
        snapshot = change.after if change.status == "added" else change.before
        assert snapshot is not None
        sign = "+" if change.status == "added" else "-"
        return (f"{sign} component {snapshot.reference} ({snapshot.type}) "
                f"{_quoted(snapshot.value)}: {_connections_text(snapshot)}")
    before, after = change.before, change.after
    assert before is not None and after is not None
    details = []
    if "type" in change.changed_fields:
        details.append(f"type {before.type} -> {after.type}")
    if "value" in change.changed_fields:
        details.append(f"value {_quoted(before.value)} -> {_quoted(after.value)}")
    if change.pins_added:
        details.append(f"pins added {', '.join(change.pins_added)}")
    if change.pins_removed:
        details.append(f"pins removed {', '.join(change.pins_removed)}")
    for connection in change.connection_changes:
        old = "(no pin)" if connection.pin in change.pins_added else (
            connection.before if connection.before is not None else "(unconnected)")
        new = "(no pin)" if connection.pin in change.pins_removed else (
            connection.after if connection.after is not None else "(unconnected)")
        details.append(f"connection {connection.pin}: {old} -> {new}")
    return f"~ component {change.reference}: {'; '.join(details)}"


def _net_line(change: NetChange) -> str:
    if change.status in ("added", "removed"):
        pins = change.after if change.status == "added" else change.before
        assert pins is not None
        sign = "+" if change.status == "added" else "-"
        return f"{sign} net {change.name}: pins {', '.join(pins)}"
    details = []
    if change.pins_added:
        details.append("pins " + " ".join(f"+{pin}" for pin in change.pins_added))
    if change.pins_removed:
        details.append("pins " + " ".join(f"-{pin}" for pin in change.pins_removed))
    return f"~ net {change.name}: {'; '.join(details)}"


def _values_equal(kind_before: str, value_before: str,
                  kind_after: str, value_after: str) -> bool:
    if value_before.strip() == value_after.strip():
        return True
    if kind_before == kind_after:
        exact_before = _exact_passive_quantity(kind_before, value_before)
        exact_after = _exact_passive_quantity(kind_after, value_after)
        if exact_before is not None and exact_after is not None:
            return exact_before == exact_after
    quantity_before = parse_component_quantity(kind_before, value_before)
    quantity_after = parse_component_quantity(kind_after, value_after)
    if quantity_before is not None and quantity_after is not None:
        if quantity_before == quantity_after:
            return True
    return (format_component_value(kind_before, value_before)
            == format_component_value(kind_after, value_after))


def _pin_key(reference: str) -> tuple:
    component, _, pin = reference.partition(".")
    return _reference_key(component), pin


def _snapshots(data: dict[str, Any], model: CircuitModel) -> dict[str, ComponentSnapshot]:
    raw_values = {row["id"]: row["value"] for row in data["components"]}
    return {
        reference: ComponentSnapshot(
            reference=reference,
            type=component.kind,
            value=raw_values[reference],
            connections=tuple(
                (pin, component.pins.get(pin))
                for pin in model.symbols[reference].pin_names
            ),
        )
        for reference, component in model.components.items()
    }


def _component_changes(before: dict[str, ComponentSnapshot],
                       after: dict[str, ComponentSnapshot]) -> tuple[ComponentChange, ...]:
    changes = []
    for reference in sorted(before.keys() | after.keys(), key=_reference_key):
        old, new = before.get(reference), after.get(reference)
        if old is None:
            changes.append(ComponentChange(reference, "added", None, new))
            continue
        if new is None:
            changes.append(ComponentChange(reference, "removed", old, None))
            continue
        old_connections, new_connections = dict(old.connections), dict(new.connections)
        pins_added = tuple(sorted(new_connections.keys() - old_connections.keys()))
        pins_removed = tuple(sorted(old_connections.keys() - new_connections.keys()))
        connection_changes = tuple(
            ConnectionChange(pin, old_connections.get(pin), new_connections.get(pin))
            for pin in sorted(old_connections.keys() | new_connections.keys())
            if pin in pins_added or pin in pins_removed
            or old_connections.get(pin) != new_connections.get(pin)
        )
        fields = []
        if old.type != new.type:
            fields.append("type")
        if not _values_equal(old.type, old.value, new.type, new.value):
            fields.append("value")
        if pins_added or pins_removed:
            fields.append("pins")
        if connection_changes:
            fields.append("connections")
        if fields:
            changes.append(ComponentChange(
                reference, "changed", old, new, tuple(fields),
                connection_changes, pins_added, pins_removed,
            ))
    return tuple(changes)


def _net_changes(before: CircuitModel, after: CircuitModel) -> tuple[NetChange, ...]:
    def pins(model: CircuitModel, name: str) -> tuple[str, ...]:
        return tuple(sorted(model.nets[name], key=_pin_key))

    changes = []
    for name in sorted(before.nets.keys() | after.nets.keys(), key=_reference_key):
        if name not in before.nets:
            changes.append(NetChange(name, "added", None, pins(after, name)))
        elif name not in after.nets:
            changes.append(NetChange(name, "removed", pins(before, name), None))
        else:
            old, new = pins(before, name), pins(after, name)
            if set(old) != set(new):
                changes.append(NetChange(
                    name, "changed", old, new,
                    tuple(sorted(set(new) - set(old), key=_pin_key)),
                    tuple(sorted(set(old) - set(new), key=_pin_key)),
                ))
    return tuple(changes)


def _validate(data: dict[str, Any], label: str) -> CircuitModel:
    try:
        return validate_model(data)
    except CircuitError as exc:
        raise CircuitError(f"Invalid {label} netlist: {exc}") from exc


def diff_netlists(before: dict[str, Any], after: dict[str, Any]) -> NetlistDiff:
    """Compare two netlist dictionaries without mutating either input.

    Both netlists must be structurally valid; an invalid side raises
    ``CircuitError`` naming that side. See the module docstring for the
    matching and value-comparison rules.
    """
    before_model = _validate(before, "before")
    after_model = _validate(after, "after")
    return NetlistDiff(
        components=_component_changes(
            _snapshots(before, before_model), _snapshots(after, after_model)),
        nets=_net_changes(before_model, after_model),
    )
