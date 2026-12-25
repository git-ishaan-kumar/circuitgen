---
title: Python libraries for drawing circuit schematics
description: Compare Python tools for drawing an RL low-pass filter, representing connections, analyzing a circuit, and generating editable KiCad schematics.
slug: python-libraries-for-drawing-circuit-schematics
date: 2026-12-15
authors: [ishaan]
tags: [python, electronics]
tldr:
  - label: Drawing control
    text: 'Schemdraw uses directions and anchors to position symbols, wires, and labels.'
  - label: Circuit analysis
    text: 'Lcapy combines layout constraints and symbolic analysis in the same circuit description.'
  - label: Automatic layout
    text: 'CircuitGen uses `from_netlist()` to place symbols and route wires from groups of connected pins.'
  - label: Editable schematics
    text: 'SKiDL 3 uses schematizer to generate editable KiCad sheets. Use `kicad-cli` to export an existing sheet as SVG.'
---

Python tools for drawing circuit schematics differ in how they represent components, connections, and layout instructions. This article compares Schemdraw, Lcapy, SKiDL, schematizer, KiCad, and CircuitGen using an RL low-pass filter.

<!-- truncate -->

I develop CircuitGen and rendered the CircuitGen example locally. The examples for the other tools follow their project documentation. I did not run those examples or benchmark the tools.

