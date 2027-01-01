"""Qt-free model for the desktop visual editor.

The model owns components placed on a canvas, the direct pin-to-pin wire
edges between them, and the electrical nets those edges form. Positions are
in symbol grid units, matching the pin coordinates in
:mod:`circuitgen.symbols` (for example a resistor has pins at x=-2 and x=+2
relative to its center).

Connectivity is stored as a set of edges plus a name for each connected
group of pins. A preserved single-pin net (loaded from a netlist) is a named
group of one pin with no edges. Every mutation is one undo step unless it
happens inside a transaction, in which case the whole transaction is one
undo step. Undo is snapshot based and capped at 100 steps.

Naming rules when nets merge or split:

- Merging two nets keeps a user-chosen name (anything not matching
  ``NET<number>``) over an auto name, then the alphabetically first name.
  A brand new net gets the next name in the ``NET1``, ``NET2``, ...
  sequence, skipping any name already in use; numbers are not reused
  when a net is renamed or removed (undo restores the sequence).
- ``disconnect`` removing an edge that splits a net: the part containing
  the first pin keeps the old name (when it still has at least two pins),
  the other part gets a fresh auto name (when it has at least two pins),
  and isolated pins become unconnected rather than single-pin nets.
- ``disconnect_pin`` and ``remove_component``: the remaining group that
  contains the earliest remaining pin (component insertion order, then pin
  order) keeps the old name, any other resulting groups of two or more
  pins get fresh auto names, and isolated pins become unconnected.

Dirty tracking uses a revision identity: each distinct state gets a fresh
revision number, snapshots remember theirs, and undoing back to the saved
state restores its revision, which clears :attr:`EditorModel.is_dirty`.

This module must not import Qt or PySide6.
"""

from __future__ import annotations

import copy
import dataclasses
import math
import re
from collections.abc import Iterable
from numbers import Real
from typing import Any

from ..api import ValidationResult
from ..api import validate as _validate_netlist
from ..engine import CircuitError, validate_model
from ..symbols import BUILTIN_SYMBOLS, SymbolSpec, get_symbol

__all__ = [
    "DEFAULT_VALUES",
    "ID_PREFIXES",
    "EditorComponent",
    "EditorError",
    "EditorModel",
    "EditorNet",
]

_ID_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,31}\Z")
_AUTO_NET_PATTERN = re.compile(r"NET[0-9]+\Z")
_ROTATIONS = (0, 90, 180, 270)
_UNDO_CAP = 100

# Reference designator prefixes for auto-generated component ids. Types not
# listed here (including any added to the registry later) fall back to "U".
ID_PREFIXES: dict[str, str] = {
    "resistor": "R",
    "capacitor": "C",
    "inductor": "L",
    "diode": "D",
    "led": "D",
    "switch": "SW",
    "button": "SW",
    "potentiometer": "RV",
    "buzzer": "BZ",
    "servo": "M",
    "lamp": "LA",
    "fuse": "F",
    "battery": "BT",
    "dc_source": "V",
    "ac_source": "V",
    "current_source": "I",
    "ground": "GND",
    "npn": "Q",
    "pnp": "Q",
    "nmos": "Q",
    "pmos": "Q",
    "opamp": "U",
    "ne555": "U",
    "arduino_uno": "U",
    "raspberry_pi": "PI",
    "raspberry_pi_pico": "PICO",
    "esp32": "ESP",
}

# Default values offered when a component is placed from the palette. Types
# not listed here fall back to an empty value.
DEFAULT_VALUES: dict[str, str] = {
    "resistor": "1 kΩ",
    "capacitor": "100 nF",
    "inductor": "10 mH",
    "diode": "1N4148",
    "led": "red",
    "switch": "SPST",
    "button": "push button",
    "potentiometer": "10 kΩ",
    "buzzer": "5 V",
    "servo": "SG90",
    "lamp": "12 V",
    "fuse": "1 A",
    "battery": "9 V",
    "dc_source": "5 V",
    "ac_source": "12 V",
    "current_source": "10 mA",
    "ground": "",
    "npn": "2N3904",
    "pnp": "2N3906",
    "nmos": "2N7000",
    "pmos": "BS250",
    "opamp": "LM358",
    "ne555": "NE555",
    "arduino_uno": "Arduino Uno",
    "raspberry_pi": "Raspberry Pi",
    "raspberry_pi_pico": "Raspberry Pi Pico",
    "esp32": "ESP32 DevKit",
}


