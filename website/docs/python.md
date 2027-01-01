---
title: Python
description: Use CircuitGen Python functions to generate schematics from descriptions or netlists, validate connections, render SVG, PNG, and PDF, and customize appearance.
---

import useBaseUrl from '@docusaurus/useBaseUrl';

# Python

<div className="docs-reading-time"><strong>Estimated read</strong><span>~4-7 min</span></div>

<div className="docs-tldr">
  <strong>TL;DR</strong>
  <ul>
    <li><strong>Generate from text:</strong> <code>generate(description, provider=..., model=..., api_key=..., output=...)</code> requires an explicit provider and model, network access, and a key passed with <code>api_key=</code> or set in that provider's environment variable.</li>
    <li><strong>Work from JSON:</strong> <code>from_netlist(netlist, output_format=...)</code> validates and saves <code>circuit.svg</code> in the current directory without an API key. Pass <code>output=None</code> to keep the result in memory.</li>
    <li><strong>Check or draw:</strong> <code>validate(netlist)</code> reports structural errors and available electrical checks; it does not simulate the circuit. <code>render(netlist, output_format=...)</code> returns SVG text by default and can return PNG or PDF bytes.</li>
    <li><strong>Defaults:</strong> <code>generate()</code> saves SVG in the current directory and uses a 120-second request timeout. Set <code>output</code>, <code>output_format</code>, and <code>timeout</code> to change them.</li>
  </ul>
</div>

The offline examples below use this small LED circuit. Download it as `led.json`:

<a className="docs-download" href={useBaseUrl('/examples/led.json')} download="led.json"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v8m0 0 3-3m-3 3L5 7M3 12v2h10v-2" /></svg> Download led.json</a>

Load the file once at the start of your script:

```python
import json
from pathlib import Path

netlist = json.loads(Path("led.json").read_text(encoding="utf-8"))
```

## Check a netlist with `validate()`

Call `validate()` when you want to find missing components, invalid pins, or other connection errors before drawing anything. It takes a netlist dictionary and does not create a file.

```python
from circuitgen import validate

check = validate(netlist)
if check.valid:
    print("Netlist is valid")
else:
    print(check.errors)
```

The returned `ValidationResult` includes:

- `valid`: whether structural validation passed.
- `errors`: structural problems found, if any.
- `electrical_report`: the electrical checks that ran.

Validation does not simulate the circuit or guarantee electrical safety.

## Generate schematics from netlists with `from_netlist()`

Use `from_netlist()` when you already have a netlist and want a saved schematic plus access to its connections and SVG. It validates and renders the netlist without an API key or internet access.

```python
from circuitgen import from_netlist

result = from_netlist(netlist, output="led.svg")
print(result.output_path)
```

By default, `from_netlist()` saves `circuit.svg` in the current working directory. You can change the output with:

- `output="path/to/file.svg"` to choose a filename or directory.
- The filename extension (`.svg`, `.png`, or `.pdf`) to choose the format.
- `output_format="png"` or `output_format="pdf"` to choose the format explicitly.

The input dictionary is left unchanged.

<div className="docs-schematic docs-schematic--compact">
  <img className="docs-schematic--dark" src={useBaseUrl('/img/led-dark.svg')} alt="Rendered LED circuit" />
  <img className="docs-schematic--light" src={useBaseUrl('/img/led-light.svg')} alt="Rendered LED circuit" />
</div>

## Generate schematics from descriptions with `generate()`

Use `generate()` when you want to describe a circuit in words. The provider creates a netlist; CircuitGen checks it, renders it, and saves the schematic. This needs network access and an API key for your chosen provider.

### Set up your key

Choose one of these options to provide your API key. Use the environment variable named for your provider (see [AI Providers](./ai-providers.md)), or pass the key to `generate()` with `api_key=`. CircuitGen does not read keys saved in CLI Settings. Avoid putting real keys directly in source code.

### Option 1: Set an environment variable in your shell

Set the provider's environment variable before starting Python:

```sh
# macOS or Linux
export YOUR_PROVIDER_API_KEY="YOUR_API_KEY"
```

```powershell
# PowerShell
$env:YOUR_PROVIDER_API_KEY = "YOUR_API_KEY"
```

### Option 2: Load a `.env` file

Use a package such as `python-dotenv` to load the file. CircuitGen does not read `.env` files itself. Install `python-dotenv`, then load the file before calling `generate()`:

```sh
python -m pip install python-dotenv
```

```dotenv
YOUR_PROVIDER_API_KEY=your-key-here
```

```python
import os
from dotenv import load_dotenv
from circuitgen import generate

load_dotenv()
result = generate(
    "A battery powering an LED through a resistor.",
    provider="YOUR_PROVIDER",
    model="YOUR_MODEL_ID",
    api_key=os.environ["YOUR_PROVIDER_API_KEY"],
)
```

