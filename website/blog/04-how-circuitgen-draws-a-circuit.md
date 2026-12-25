---
title: How CircuitGen draws a circuit
description: Follow an RC low-pass filter through netlist validation, component placement, wire routing, and schematic export.
slug: how-circuitgen-draws-a-circuit
date: 2026-12-12
authors: [ishaan]
tags: [algorithms, routing, netlists]
tldr:
  - label: Validation
    text: '`validate_model()` checks symbols and pin references before layout. Electrical rule checks report issues such as unused pins separately.'
  - label: Placement
    text: 'The RC filter uses the general router, which rotates `C1` to align its pins with the resistor and source return.'
  - label: Routing
    text: 'The router searches horizontal and vertical tracks around components and assigns costs to wire length, bends, and crossings.'
  - label: Connectivity
    text: '`verify_display_connectivity()` checks that each net forms a continuous path to the correct terminals.'
---

CircuitGen converts JSON netlists into schematics through validation, component placement, wire routing, and rendering. This article explains each stage using an RC low-pass filter.

<!-- truncate -->

## Netlist structure

<span id="start-with-six-terminals" />

In the [RC filter example](/docs/examples#rc-low-pass-filter), the resistor connects the input to the output. The capacitor connects the output to the source return.

```json
{
  "components": [
    {"id": "V1", "type": "ac_source", "value": "1 V"},
    {"id": "R1", "type": "resistor", "value": "1.6 kΩ"},
    {"id": "C1", "type": "capacitor", "value": "100 nF"}
  ],
  "nets": [
    {"name": "INPUT", "pins": ["V1.p", "R1.a"]},
    {"name": "OUTPUT", "pins": ["R1.b", "C1.a"]},
    {"name": "RETURN", "pins": ["V1.n", "C1.b"]}
  ]
}
```

Each entry in `components` identifies a part and its symbol type. Each entry in `nets` groups terminals that share an electrical connection. A net specifies connectivity independently of the number of branches, bends, and segments in the drawing.

<figure>

![Connectivity diagram pairing V1.p with R1.a, R1.b with C1.a and V1.n with C1.b](/img/blog/rc-nets.svg)

<figcaption>Each row pairs two terminals on the same net.</figcaption>
</figure>

The engine can look up the terminals in a net or find the net for a terminal. For example, `R1.b` belongs to `OUTPUT`, which also contains `C1.a`.

## Netlist validation

<span id="what-can-go-wrong-before-drawing" />

The `validate_model()` function resolves symbols, checks terminal references, and constructs a `CircuitModel`. It rejects a pin assigned to multiple nets. See [engine.py](https://github.com/git-ishaan-kumar/circuitgen/blob/v1.1.0/src/circuitgen/engine.py).

Removing `C1.b` from `RETURN` leaves a structurally valid reference to `V1.n`. Electrical rule checking (ERC) can flag the unused capacitor pin and dangling net. Python's `validate()` reports structural validity and includes a separate electrical report for valid models. Calculating the filter's attenuation requires electrical analysis with source and load assumptions.

## Layout selection

<span id="choosing-a-drawing-method" />

The following diagram shows the available rendering paths for a netlist dictionary. Structural validation precedes layout selection.

<figure>

![Validated input tries a compact layout when eligible, then exact bridge recognition, otherwise verified general routing, before SVG styling and export](/img/blog/engine.svg)

<figcaption>All three drawing paths can produce SVG, PNG, and PDF images.</figcaption>
</figure>

The compact renderer handles a subset of two-terminal networks with one battery or DC voltage source. It groups series and parallel sections, calculates their dimensions, and places components within those bounds. `_LayoutUnavailable` triggers fallback to general rendering. Other validation errors propagate.

The general SVG path checks for supported circuit patterns before routing. Exact matches for a Wheatstone bridge or a full-wave rectifier can use a conventional diamond layout. Rectifier matching checks diode orientation. The example filter uses an AC source and matches neither bridge pattern, so it uses general routing.

## Component placement

<span id="where-to-put-the-symbols" />

The placement algorithm builds a graph of components based on shared nets. The graph identifies disconnected groups and helps arrange related components in layers independently of their order in the JSON array. The engine also considers placements for controllers, integrated circuits, and functional blocks. For multi-pin symbols, the sides from which signals exit affect routing. See [placement.py](https://github.com/git-ishaan-kumar/circuitgen/blob/v1.1.0/src/circuitgen/placement.py).

The initial filter placement puts the source, resistor, and capacitor in a row. Dashed lines indicate intended connections. These guides can be diagonal or intersect symbols.

<figure>

![Initial placement preview with V1, R1 and C1 in a row and dashed guides between their terminals](/img/blog/rc-placement.svg)

<figcaption>Initial placement. The dashed lines are connection guides.</figcaption>
</figure>

Symbol rotation and mirroring change each pin's position in the drawing. The router evaluates candidate placements and scores their verified routes. The selected placement rotates `C1` by 90 degrees. Its upper pin aligns with the resistor and its lower pin aligns with the source return.

## Wire routing

<span id="finding-a-path-for-a-wire" />

The mesh router builds horizontal and vertical tracks from regularly spaced coordinates, exact pin positions, and nearby half-unit offsets. Including the pin coordinates allows routes to meet terminals that fall between the regular tracks. See [routing.py](https://github.com/git-ishaan-kumar/circuitgen/blob/v1.1.0/src/circuitgen/routing.py).

Manhattan distance is the sum of horizontal and vertical distances between two points. It is a lower bound for the length of an orthogonal wire. A component body can block the shortest path and require a longer route around it.

<figure>

![Conceptual routing example with a blocked straight path and a legal orthogonal detour above a component body](/img/blog/obstacle.svg)

<figcaption>The solid path clears the body with four right-angle turns.</figcaption>
</figure>

`_MeshRouter._search()` uses a priority queue. Each candidate's priority combines the accumulated cost with the Manhattan distance to the nearest goal. The cost includes wire length and penalties for bends and crossings. The search records both the current point and the incoming direction because the cost of the next move depends on whether it adds a bend.

### Multi-terminal nets

<span id="how-a-branch-joins-a-net" />

For a net with several pins, the router builds a connected tree. It starts at the pin with the lowest total Manhattan distance to the other pins. It then selects a nearby unconnected terminal and searches for a path to the tree. Subsequent wires can join a track already in the tree.

Earlier routes can limit the tracks available to later nets. The router tries orders that prioritize local or interface connections and can fall back to orders based on fanout or span. Routing failures can trigger another placement or increased spacing between components.

The filter has two terminals per net. The following figure shows the selected paths and their pin endpoints with the symbols omitted.

<figure>

![Three horizontal routed segments with pin endpoints labeled, leaving gaps for the source, resistor and capacitor](/img/blog/rc-paths.svg)

<figcaption>The selected routes, shown without the component symbols.</figcaption>
</figure>

## Wire crossings

<span id="when-two-lines-cross" />

A junction joins wires on the same net. CircuitGen draws a wire jump to distinguish an unrelated crossing from a junction. A route can fail verification when there is insufficient space to draw a clear jump.

`verify_display_connectivity()` checks that displayed paths reach the correct terminals and form a continuous connection for each net. Geometry checks also reject wires through component bodies, contact with unrelated pins, and invalid intersections.

The integration test compares the routed pin mapping with the original JSON. This catches changes that produce internally consistent wire paths for the wrong connections. See [test_example_integration.py](https://github.com/git-ishaan-kumar/circuitgen/blob/v1.1.0/tests/test_example_integration.py).

## Rendering and export

<span id="the-finished-filter" />

<figure>

![Finished schematic with the resistor across the top, vertical capacitor on the right and a continuous return wire](/img/rc_low_pass-light.svg)

<figcaption>Rotating C1 lets the return wire run straight back to V1.</figcaption>
</figure>

The SVG renderer draws the symbols, wires, labels, and values. CircuitGen exports the drawing as vector SVG, raster PNG, or PDF containing a rasterized schematic. Save the example netlist as `filter.json` to run the following commands.

```sh
circuit render filter.json -o filter.svg
circuit render filter.json --optimize -o alternative.svg
```

The default router compares a bounded set of candidates. It can also refine a verified general layout for networks of four to eight components. The `--optimize` flag expands the search, so both commands can produce the same drawing. The scoring function considers wire length, bends, area, routed labels, and crossings. A failed candidate cannot replace a verified layout. See [optimization.py](https://github.com/git-ishaan-kumar/circuitgen/blob/v1.1.0/src/circuitgen/optimization.py).

## Netlist and schematic files

CircuitGen 1.2.0 also exports JSON, KiCad, and SPICE. JSON preserves the input fields. The KiCad exporter uses the general router to place editable symbols and connect their pins. The SPICE exporter reads the validated terminal groups directly, so changing a wire bend has no effect on the deck.

```sh
circuit export filter.json -o filter-copy.json
circuit export filter.json -o filter.kicad_sch
circuit export filter.json -o filter.cir --reference-net RETURN --ac-phase V1=0
```

Here `RETURN` becomes node 0. The source has a small-signal magnitude of 1 V and a phase of zero degrees. See the [export guide](/docs/exports) for supported devices and reference selection.

Grid size and search limits bound the work required for routing. A structurally valid netlist can still fail to produce a verified drawing within those limits. For text input, netlist generation takes place before these layout operations. See [From natural language to circuit schematics](/blog/from-natural-language-to-circuit-schematics).