class EditorError(ValueError):
    """An editor operation was invalid; the model is left unchanged."""


def _check_id(value: Any, what: str = "component id") -> str:
    if not isinstance(value, str) or not _ID_PATTERN.fullmatch(value):
        raise EditorError(f"Invalid {what}: {value!r}")
    return value


def _check_value(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 100 or any(
        ord(char) < 32 or ord(char) == 127 for char in value
    ):
        raise EditorError(
            "Component value must be a string of at most 100 characters "
            "with no control characters"
        )
    return value


def _check_position(x: Any, y: Any) -> tuple[float, float]:
    for coord in (x, y):
        if isinstance(coord, bool) or not isinstance(coord, Real) or not math.isfinite(coord):
            raise EditorError(f"Position must be finite numbers, got ({x!r}, {y!r})")
    return float(x), float(y)


def _check_rotation(rotation: Any) -> int:
    if type(rotation) is not int or rotation not in _ROTATIONS:
        raise EditorError("Rotation must be 0, 90, 180, or 270 degrees")
    return rotation


@dataclasses.dataclass
class EditorComponent:
    """One placed component. Mutate it through EditorModel methods only.

    ``pins`` is set only for custom types loaded from a netlist, or for a
    ground whose single pin was renamed; it is ``None`` for plain builtins.
    """

    id: str
    type: str
    value: str
    x: float
    y: float
    rotation: int = 0
    pins: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        _check_id(self.id)
        _check_id(self.type, "component type")
        _check_value(self.value)
        self.x, self.y = _check_position(self.x, self.y)
        _check_rotation(self.rotation)
        if self.pins is not None:
            if isinstance(self.pins, str) or not isinstance(self.pins, Iterable):
                raise EditorError(f"Invalid pin list for {self.id}")
            self.pins = tuple(self.pins)
            try:
                get_symbol(self.type, self.pins)
            except ValueError as error:
                raise EditorError(f"Invalid symbol for {self.id}: {error}") from error
            if self.type in BUILTIN_SYMBOLS and \
                    set(self.pins) == set(BUILTIN_SYMBOLS[self.type].pin_names):
                # Plain builtins carry no pin list; the registry fixes it.
                # A differing explicit list (renamed ground, legacy buzzer)
                # is preserved so loaded nets keep their pin names.
                self.pins = None
        elif self.type not in BUILTIN_SYMBOLS:
            raise EditorError(
                f"Unknown component type {self.type!r}; provide its pins"
            )

    def symbol(self) -> SymbolSpec:
        """Return the registered (or generated custom) symbol for this part."""
        return get_symbol(self.type, self.pins)

    @property
    def pin_names(self) -> tuple[str, ...]:
        return self.symbol().pin_names


@dataclasses.dataclass(frozen=True)
class EditorNet:
    """One electrical net: a name and its pin refs, such as ``"R1.b"``."""

    name: str
    pins: tuple[str, ...]


# A snapshot is (components, edges, net names by pin group, revision,
# next auto net number).
_Snapshot = tuple[dict[str, EditorComponent], set[tuple[str, str]],
                  dict[frozenset[str], str], int, int]


class EditorModel:
    """Editable schematic: components, wire edges, nets, undo, dirty state."""

    def __init__(self) -> None:
        self._components: dict[str, EditorComponent] = {}
        self._edges: set[tuple[str, str]] = set()
        # Name per connected pin group. Groups of two or more pins come
        # from edges; a group of one pin is a preserved single-pin net.
        self._net_names: dict[frozenset[str], str] = {}
        self._undo_stack: list[_Snapshot] = []
        self._redo_stack: list[_Snapshot] = []
        self._revision = 0
        self._next_revision = 1
        self._saved_revision = 0
        self._next_net_number = 1
        self._transaction_snapshot: _Snapshot | None = None
        self._transaction_changed = False

    # -- read-only views ---------------------------------------------------

    @property
    def components(self) -> tuple[EditorComponent, ...]:
        """Components in insertion order."""
        return tuple(self._components.values())

    def get_component(self, cid: str) -> EditorComponent:
        try:
            return self._components[cid]
        except (KeyError, TypeError):
            raise EditorError(f"Unknown component: {cid!r}") from None

    def __contains__(self, cid: object) -> bool:
        return cid in self._components

    def __len__(self) -> int:
        return len(self._components)

    @property
    def nets(self) -> tuple[EditorNet, ...]:
        """Nets sorted by name, pins in component then pin order.

        Includes preserved single-pin nets loaded from a netlist.
        """
        order = self._pin_order()
        result = [
            EditorNet(name, tuple(sorted(group, key=lambda ref: order[ref])))
            for group, name in self._net_names.items()
        ]
        return tuple(sorted(result, key=lambda net: net.name))

    @property
    def edges(self) -> tuple[tuple[str, str], ...]:
        """Direct pin-to-pin wire connections, as sorted pairs."""
        return tuple(sorted(self._edges))

    def net_for_pin(self, pin_ref: str) -> str | None:
        """Name of the net a pin belongs to, or None when unconnected."""
        self._parse_pin_ref(pin_ref)
        for group, name in self._net_names.items():
            if pin_ref in group:
                return name
        return None

    def unconnected_pins(self) -> tuple[str, ...]:
        """Every pin that belongs to no net, in component then pin order."""
        connected: set[str] = set()
        for group in self._net_names:
            connected.update(group)
        return tuple(ref for ref in self._all_pin_refs() if ref not in connected)

    # -- undo, transactions, dirty state ------------------------------------

    @property
    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    @property
    def is_dirty(self) -> bool:
        return self._revision != self._saved_revision

    def mark_saved(self) -> None:
        self._saved_revision = self._revision

    def undo(self) -> bool:
        """Restore the previous state. Returns False when nothing to undo."""
        if self._transaction_snapshot is not None:
            raise EditorError("Cannot undo inside a transaction")
        if not self._undo_stack:
            return False
        self._redo_stack.append(self._snapshot())
        self._trim(self._redo_stack)
        self._restore(self._undo_stack.pop())
        return True

    def redo(self) -> bool:
        """Reapply an undone state. Returns False when nothing to redo."""
        if self._transaction_snapshot is not None:
            raise EditorError("Cannot redo inside a transaction")
        if not self._redo_stack:
            return False
        self._undo_stack.append(self._snapshot())
        self._trim(self._undo_stack)
        self._restore(self._redo_stack.pop())
        return True

    def begin_transaction(self) -> None:
        """Start grouping mutations into a single undo step (for drags).

        Nesting is an error: begin while a transaction is open raises
        EditorError, as does commit with no transaction open.
        """
        if self._transaction_snapshot is not None:
            raise EditorError("A transaction is already open")
        self._transaction_snapshot = self._snapshot()
        self._transaction_changed = False

    def commit_transaction(self) -> None:
        """Close a transaction, recording one undo step if anything changed."""
        if self._transaction_snapshot is None:
            raise EditorError("No transaction is open")
        snapshot = self._transaction_snapshot
        changed = self._transaction_changed
        self._transaction_snapshot = None
        self._transaction_changed = False
        if changed:
            self._undo_stack.append(snapshot)
            self._trim(self._undo_stack)

    # -- component mutations -------------------------------------------------

    def add_component(self, type: str, x: float = 0.0, y: float = 0.0, *,
                      cid: str | None = None, value: str | None = None,
                      rotation: int = 0) -> str:
        """Place a builtin component and return its id.

        Works for every type currently in BUILTIN_SYMBOLS. Unknown types
        (including custom types, which only arrive via from_netlist) raise
        EditorError, as do duplicate or malformed ids.
        """
        if not isinstance(type, str) or type not in BUILTIN_SYMBOLS:
            raise EditorError(f"Unknown component type: {type!r}")
        x, y = _check_position(x, y)
        _check_rotation(rotation)
        if value is None:
            value = DEFAULT_VALUES.get(type, "")
        _check_value(value)
        if cid is None:
            cid = self._fresh_id(type)
        else:
            _check_id(cid)
            if cid in self._components:
                raise EditorError(f"Duplicate component id: {cid}")
        self._before_mutation()
        self._components[cid] = EditorComponent(cid, type, value, x, y, rotation)
        return cid

    def remove_component(self, cid: str) -> None:
        """Remove a component, its wire edges, and its single-pin nets."""
        component = self.get_component(cid)
        removed_pins = {f"{cid}.{pin}" for pin in component.pin_names}
        affected = [(group, name) for group, name in self._net_names.items()
                    if group & removed_pins]
        self._before_mutation()
        del self._components[cid]
        self._edges = {edge for edge in self._edges
                       if edge[0] not in removed_pins and edge[1] not in removed_pins}
        for group, _name in affected:
            del self._net_names[group]
        for index, (group, name) in enumerate(affected):
            reserved = {later for _group, later in affected[index + 1:]}
            self._rename_survivors(group - removed_pins, name, reserved)

    def rename_component(self, old: str, new: str) -> None:
        """Rename a component, updating every edge and net pin ref."""
        component = self.get_component(old)
        _check_id(new)
        if new == old:
            return
        if new in self._components:
            raise EditorError(f"Duplicate component id: {new}")
        self._before_mutation()

        def remap(ref: str) -> str:
            owner, pin = ref.split(".", 1)
            return f"{new}.{pin}" if owner == old else ref

        renamed: dict[str, EditorComponent] = {}
        for cid, existing in self._components.items():
            if cid == old:
                component.id = new
                renamed[new] = component
            else:
                renamed[cid] = existing
        self._components = renamed
        self._edges = {tuple(sorted((remap(a), remap(b)))) for a, b in self._edges}
        self._net_names = {
            frozenset(remap(ref) for ref in group): name
            for group, name in self._net_names.items()
        }

    def set_value(self, cid: str, value: str) -> None:
        component = self.get_component(cid)
        _check_value(value)
        if component.value == value:
            return
        self._before_mutation()
        component.value = value

    def move_component(self, cid: str, x: float, y: float, *,
                       record: bool = True) -> None:
        """Move a component center to (x, y) in grid units.

        With ``record=False`` outside a transaction the move creates no
        undo step of its own (the model still becomes dirty, and undoing an
        earlier step also reverts the position). Inside a transaction the
        move is part of that transaction either way.
        """
        component = self.get_component(cid)
        x, y = _check_position(x, y)
        if component.x == x and component.y == y:
            return
        self._before_mutation(record=record)
        component.x, component.y = x, y

    def rotate_component(self, cid: str, rotation: int | None = None) -> None:
        """Set rotation, or rotate by +90 degrees when rotation is None."""
        component = self.get_component(cid)
        if rotation is None:
            rotation = (component.rotation + 90) % 360
        _check_rotation(rotation)
        if component.rotation == rotation:
            return
        self._before_mutation()
        component.rotation = rotation

    # -- net mutations --------------------------------------------------------

    def connect(self, pin_a: str, pin_b: str) -> str:
        """Wire two pins together and return the resulting net name.

        Connecting pins already in the same net still adds the wire edge
        when it is missing, so the canvas can draw it. Repeating an exact
        existing edge is a no-op with no undo entry. Merging keeps a
        user-chosen net name over an auto name, then alphabetical order;
        this also applies to a preserved single-pin net being merged in.
        """
        self._parse_pin_ref(pin_a)
        self._parse_pin_ref(pin_b)
        if pin_a == pin_b:
            raise EditorError(f"Cannot connect a pin to itself: {pin_a}")
        edge = tuple(sorted((pin_a, pin_b)))
        if edge in self._edges:
            name = self.net_for_pin(pin_a)
            assert name is not None
            return name
        group_a, name_a = self._group_of(pin_a)
        group_b, name_b = self._group_of(pin_b)
        self._before_mutation()
        self._edges.add(edge)
        if group_a is not None and group_a == group_b:
            assert name_a is not None
            return name_a
        for group in (group_a, group_b):
            if group is not None:
                del self._net_names[group]
        merged = frozenset((group_a or {pin_a}) | (group_b or {pin_b}))
        candidates = [name for name in (name_a, name_b) if name is not None]
        if candidates:
            name = min(candidates,
                       key=lambda item: (bool(_AUTO_NET_PATTERN.fullmatch(item)), item))
        else:
            name = self._fresh_net_name()
        self._net_names[merged] = name
        return name

    def disconnect(self, pin_a: str, pin_b: str) -> None:
        """Remove one wire edge, splitting its net when it was a bridge.

        The part containing ``pin_a`` keeps the net name when it still has
        at least two pins; the other part gets a fresh auto name when it
        has at least two pins. Isolated pins become unconnected. A missing
        edge raises EditorError.
        """
        self._parse_pin_ref(pin_a)
        self._parse_pin_ref(pin_b)
        edge = tuple(sorted((pin_a, pin_b)))
        if edge not in self._edges:
            raise EditorError(f"No wire between {pin_a} and {pin_b}")
        group, name = self._group_of(pin_a)
        assert group is not None and name is not None
        self._before_mutation()
        self._edges.discard(edge)
        del self._net_names[group]
        parts = self._connected_groups(set(group))
        if len(parts) == 1:
            self._net_names[parts[0]] = name
            return
        # Name the pin_a part first so a fresh auto name for the other
        # part cannot collide with the kept name.
        for part in sorted(parts, key=lambda part: pin_a not in part):
            if len(part) < 2:
                continue
            if pin_a in part:
                self._net_names[part] = name
            else:
                self._net_names[part] = self._fresh_net_name()

    def disconnect_pin(self, pin_ref: str) -> None:
        """Remove every wire on a pin, plus any single-pin net for it.

        The remaining net keeps its name (see the module docstring for the
        split case). Disconnecting an already unconnected pin is a no-op.
        """
        self._parse_pin_ref(pin_ref)
        group, name = self._group_of(pin_ref)
        if group is None:
            return
        self._before_mutation()
        self._edges = {edge for edge in self._edges if pin_ref not in edge}
        del self._net_names[group]
        assert name is not None
        self._rename_survivors(set(group) - {pin_ref}, name)

    def rename_net(self, old: str, new: str) -> None:
        """Rename a net, including a preserved single-pin net."""
        _check_id(new, "net name")
        groups = [group for group, name in self._net_names.items() if name == old]
        if not groups:
            raise EditorError(f"Unknown net: {old!r}")
        if new == old:
            return
        if new in self._net_names.values():
            raise EditorError(f"Duplicate net name: {new}")
        self._before_mutation()
        self._net_names[groups[0]] = new

    # -- netlist conversion ---------------------------------------------------

    def to_netlist(self) -> dict[str, Any]:
        """Serialize to the netlist dict format, nets sorted by name."""
        components = []
        for component in self._components.values():
            row: dict[str, Any] = {
                "id": component.id,
                "type": component.type,
                "value": component.value,
            }
            if component.pins is not None:
                row["pins"] = list(component.pins)
            components.append(row)
        return {
            "components": components,
            "nets": [{"name": net.name, "pins": list(net.pins)} for net in self.nets],
        }

    @classmethod
    def from_netlist(cls, data: dict[str, Any]) -> EditorModel:
        """Build a model from a netlist dict, auto-laying out positions.

        Structure is checked with circuitgen's validate_model; invalid
        input raises EditorError carrying the validation message. Loaded
        nets become star edges from their first listed pin, and single-pin
        nets are preserved. Undo history is empty and the model is clean.
        """
        try:
            validate_model(data)
        except (CircuitError, ValueError, TypeError, KeyError) as error:
            raise EditorError(str(error)) from error
        model = cls()
        rows = data["components"]
        positions = _auto_layout(rows)
        for row, (x, y) in zip(rows, positions):
            kind = row["type"]
            pins = row.get("pins")
            keep_pins: tuple[str, ...] | None = None
            if kind not in BUILTIN_SYMBOLS:
                keep_pins = tuple(pins)
            elif pins is not None and \
                    set(pins) != set(BUILTIN_SYMBOLS[kind].pin_names):
                keep_pins = tuple(pins)
            model._components[row["id"]] = EditorComponent(
                row["id"], kind, row["value"], x, y, 0, keep_pins
            )
        for net_row in data["nets"]:
            refs = list(net_row["pins"])
            for ref in refs[1:]:
                model._edges.add(tuple(sorted((refs[0], ref))))
            model._net_names[frozenset(refs)] = net_row["name"]
            match = _AUTO_NET_PATTERN.fullmatch(net_row["name"])
            if match:
                model._next_net_number = max(
                    model._next_net_number, int(net_row["name"][3:]) + 1)
        return model

    def validate(self) -> ValidationResult:
        """Validate the current netlist; incomplete models do not raise."""
        return _validate_netlist(self.to_netlist())

    # -- internals --------------------------------------------------------------

    def _snapshot(self) -> _Snapshot:
        return (
            copy.deepcopy(self._components),
            set(self._edges),
            dict(self._net_names),
            self._revision,
            self._next_net_number,
        )

    def _restore(self, snapshot: _Snapshot) -> None:
        components, edges, net_names, revision, next_net = snapshot
        # Deepcopy again so the stored snapshot is never aliased by live
        # state that later mutations could reach through component objects.
        self._components = copy.deepcopy(components)
        self._edges = set(edges)
        self._net_names = dict(net_names)
        self._revision = revision
        self._next_net_number = next_net

    @staticmethod
    def _trim(stack: list[_Snapshot]) -> None:
        del stack[:-_UNDO_CAP]

    def _before_mutation(self, *, record: bool = True) -> None:
        """Record undo state for a mutation that is about to happen.

        Callers must finish validation and no-op checks first, so failed
        or empty operations never create undo entries or clear redo.
        """
        if self._transaction_snapshot is not None:
            if not self._transaction_changed:
                self._redo_stack.clear()
            self._transaction_changed = True
        elif record:
            self._undo_stack.append(self._snapshot())
            self._trim(self._undo_stack)
            self._redo_stack.clear()
        else:
            self._redo_stack.clear()
        self._revision = self._next_revision
        self._next_revision += 1

    def _fresh_id(self, type: str) -> str:
        prefix = ID_PREFIXES.get(type, "U")
        number = 1
        while f"{prefix}{number}" in self._components:
            number += 1
        cid = f"{prefix}{number}"
        if not _ID_PATTERN.fullmatch(cid):
            raise EditorError(f"Cannot generate an id for type {type!r}")
        return cid

    def _fresh_net_name(self, reserved: set[str] | None = None) -> str:
        used = set(self._net_names.values()) | (reserved or set())
        number = self._next_net_number
        while f"NET{number}" in used:
            number += 1
        self._next_net_number = number + 1
        return f"NET{number}"

    def _parse_pin_ref(self, pin_ref: Any) -> tuple[str, str]:
        if not isinstance(pin_ref, str) or pin_ref.count(".") != 1:
            raise EditorError(f"Invalid pin reference: {pin_ref!r}")
        cid, pin = pin_ref.split(".")
        component = self._components.get(cid)
        if component is None:
            raise EditorError(f"Unknown component in pin reference: {pin_ref!r}")
        if pin not in component.pin_names:
            raise EditorError(f"Unknown pin: {pin_ref!r}")
        return cid, pin

    def _all_pin_refs(self) -> list[str]:
        return [
            f"{component.id}.{pin}"
            for component in self._components.values()
            for pin in component.pin_names
        ]

    def _pin_order(self) -> dict[str, int]:
        return {ref: index for index, ref in enumerate(self._all_pin_refs())}

    def _group_of(self, pin_ref: str) -> tuple[frozenset[str] | None, str | None]:
        for group, name in self._net_names.items():
            if pin_ref in group:
                return group, name
        return None, None

    def _connected_groups(self, pins: set[str]) -> list[frozenset[str]]:
        """Connected groups within ``pins`` using the current edges."""
        neighbours: dict[str, set[str]] = {pin: set() for pin in pins}
        for a, b in self._edges:
            if a in pins and b in pins:
                neighbours[a].add(b)
                neighbours[b].add(a)
        groups: list[frozenset[str]] = []
        unseen = set(pins)
        while unseen:
            stack = [unseen.pop()]
            group = set(stack)
            while stack:
                for neighbour in neighbours[stack.pop()]:
                    if neighbour in unseen:
                        unseen.remove(neighbour)
                        group.add(neighbour)
                        stack.append(neighbour)
            groups.append(frozenset(group))
        return groups

    def _rename_survivors(self, survivors: set[str], old_name: str,
                          reserved: set[str] | None = None) -> None:
        """Name the groups left after pins were removed from a net.

        The group holding the earliest surviving pin keeps the old name;
        other groups of two or more pins get fresh auto names; isolated
        pins stay unconnected. Call after edges are already updated.
        """
        if len(survivors) < 2:
            return
        order = self._pin_order()
        groups = [group for group in self._connected_groups(survivors)
                  if len(group) >= 2]
        if not groups:
            return
        groups.sort(key=lambda group: min(order[ref] for ref in group))
        self._net_names[groups[0]] = old_name
        for group in groups[1:]:
            self._net_names[group] = self._fresh_net_name(reserved)


def _auto_layout(rows: list[dict[str, Any]]) -> list[tuple[float, float]]:
    """Shelf-pack components in input order, in symbol grid units.

    Each cell covers the symbol body, its pin extents, and padding for pin
    labels plus the id and value labels, with a gap between cells, so tall
    boards and small parts do not overlap. Rows wrap at a target width that
    keeps the overall arrangement roughly square.
    """
    label_pad_x = 2.6
    label_pad_y = 1.6
    gap = 1.5
    cells: list[tuple[float, float, float, float]] = []  # w, h, min_x, min_y
    for row in rows:
        symbol = get_symbol(row["type"], row.get("pins"))
        min_x = min([-symbol.half_width] + [pin.x for pin in symbol.pins]) - label_pad_x
        max_x = max([symbol.half_width] + [pin.x for pin in symbol.pins]) + label_pad_x
        min_y = min([-symbol.half_height] + [pin.y for pin in symbol.pins]) - label_pad_y
        max_y = max([symbol.half_height] + [pin.y for pin in symbol.pins]) + label_pad_y
        cells.append((max_x - min_x, max_y - min_y, min_x, min_y))
    total_area = sum((w + gap) * (h + gap) for w, h, _x, _y in cells)
    target_width = max(40.0, math.sqrt(total_area) * 1.5,
                       max(w for w, _h, _x, _y in cells))
    positions: list[tuple[float, float]] = []
    cursor_x = 0.0
    cursor_y = 0.0
    row_height = 0.0
    for width, height, min_x, min_y in cells:
        if cursor_x > 0 and cursor_x + width > target_width:
            cursor_x = 0.0
            cursor_y += row_height + gap
            row_height = 0.0
        positions.append((cursor_x - min_x, cursor_y - min_y))
        cursor_x += width + gap
        row_height = max(row_height, height)
    return positions