### Option 3: Pass the key to `generate()`

Use this when your application gets the key from a secret manager or another secure source:

```python
result = generate(
    "A battery powering an LED through a resistor.",
    provider="YOUR_PROVIDER",
    model="YOUR_MODEL_ID",
    api_key=api_key,
)
```

### Choose a provider and model

Pass both `provider` and `model` when you want a specific combination. The model ID must be available to your key:

```python
from circuitgen import generate

result = generate(
    "A 9 V battery connected in series with a 360 Ω resistor and a red LED.",
    provider="YOUR_PROVIDER",  # Replace with your provider.
    model="YOUR_MODEL_ID",     # Replace with a model available to your key.
    api_key="YOUR_API_KEY",    # Replace with your provider's API key.
    output="led.svg"
)
print(result.output_path)
```

Replace the provider and model placeholders with values your account can use, and provide that provider's API key using one of the options above. `provider` and `model` are required; CircuitGen does not choose either automatically. A model or key saved in CLI Settings is not used by the Python library.

`generate()` uses these defaults:

- **Output:** `circuit.svg` in the current working directory. Set `output="path/to/file.svg"` to choose another path.
- **Format:** SVG. Choose PNG or PDF with the filename extension or `output_format`.
- **Timeout:** 120 seconds. Set `timeout=60` to use 60 seconds, for example.
- **Retries and clarifications:** both off. Turn them on with `retry_transient=True` or `clarify=True`.

Review generated values and connections before using a design.

## Edit a netlist with `edit()`

`edit()` accepts a netlist dictionary, a JSON file path (a string or `Path`), or a raw JSON object string. It sends the netlist and an instruction to the selected AI provider. It returns an `EditResult` with a structurally valid candidate, a list of changes, and an electrical rule report.

```python
from circuitgen import edit, export_netlist, load_netlist

original = load_netlist("rc_low_pass.json")
result = edit(original, "Change R1 to 3.3 kOhm", provider="gemini", model="YOUR_MODEL_ID")
for change in result.changes:
    print(change.entity, change.reference, change.before, change.after)
print(result.electrical_report.format_text())
export_netlist(result.netlist, output="edited.json")
```

Set the provider key as for `generate()`, or pass `api_key=`. The original dictionary remains available for comparison. Review the candidate before saving or rendering it. `ProviderRequestError` reports provider failures, `EditProposalError` indicates malformed edit data, and `EditValidationError` indicates an invalid proposed change. An empty change list means the edit produced no changes.

## Build a bill of materials with `bom()`

`bom()` validates a netlist and returns a deterministic `BomResult`. The operation is offline and does not modify the netlist. Physical parts, unknown physical status, and excluded ideal or virtual elements remain separately represented.

```python
from circuitgen import bom, bom_csv, bom_json, load_netlist

netlist = load_netlist("led.json")
result = bom(netlist, series="E24")
print(bom_json(result))
with open("led-bom.csv", "w", encoding="utf-8", newline="") as output:
    output.write(bom_csv(result))
```

Pass optional `PartMetadata` objects in a mapping keyed by component reference to supply manufacturer, part number, footprint, tolerance, rating, or physical status. Matching nominal values alone do not establish part identity. Parts are grouped only when the explicit manufacturer, part number, value, pins, and supplied specifications match. `bom_table(result)` provides plain terminal output.

Ideal sources and virtual components appear in `excluded`. Ambiguous batteries and custom parts without known physical status appear in `unknown`. The report preserves original values and references in all categories.

Preferred-value suggestions are optional. For supported positive resistor, capacitor, and inductor values, CircuitGen reports the nearest value in E6, E12, E24, or E96 and the signed percentage difference. A tie selects the lower value. Suggestions leave the input unchanged. Check component ratings and the resulting circuit behavior before using a suggested value.

## Solve a DC operating point with `dc_operating_point()`

`dc_operating_point()` solves node voltages and component currents offline by modified nodal analysis. It supports resistors, batteries and DC voltage sources, DC current sources, capacitors (open circuits at DC), inductors (shorts at DC), and ground markers. Diodes, LEDs, transistors, op-amps, switches, AC sources, and custom parts raise `DcAnalysisError` instead of being approximated, because the netlist carries no device model parameters for them.

The reference (0 V) net comes from a connected `ground` component or from `reference_net`. A net merely named `GND` is only a label and does not establish a reference, matching SPICE export.

```python
from circuitgen import dc_operating_point, load_netlist

netlist = load_netlist("voltage_divider.json")
result = dc_operating_point(netlist, reference_net="GND")
print(result.node_voltages["VOUT"])   # 3.0 (volts)
print(result.branch_currents["V1"])   # -0.003 (amperes)
print(result.format_text())
```