The comparison covers [Schemdraw 0.23](https://pypi.org/project/schemdraw/0.23/), [Lcapy 1.27.1](https://pypi.org/project/lcapy/1.27.1/), [SKiDL 3.0.0](https://pypi.org/project/skidl/3.0.0/), [schematizer 0.3.0](https://pypi.org/project/schematizer/0.3.0/), KiCad 10, and CircuitGen. The KiCad and SPICE examples use CircuitGen's engineering exporters.

## Circuit representations

<span id="decide-what-you-want-to-keep" />

A drawing script specifies how to construct a figure. It can place a resistor horizontally, attach a wire to one end, and position a label above the symbol. This gives the author control over the appearance of the schematic.

A netlist specifies which component terminals share an electrical connection. A program can use those connections for schematic layout or circuit analysis, depending on the information in the netlist and the models available. For example, an analysis package needs a definition of the input signal to calculate the response of a filter. A voltage label on a drawing alone does not define that signal.

An electronic design automation (EDA) project can also store symbol library references, manufacturer part numbers, and footprints. A footprint defines the arrangement of pads for a component on a printed circuit board (PCB). Exporting a schematic as SVG preserves the figure but does not create an editable board design.

## RL filter example

<span id="rc-filter-example" />

<span id="one-filter-three-descriptions" />

An AC voltage source drives a 10 mH inductor in series with a 100 Ω resistor. The output voltage is measured across the resistor.

<figure>

![CircuitGen schematic of an AC source, series inductor, and resistor in a closed loop](/img/blog/rl-low-pass.svg)

<figcaption>The voltage across the resistor is the filter output.</figcaption>
</figure>

The resistor and source share a return node. Each of the following examples represents that connection differently.

### Schemdraw

<span id="schemdraw-gives-you-the-pen" />

[Schemdraw](https://schemdraw.readthedocs.io/en/latest/usage/start.html) builds a figure from a sequence of drawing operations. By default, the next element can start at the endpoint of the preceding element. Each operation can specify a direction, a position, and a label.

```python
import schemdraw
import schemdraw.elements as elm

with schemdraw.Drawing(file="filter.svg") as drawing:
    source = elm.SourceSin().up().label("1 V")
    elm.Inductor().right().label("10 mH")
    elm.Resistor().down().label("100 Ω")
    elm.Line().to(source.start)
```

The source extends upward, the inductor extends to the right, and the resistor extends downward. The final line connects the resistor to `source.start`, the starting point of the source symbol.

An anchor identifies a position on a drawing element. Using the source anchor avoids calculating the length of the return wire. If the inductor length changes, the line still ends at the same terminal. [Anchors and relative positioning](https://schemdraw.readthedocs.io/en/latest/usage/placement.html) also support branches that start at a specific pin and elements aligned to a common point.

This approach works well for annotated figures. For example, the drawing script can reserve space beside the resistor for a voltage arrow. A program that starts with arbitrary netlist data needs additional logic to choose the drawing sequence, directions, and anchors.

### Lcapy

<span id="lcapy-puts-the-nodes-in-the-description" />

[Lcapy](https://lcapy.readthedocs.io/) supports symbolic circuit analysis. Its [schematic syntax](https://lcapy.readthedocs.io/en/latest/schematics.html) combines netlist entries with layout constraints. This example uses a time-dependent input voltage `v(t)`.

```python
from lcapy import Circuit

circuit = Circuit("""
V1 1 0 {v(t)}; down
L1 1 2 10e-3; right
R1 2 0_2 100; down
W 0 0_2; right
""")
circuit.draw("filter.pdf")
```

The fields before each semicolon describe the circuit. Inductor `L1` connects nodes `1` and `2`. Resistor `R1` also connects to node `2`, which identifies the output. The wire element `W` joins the return positions `0` and `0_2`.

The directions after the semicolons constrain the layout. Lcapy calculates positions from these constraints and supports ground conventions that can simplify return connections. Rendering uses LaTeX and Circuitikz, which need to be available in the drawing environment.

The same circuit description can support analysis. For example, a symbolic calculation can express the output voltage in terms of the input, resistance, and inductance. Changing a component value then affects the calculation as well as the drawing.

### CircuitGen

<span id="circuitgen-starts-with-terminal-groups" />

CircuitGen accepts a Python dictionary in its [JSON netlist format](/docs/netlists). The `components` array describes the symbols and values. The `nets` array groups the terminals by connection.

```python
from circuitgen import from_netlist

parts = [
    {"id": "V1", "type": "ac_source", "value": "1 V"},
    {"id": "L1", "type": "inductor", "value": "10 mH"},
    {"id": "R1", "type": "resistor", "value": "100 Ω"},
]
nets = [
    {"name": "INPUT", "pins": ["V1.p", "L1.a"]},
    {"name": "OUTPUT", "pins": ["L1.b", "R1.a"]},
    {"name": "RETURN", "pins": ["V1.n", "R1.b"]},
]
result = from_netlist({"components": parts, "nets": nets}, output="rl.svg")
```

The `RETURN` net connects `V1.n` to `R1.b`. The netlist specifies both endpoints and leaves the wire path to the router. Similarly, `OUTPUT` names the connection between `L1.b` and `R1.a`. A physical output connector would require a separate component.

This representation is longer than the Schemdraw script for a single filter. It is useful when another program already supplies the components and connections. Adding a branch requires editing the netlist, and CircuitGen recalculates the layout. The input provides less control over the exact location of the resistor or its label.

CircuitGen implements its own symbols, placement, and routing. It does not use Schemdraw to render the circuit. Its optional AI generation step produces a draft netlist in the same format. A saved netlist can be reviewed and rendered offline.

The same `parts` and `nets` can supply an editable KiCad sheet, a JSON file, or a SPICE deck. The AC source requires an explicit phase. The source and resistor share the reference node `RETURN`.

```python
from circuitgen import SpiceOptions, export_netlist

data = {"components": parts, "nets": nets}
export_netlist(data, output="rl.json")
export_netlist(data, output="rl.kicad_sch")
export_netlist(
    data,
    output="rl.cir",
    spice=SpiceOptions(reference_net="RETURN", ac_phase_degrees={"V1": 0}),
)
```

The SPICE file describes the devices and connections. Calculating the frequency response requires an external simulator.

## SKiDL and schematizer

<span id="skidl-and-editable-schematics" />

[SKiDL](https://devbisme.github.io/skidl/) represents parts, pins, and nets as Python objects. A function can define a complete sensor channel, including its filter, and a loop can create several instances. Each channel can have a separate output while sharing supply and return nets.

For the RL filter, the script selects parts from a library and connects their pins to the input, output, and return nets. In a board design, an input connector can represent the connection to an external signal generator. The generator itself then stays outside the board design.

SKiDL supports netlist generation and, in the version covered here, automatic schematic generation. The [SKiDL 3.0 release notes](https://devbisme.github.io/skidl/skidl-three-dot-zero-dot-zero-release-2026-10-16.html) describe the use of [schematizer](https://github.com/devbisme/schematizer) for placement and routing. SKiDL's `generate_schematic()` can produce editable KiCad sheets. Its `generate_svg()` can export the placed and routed design as linked SVG pages.

Programs that already produce hierarchical circuit data can also [use schematizer directly](https://pypi.org/project/schematizer/). Its JSON schema describes the symbols, pins, and hierarchy needed for layout. CircuitGen and schematizer use different schemas. Converting between them requires mapping those fields and their connections.

## KiCad schematic export

<span id="starting-from-kicad" />

For an existing KiCad schematic, a Python build script can call [KiCad's command line](https://docs.kicad.org/10.0/en/cli/cli.html) to export the sheets.

```python
import subprocess

subprocess.run(
    ["kicad-cli", "sch", "export", "svg", "filter.kicad_sch"],
    check=True,
)
```

This command requires `kicad-cli` on PATH and an existing `filter.kicad_sch` file. The SVG uses the layout stored in the schematic.

Generating a new KiCad file involves more than exporting one. The [schematic format reference](https://dev-docs.kicad.org/en/file-formats/sexpr-schematic/) describes the symbol definitions, instances, wires, and junctions that a generator must represent. A tool that writes this format can handle those details for a Python application.

## Feature comparison

<span id="a-comparison-by-task" />

The table summarizes the documented workflows used in this comparison. Available output formats can depend on the installed rendering tools.

| Tool | Python API | Offline drawing | Netlist-driven drawing | Auto placement | Auto wire routing | SVG export | PNG export | PDF export | AI text input | Electrical analysis | Editable KiCad sheets |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Schemdraw | ✓ | ✓ | — | — | — | ✓ | ✓ | ✓ | — | — | — |
| Lcapy | ✓ | ✓ | ✓ | ✓* | — | — | ✓ | ✓ | — | ✓ | — |
| SKiDL 3 | ✓ | ✓ | ✓ | ✓† | ✓† | ✓ | — | — | — | — | ✓ |
| schematizer | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | — | — | — | — | ✓ |
| KiCad | — | ✓ | — | — | — | ✓ | — | ✓ | — | ✓ | ✓ |
| CircuitGen | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | — | ✓ |

A check marks a capability available in the workflows covered here. A dash means it is outside the workflow shown. Schemdraw's PNG and PDF exports use its Matplotlib backend. The KiCad example calls the CLI from Python.

\* Lcapy places symbols from orientation constraints and uses explicit wire elements.  
† SKiDL delegates automatic placement and routing to schematizer.

CircuitGen can produce SVG, PNG, PDF, JSON, KiCad, and SPICE files from the RL filter. Its [KiCad and SPICE component sets](/docs/exports#component-support) are smaller than its drawing catalog. For projects that already use KiCad libraries and footprints, the SKiDL workflow keeps those part choices in the design.

All six workflows can run locally once the required packages, symbol libraries, and rendering tools are installed. CircuitGen's optional text generation requires a provider connection.

For a figure with precise annotation placement, Schemdraw provides direct drawing controls. For a calculation such as the filter's frequency response, Lcapy supports symbolic analysis, and [KiCad's simulator](https://docs.kicad.org/10.0/en/eeschema/eeschema.html) can use suitable device models. Electrical rule checks alone do not calculate frequency response.

For PCB work, the design also needs footprint assignment and board layout. Automatic schematic routing draws connections between symbols. Copper trace routing on a board is a separate operation.

For automatic rendering from a list of terminals, the [CircuitGen installation guide](/blog/getting-started-with-circuitgen) includes a complete offline example. To compare how each tool handles revisions, add a second filter stage. The change requires additional drawing operations in Schemdraw, node and layout entries in Lcapy, or component and net entries in CircuitGen.
