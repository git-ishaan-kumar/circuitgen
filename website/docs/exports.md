---
title: Exports
description: Export CircuitGen netlists as JSON, standalone HTML design reports, editable KiCad schematics, SPICE decks, SVG, PNG, or PDF. Check component support and resolve export errors.
---

import Tabs from '@theme/Tabs';
import TabItem from '@theme/TabItem';

# Exports

<div className="docs-reading-time"><strong>Estimated read</strong><span>~3-6 min</span></div>

<div className="docs-tldr">
  <strong>TL;DR</strong>
  <ul>
    <li><strong>Drawings:</strong> Use SVG, PNG, or PDF for figures, or HTML for a standalone design report with the schematic, tables, and electrical findings.</li>
    <li><strong>Editable files:</strong> Save JSON to reload a circuit in CircuitGen or export a KiCad schematic to edit its symbols and wires.</li>
    <li><strong>Simulation:</strong> Select a reference net and supply a phase for each AC source. Run the exported deck in an external simulator.</li>
    <li><strong>Offline use:</strong> Run <code>circuit export</code> on a JSON file or call <code>export_netlist()</code> with a Python dictionary.</li>
  </ul>
</div>

CircuitGen supports seven export formats. JSON, HTML, KiCad, and SPICE exports use existing netlists and do not require an AI provider.

## Choose a format

| Format | Extension | Contents |
| --- | --- | --- |
| SVG | `.svg` | Vector symbols, wires, and text |
| PNG | `.png` | Bitmap image |
| PDF | `.pdf` | Document containing a rasterized schematic |
| JSON | `.json` | CircuitGen components, values, optional pin declarations, and nets |
| HTML | `.html` | Standalone design report: embedded schematic, component and BOM tables, electrical-check findings, and net list |
| KiCad | `.kicad_sch` | Editable single-sheet schematic with embedded symbols |
| SPICE | `.cir` | Device statements and numbered nodes for external analysis |

CircuitGen reads [JSON netlists](/netlists.md). Keep the source JSON to regenerate a circuit. Changes made in KiCad or a SPICE editor cannot be imported back into CircuitGen.

## Export a circuit

Choose an interface below to export an existing netlist. JSON, HTML, KiCad, and SPICE exports do not require an AI provider.

<Tabs defaultValue="command" groupId="export-interface">
<TabItem value="command" label="Direct commands">