The returned `DcOperatingPointResult` contains `reference_net`, `node_voltages` (volts, including the reference net at `0.0`), `branch_currents` for voltage sources and inductors, and `component_currents` for every non-ground component. Source currents flow from `p` to `n` through the source, as in SPICE, so a source supplying power reports a negative current. Resistor, capacitor, and inductor currents flow from `a` to `b`. Use `result.as_dict()` for a JSON-ready dictionary.

Missing or conflicting references, floating nets with no DC path to the reference, singular circuits such as parallel unequal voltage sources, unsupported components, unconnected terminals, and missing or invalid values raise `DcAnalysisError` with a machine-readable `code` attribute. This is an ideal-component DC solve, not a substitute for a full simulator or for checking component ratings.

## Work with `CircuitResult`

`generate()` and `from_netlist()` both return a `CircuitResult`. You can use it after saving a file or keep it for another export.

| Attribute | What it contains |
| --- | --- |
| `svg` | The schematic as SVG text, even when you saved a PNG or PDF. |
| `netlist` | The netlist with recognized component values normalized. |
| `model` | The parsed circuit model and its connections. |
| `output_path` | The saved file's path, or `None` when no file was saved. |
| `output_format` | The selected format: `svg`, `png`, or `pdf`. |
| `electrical_report` | The electrical checks performed on the circuit. |

Use these methods to work with the result:

- `save(path)`: save the schematic to a file. The extension selects SVG, PNG, or PDF.
- `encode(format)`: return the content directly, as SVG text or PNG/PDF bytes.

```python
result.save("led.pdf")
pdf_bytes = result.encode("pdf")
```

To avoid writing the initial file, pass `output=None` to `generate()` or `from_netlist()`. You can save the returned result later. If `from_netlist()` cannot render an input, it raises `NetlistRenderError`; its `netlist` attribute keeps the supplied input.

## Export a netlist

Use `export_netlist()` to write a netlist in a selected format or `encode_netlist()` to return the encoded content in memory. Both accept a netlist dictionary, including `result.netlist` from `generate()`. To request a dictionary without rendering an image, call `generate_netlist(prompt, provider=..., model=...)` with the same provider credentials.

The following example uses `led.json` and the [RC low-pass filter](/docs/examples#rc-low-pass-filter). It runs offline.

```python
from circuitgen import SpiceOptions, encode_netlist, export_netlist, load_netlist

led = load_netlist("led.json")
sheet = export_netlist(led, output="led.kicad_sch")
print(sheet.device_map)
json_text = encode_netlist(led, output_format="json").content

rc = load_netlist("rc_low_pass.json")
deck = export_netlist(
    rc, output="filter.cir",
    spice=SpiceOptions(reference_net="RETURN", ac_phase_degrees={"V1": 0}),
)
print(deck.net_map)
```

- **JSON:** Preserves supplied component values, connections, and explicit pin lists. Structural validation runs without drawing the circuit.
- **KiCad:** Creates an editable single-sheet schematic with embedded symbols. See the [export guide](./exports.md#component-support) for supported parts and pin numbering. Embedded symbols use passive electrical pin types, and KiCad may report library registration warnings. Review package pinouts and assign footprints separately.
- **SPICE:** Exports ideal passives and sources, and supports explicit model bindings for other parts. See the [SPICE export guide](./exports.md#spice) for reference nodes, AC phase, and external models. Export does not run a simulator or add analysis commands.
- **Images:** Use `image=ImageOptions(color="#336699", optimize=True)` for SVG, PNG, or PDF. Import `ImageOptions` from `circuitgen`.

Existing files require `overwrite=True`. Unsupported components raise `ExportError` with a structured `diagnostic`. Inspect successful exports with `result.diagnostics`. Use `validate()` separately for electrical findings. See the [export API](/api#export-netlist) for return types and options.

`CircuitResult.save()` writes images. For JSON, KiCad, or SPICE, pass `result.netlist` to `export_netlist()`. Use `load_netlist()` directly to export the original file without rendering first. See the [export guide](./exports.md) for development setup and component support.

## Render schematics with `render()`

Use `render()` when you only need the finished image content, without a file or a `CircuitResult`. It accepts a netlist dictionary or a validated `CircuitModel`.

```python
from circuitgen import render

svg_text = render(netlist)                        # SVG text by default
png_bytes = render(netlist, output_format="png")  # Image bytes
```

`render()` also supports PDF bytes. Optional parameters include:

- `output_format`: choose `svg`, `png`, or `pdf`; defaults to SVG.
- `style`: pass a `SchematicStyle` to customize appearance.
- `optimize=True`: enable optional layout optimization.

See [Customization](./customization.md) for styling and the [API Reference](/api) for the full parameter list.
