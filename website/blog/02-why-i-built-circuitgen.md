---
title: Why I built CircuitGen
description: I built CircuitGen to generate schematics from natural language. A structured netlist lets the drawing engine validate and render the connections locally.
slug: why-i-built-circuitgen
date: 2026-12-17
authors: [ishaan]
tags: [open-source]
tldr:
  - label: Netlists
    text: 'I chose a structured netlist so CircuitGen can check the exact pin connections before drawing a schematic.'
  - label: Local rendering
    text: 'The renderer can move symbols and reroute wires without requesting a new netlist from the AI provider.'
  - label: Project history
    text: 'The first routing engine in SchemAI preceded the Gemini integration and the rename to CircuitGen.'
  - label: Regression tests
    text: 'I compare routed connections with the original netlist and check wire length, bends, and crossings separately.'
---

I built CircuitGen to generate circuit schematics from natural-language descriptions without relying on AI-generated images. I used a structured netlist to separate the choice of components and connections from the placement of symbols and wires.

<!-- truncate -->

## Netlist generation

<span id="what-should-the-model-produce" />

A schematic needs to identify the exact terminals connected by each wire. In a Wheatstone bridge, four resistors form two voltage dividers. A fifth resistor connects the midpoints in this example. Moving one end of that resistor to a supply terminal changes the circuit, even if the drawing still has the familiar diamond shape.

<figure>

![CircuitGen's conventional Wheatstone bridge with a resistor across the middle nodes](/img/wheatstone-light.svg)

<figcaption>The center resistor connects the two arms of the bridge.</figcaption>
</figure>

An image alone makes that error difficult to detect programmatically. A checker would have to identify each symbol, trace the wires to their endpoints, and distinguish junctions from crossings before it could compare the drawing with the requested circuit.

I chose to have the model return the connections directly. Each component has an ID, and each net lists the terminals that share an electrical connection. In the bridge example, the two midpoint nets identify both ends of the center resistor. Those references stay the same whether the drawing uses a diamond or two parallel columns.

This also gave me a way to check the model's output before drawing anything. CircuitGen can reject a reference to an unknown pin or a pin assigned to two nets. A valid reference can still point to the wrong terminal, so reviewing the netlist remains part of the process.

## Schematic rendering

<span id="where-drawing-instructions-fit" />

[Schemdraw](https://schemdraw.readthedocs.io/) provides direct control over symbol positions, directions, and anchors. [Lcapy](https://lcapy.readthedocs.io/en/latest/schematics.html) combines a circuit description suitable for analysis with instructions for drawing the schematic.

For CircuitGen, I wanted the same input format to work for a short series circuit and for a controller with many pins. Asking a language model for drawing instructions would also require it to account for symbol dimensions, pin positions, and the space needed for labels. Changing the length of one symbol could require several new wire coordinates.

I put those calculations in the local renderer. It can reposition a symbol, recalculate the pin locations, and route the affected wires using the original connections. With a saved netlist, I can reproduce a layout problem without repeating the provider request.

## From SchemAI to CircuitGen

<span id="from-schemai-to-a-library" />

The [first routing engine](https://github.com/git-ishaan-kumar/circuitgen/commit/49f53c45854659ae660be2a3a51efe529165ac6d) preceded the Gemini integration. I originally called the project SchemAI. By the time I [renamed it to CircuitGen](https://github.com/git-ishaan-kumar/circuitgen/commit/6b92f78bcf1704a7cd9e85fa01e82981a388b9c2), it already included a general circuit model, reusable symbols, graph-based placement, wire routing, and electrical checks.

I kept the compact layout for supported series and parallel circuits as the general router developed. A battery, resistor, and LED fit in a single loop. A controller needs more space around individual pins, especially when several signals leave the same side of the symbol.

Some circuits also have a conventional layout that makes their connections easier to identify. CircuitGen uses a diamond for a recognized Wheatstone bridge. The recognition rules need to be specific. An extra component can change the network, and the direction of each diode matters in a full-wave bridge rectifier. The tests cover both cases.

## Testing and validation

<span id="a-drawing-can-regress-in-two-different-ways" />

I test connectivity and readability separately. A shorter wire can introduce an unintended junction. A drawing that preserves every connection can still have unnecessary bends or crossings.

For connectivity, the tests compare the terminals joined by the routed paths with the original netlist. For layout changes, measurements such as wire length and crossing count help identify regressions in representative circuits. These measurements have limits. A slightly longer route can make two branches easier to distinguish.

The examples in the repository provide fixed inputs for reviewing changes. Running two versions of the router on the same JSON isolates the effect of the code change. The [schematic engine article](/blog/how-circuitgen-draws-a-circuit) follows one of these examples from the netlist to the final SVG.

## Python library and CLI

<span id="what-changed-when-other-people-could-use-it" />

When I packaged CircuitGen as a Python library, I made the netlist available alongside the SVG and electrical report. This lets a script inspect the connections, save the JSON, and create SVG, PNG, or PDF drawings from the same circuit.

I used that separation again for the [engineering exports](/blog/engineering-exports) in CircuitGen 1.2.0. KiCad needs symbol positions, pin numbers, and junctions. SPICE needs device values and a list of connected nodes. Both exporters start with the validated netlist, so a SPICE export can proceed without finding a wire route.

The [1.1.0 changelog](https://github.com/git-ishaan-kumar/circuitgen/blob/main/CHANGELOG.md) credits TheElephantCoder with 17 merged pull requests. That release added commands for symbol discovery and electrical rule checking. Both are useful when investigating a rejected netlist. The `circuit symbols` command lists supported component types, and `circuit erc` reports electrical findings separately from rendering.

The documentation and [browser playground](/blog/circuitgen-in-the-browser) share example netlists with the repository. An edited example can be downloaded as JSON and rendered again with the local CLI.

Two areas I want to improve are the number of routing attempts needed for dense circuits and the information available when routing fails. A diagnostic that identifies the blocked pins and nearby obstacles would make those failures easier to investigate. Keeping [AI generation separate from rendering](/blog/from-natural-language-to-circuit-schematics) means I can use the exact circuit that triggered the failure as a regression test.
