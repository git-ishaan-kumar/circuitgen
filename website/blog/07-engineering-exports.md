---
title: Exporting a circuit to KiCad and SPICE
description: Export a loaded voltage divider from CircuitGen to an editable KiCad schematic and a SPICE netlist. Trace component references and check the output voltage in ngspice.
slug: engineering-exports
date: 2026-12-24
authors: [ishaan]
tags: [netlists, electronics, python]
tldr:
  - label: Source circuit
    text: 'Keep the JSON netlist as the editable CircuitGen input for both exports.'
  - label: KiCad
    text: 'Open the `.kicad_sch` file to edit the symbols, component values, and wiring.'
  - label: SPICE
    text: 'Select `RETURN` as node 0 and run a DC operating point analysis in ngspice.'
  - label: References
    text: 'Check `device_map` and `net_map` before comparing component names and measurements across files.'
---

CircuitGen can export a JSON netlist as an editable KiCad schematic or a SPICE circuit file. This example uses a loaded voltage divider to compare the connections in both files and check the output voltage in ngspice.

<!-- truncate -->

These commands use CircuitGen 1.2.0. All steps use a local netlist and require no AI provider.

## Loaded voltage divider

A voltage divider uses two resistors in series across a supply. The voltage at their junction depends on the resistance between that junction and each supply terminal.

With a 12 V supply, a 2 kΩ upper resistor and a 3 kΩ lower resistor, the unloaded output is 7.2 V. Connecting a 6 kΩ load across the lower resistor changes the output. The lower resistor and the load share both terminals, so their parallel resistance is 2 kΩ. The two halves of the divider now have equal resistance. The expected output is 6 V.

Save the circuit as `divider.json` in UTF-8.

```json
{
  "components": [
    {"id": "Supply", "type": "dc_source", "value": "12 V"},
    {"id": "Upper", "type": "resistor", "value": "2 kΩ"},
    {"id": "Lower", "type": "resistor", "value": "3 kΩ"},
    {"id": "Load", "type": "resistor", "value": "6 kΩ"}
  ],
  "nets": [
    {"name": "IN", "pins": ["Supply.p", "Upper.a"]},
    {"name": "OUT", "pins": ["Upper.b", "Lower.a", "Load.a"]},
    {"name": "RETURN", "pins": ["Supply.n", "Lower.b", "Load.b"]}
  ]
}
```

The two entries to check are `OUT` and `RETURN`. Both include a pin from `Lower` and a pin from `Load`. Connecting the load to `IN` instead of `OUT` would produce a different circuit that could still pass structural validation.

```sh
circuit validate divider.json
circuit render divider.json -o divider.svg
```

The SVG provides a drawing for review. The following exports use the original JSON directly.

## Editable KiCad schematic

```sh
circuit export divider.json -o divider.kicad_sch
```

Open `divider.kicad_sch` in the KiCad Schematic Editor. Select the 6 kΩ resistor and inspect its properties. In this example, its KiCad reference is `R3`. The hidden `CircuitGen_ID` field retains the original name `Load`.

The file includes the symbol definitions, instances, wires, labels, and junctions. Moving a symbol or editing a value in KiCad changes the schematic file. To regenerate the same revision from CircuitGen, make the corresponding change in `divider.json`. CircuitGen currently reads JSON only.

The embedded symbols use logical pins. For a board design, check the physical pin assignments and select footprints separately.

## SPICE netlist

SPICE represents a connection with a node number. Node `0` is the voltage reference. In this circuit the negative supply terminal connects to `RETURN`, so select that net explicitly.

```sh
circuit export divider.json -o divider.cir --reference-net RETURN --json
```

The `--json` flag prints an export report in the terminal. The `.cir` extension selects the file format. The generated file contains the following lines.

```text
CircuitGen
R1 2 0 6E+3
R2 2 0 3E+3
V1 1 0 DC 1.2E+1
R3 1 2 2E+3
.end
```

Each resistor line lists the device name, two nodes, and resistance in ohms. The first two resistors both connect node `2` to node `0`. These are the parallel branches in the JSON. The last resistor connects the positive supply at node `1` to the output at node `2`.

## Component references

Each exporter assigns references according to its own naming rules. The table shows the results for this input.

| JSON ID | Value | KiCad reference | SPICE device |
| --- | --- | --- | --- |
| `Supply` | 12 V | `V1` | `V1` |
| `Upper` | 2 kΩ | `R1` | `R3` |
| `Lower` | 3 kΩ | `R2` | `R2` |
| `Load` | 6 kΩ | `R3` | `R1` |

Comparing `R1` across both files would compare two different resistors. Use the original component ID to look up the reference for each output. The Python API returns the maps alongside the file contents.

```python
from circuitgen import SpiceOptions, encode_netlist, load_netlist

data = load_netlist("divider.json")
sheet = encode_netlist(data, output_format="kicad")
deck = encode_netlist(
    data,
    output_format="spice",
    spice=SpiceOptions(reference_net="RETURN"),
)

print(sheet.device_map["Load"])  # R3
print(deck.device_map["Load"])   # R1
print(deck.net_map["OUT"])       # 2
```

Look up the node again after editing the circuit. Adding a net can change the numbering.

## DC operating point

CircuitGen exports the device connections and values. The choice of analysis belongs to the simulator. Copy `divider.cir` to `divider-op.cir` and insert these lines immediately before `.end`.

```text
.op
.print op v(2)
```

Run the copy in batch mode.

```sh
ngspice -b divider-op.cir
```

On Windows installations that provide a separate console executable, use `ngspice_con.exe -b divider-op.cir`. The operating point gives 6 V at node `2` relative to node `0`. This agrees with the parallel resistance calculation.

To check the unloaded case, remove the `Load` component and its two pin references from a copy of the JSON. Export the revised circuit, check the node map, and repeat the analysis. The output should return to 7.2 V.

## Supported components

The divider uses an ideal source and resistors. A circuit containing an LED can also produce an editable KiCad schematic, but SPICE needs a device model to calculate the LED current. CircuitGen reports a missing model for this case. It does not choose a diode model or omit the LED.

The [export guide](/docs/exports#component-support) lists supported components and options for each format. For AC sources, the [CLI reference](/docs/command-line#export-a-netlist) shows how to specify a small-signal phase.