Download the [RC low-pass filter](./examples.md#rc-low-pass-filter) and open a terminal in the download folder. The example uses all seven formats.

```sh
circuit validate rc_low_pass.json
circuit export rc_low_pass.json -o filter.svg
circuit export rc_low_pass.json -o filter.png
circuit export rc_low_pass.json -o filter.pdf
circuit export rc_low_pass.json -o filter.json
circuit export rc_low_pass.json -o filter.html --title "RC low-pass filter" --series E24
circuit export rc_low_pass.json -o filter.kicad_sch
circuit export rc_low_pass.json -o filter.cir --reference-net RETURN --ac-phase V1=0
```

The extension selects the format. For an extensionless path, specify `--format`, for example `circuit export rc_low_pass.json --format svg -o figure`. CircuitGen writes `figure` exactly as supplied. If both the format and extension are present, they must agree. Existing files require `--force`.

See the [CLI reference](/command-line.md#export-a-netlist) for provider input and additional options.

</TabItem>
<TabItem value="interactive" label="Interactive CLI">

Choose **Generate** or **Render** and select **Export format**. The first choice is the default from **Settings → Output**. Changing the selection for one file leaves the saved default unchanged. For JSON, HTML, KiCad, or SPICE, check the destination and select **Save export**.

See the [CLI reference](/command-line.md#interactive-export) for the complete workflow.

</TabItem>
<TabItem value="python" label="Python">

```python
from circuitgen import ReportOptions, SpiceOptions, encode_netlist, export_netlist, load_netlist

data = load_netlist("rc_low_pass.json")
sheet = export_netlist(data, output="editable.kicad_sch")
report = export_netlist(
    data, output="filter.html",
    report=ReportOptions(title="RC low-pass filter", series="E24"),
)
deck = encode_netlist(
    data,
    output_format="spice",
    spice=SpiceOptions(reference_net="RETURN", ac_phase_degrees={"V1": 0}),
)

print(sheet.device_map)
print(deck.net_map)
print(deck.content)
for finding in deck.diagnostics:
    print(finding.code, finding.message)
```

`export_netlist()` saves a file and returns an `ExportResult`. Set `overwrite=True` to replace it. `encode_netlist()` returns the same encoded content in memory. PNG and PDF produce bytes. The other formats produce text.

For AI input, review the dictionary returned by `generate_netlist()` before exporting. A single dictionary can supply multiple exports without repeating the provider request. See the [Python API](/api#export-netlist) and [CLI options](/command-line.md#export-a-netlist).

</TabItem>
<TabItem value="playground" label="Playground">

Open the [Playground](https://circuitgen.vercel.app/playground), load a built-in example or import a UTF-8 JSON file, and select **Render**. Downloads require an up-to-date preview. The menu groups KiCad with schematics and SPICE with netlists.

Image [appearance settings](./customization.md) affect SVG, PNG, PDF, and the schematic embedded in HTML reports. Engineering files use circuit data independently of preview colors and zoom.

</TabItem>
</Tabs>

## Component support

JSON preserves structurally valid netlists, including custom components with explicit pins. Images and HTML reports use the [symbol catalog](/components.md) and require a layout that CircuitGen can draw. KiCad and SPICE support specific component types.

| CircuitGen type | KiCad | SPICE |
| --- | --- | --- |
| `resistor`, `capacitor`, `inductor` | Embedded symbols | Positive resistance, capacitance, or inductance |
| `battery`, `dc_source` | Voltage source symbols | Ideal DC voltage in volts |
| `ac_source` | AC symbol | Positive small-signal magnitude in volts and explicit phase in degrees |
| `current_source` | Embedded symbol | Ideal DC current in amperes |
| `diode`, `led`, `npn`, `pnp`, `nmos`, `pmos`, `opamp`, `ne555` | Embedded symbols | Requires an explicit model or subcircuit binding |
| `switch`, `lamp`, `fuse` | Embedded symbols | Requires a subcircuit binding |
| `ground` | Local ground marker, excluded from BOM and board | Connected reference marker |
| `arduino_uno` and custom components | Generic embedded symbols with named pins | Requires a subcircuit binding |

KiCad export uses the validated netlist and requires a layout CircuitGen can route. Unsupported parts stop SPICE export.

### HTML design report

The `.html` report is a single self-contained file for review, archiving, or sharing. It embeds the schematic as inline SVG and adds a component table with pin connections, a bill of materials (physical items, unknown-status parts, and excluded ideal or virtual elements, with original values preserved), the electrical rule check findings, and a net list. It contains no scripts and loads no external assets, so it opens offline; user-supplied text such as the title, component values, and part metadata is escaped. Output is deterministic and embeds no timestamp.

Set the heading with `--title` or `ReportOptions(title=...)`, and add informational preferred-value suggestions to the BOM with `--series E6|E12|E24|E96` or `ReportOptions(series=...)`. In Python, `PartMetadata` can be supplied per component reference through `ReportOptions(metadata=...)`, and `html_report()` returns the same document as a string without writing a file. `--color` and `--optimize` (or `image=ImageOptions(...)`) style the embedded schematic. Electrical findings are conservative checks, not simulation or a safety guarantee.

### KiCad

Open the `.kicad_sch` file in KiCad's Schematic Editor. The exporter writes schematic format `20250114`. Tests with KiCad 10.0.9 compare the component values and connected terminals in KiCad's XML netlist with the original JSON.

KiCad can assign a different reference to a part, for example `R1` for `Load`. Check `device_map` or the hidden `CircuitGen_ID` field. The embedded symbols use passive electrical pin types. KiCad may report library registration warnings. Check physical pin numbers, assign footprints, and review electrical pin types before PCB work.

The NE555 uses the standard eight-pin package numbering. Generic transistors and op-amps use logical pin numbering that must be matched to the selected physical part. Ground markers retain the original net name and do not join separate nets.

Arduino Uno and custom components export as editable blocks. Custom components use the explicit `pins` list to name their terminals. Pin numbers follow the declared pin order, or CircuitGen's registered order for the Uno. These are schematic numbers. Before using a block for PCB work, verify its physical pinout, assign a footprint, and enable it for board inclusion in KiCad.

### SPICE

The reference net becomes node `0`. Specify its exact name or connect a `ground` component. All ground markers and any explicit selection must agree. A name such as `GND` alone does not select the reference.

The filter uses `RETURN` and a 1 V AC source. `--ac-phase V1=0` sets its phase to zero degrees. Repeat `--ac-phase` for each additional AC source. The exporter uses zero DC bias for these sources. It does not generate transient waveforms.

An ideal DC current source accepts a signed value such as `2 mA`. Positive current flows from `p` to `n`.

Add analysis commands to a working copy before `.end`. Use `net_map` to find the node number for each measurement.

#### Bind an external model

Pass a separate JSON file with `--spice-models` on `circuit export` or `circuit edit`. For example, this binds diode `D1` to an existing `.model DTEST D(...)` definition:

```json
{
  "libraries": ["devices.lib"],
  "models": {
    "D1": {"name": "DTEST", "primitive": "D", "pins": ["a", "b"]}
  }
}
```

```bash
circuit export circuit.json -o modeled.cir --reference-net GND --spice-models bindings.json
```

Use `D` for a diode (anode, cathode), `Q` for a BJT (collector, base, emitter, optional substrate), `M` for a MOSFET (drain, gate, source, bulk), or `X` for a subcircuit. `X` is the default and uses the terminal order in the library's `.subckt` declaration. Each binding must cover every logical pin. Repeat a pin only for an intentional terminal tie, such as a bulk terminal tied to source.

In Python, use `SpiceOptions(reference_net="GND", models={"D1": SpiceModel("DTEST", ("a", "b"), "D")}, libraries=("devices.lib",))`. The interactive CLI and Playground currently export ideal parts without model bindings.

CircuitGen writes `.include` references to the deck. Make the libraries available to ngspice when it runs, and use trusted libraries. CircuitGen checks the binding syntax and connections. ngspice resolves model names and checks the actual library and model compatibility.

## Export errors

| Diagnostic | Action |
| --- | --- |
| `format_conflict` | Match the filename extension to the requested format. |
| `already_exists` | Choose another destination or explicitly allow replacement. |
| `invalid_netlist` | Check component IDs, pin references, and net membership. |
| `unsupported_component` or `missing_model` | Supply a compatible library and explicit model binding, or keep JSON if the part has no simulation model. |
| `missing_field` or `invalid_reference` | Check the reference net and the phase of every AC source. |
| `invalid_value` | Check the quantity and unit for the component type. |
| `invalid_option` | Match options to the format: `--title`/`--series` and `ReportOptions` require HTML, SPICE options require SPICE, and image options require an image or HTML. |

In Python, catch `ExportError` and inspect `exc.diagnostic`. For machine-readable CLI output, add `--json`. The file format still comes from the output path or `--format`.

A successful SPICE export can include `floating_net` or `dangling_net` warnings. Inspect those connections before simulation. Structural validation and [electrical checks](/command-line.md#check-electrical-rules) do not establish that a physical circuit will work.
