---
title: Customization
description: Export schematics as SVG, PNG, or PDF and configure appearance, output paths, and saving behavior in Python or the CLI.
---

import useBaseUrl from '@docusaurus/useBaseUrl';
import Tabs from '@theme/Tabs';
import TabItem from '@theme/TabItem';

# Customization

<div className="docs-reading-time"><strong>Estimated read</strong><span>~4-7 min</span></div>

<div className="docs-tldr">
  <strong>TL;DR</strong>
  <ul>
    <li><strong>Formats:</strong> SVG is the default vector output. PNG is raster; PDF currently contains a rasterized schematic. There are no public width, height, or DPI controls.</li>
    <li><strong>Appearance:</strong> <code>SchematicStyle</code> supports background, component, wire, and text colors plus ID/value visibility. Defaults are transparent background, black base ink, and visible IDs and values. Colors use six-digit <code>#RRGGBB</code> hex codes.</li>
    <li><strong>Saving:</strong> Python writes <code>circuit.svg</code> in the current directory unless given another <code>output</code>; use <code>output=None</code> to keep the result in memory. CLI output settings are saved separately from Python options.</li>
    <li><strong>Choose an interface:</strong> Interactive CLI settings control format, appearance, and save behavior. Direct CLI commands use output extensions and saved CLI appearance preferences. Python uses function parameters and never inherits CLI settings.</li>
  </ul>
</div>

## Output formats

CircuitGen creates an SVG schematic, then exports it in the selected format. SVG stays vector; PNG and PDF are raster outputs.

| Format | Extension | Output characteristics | Default and limitations |
| --- | --- | --- | --- |
| SVG | `.svg` | Vector drawing that scales cleanly and can be edited in vector tools. | Default format. SVG dimensions are calculated from the layout. |
| PNG | `.png` | Raster bitmap at the SVG's intrinsic dimensions (scale 1). | Requires `resvg-py`; there is no public size or scale option. |
| PDF | `.pdf` | PDF page containing a rasterized schematic. | Rasterized at scale 2 and saved at 144 DPI. Requires `resvg-py` and Pillow; there is no public page-size or DPI option. |

PNG and PDF export raise `RuntimeError` with an installation message if their required renderer or image package is unavailable. The format choice, filename, and preferences for each interface are described under [Output and saving behavior](#output-and-saving-behavior).

## Schematic appearance

Pass a `SchematicStyle` to Python's `generate()`, `from_netlist()`, or `render()` to adjust the drawing. Its defaults are listed below.

| Parameter and type | Accepted values | Default | Effect and restrictions |
| --- | --- | --- | --- |
| `background: str` | `"transparent"`, `"white"`, `"black"`, or a six-digit hex color such as `"#20252B"`. | `"transparent"` | Adds a background behind the schematic. Hex must contain exactly six hexadecimal digits after `#`; color names, shorthand, and alpha are invalid. Keywords are lowercase. |
| `component_color: str \| None` | Six-digit `#RRGGBB` or `None`. | `None` | Recolors component symbol strokes and filled symbol parts. |
| `wire_color: str \| None` | Six-digit `#RRGGBB` or `None`. | `None` | Recolors wire strokes and junction dots. |
| `text_color: str \| None` | Six-digit `#RRGGBB` or `None`. | `None` | Recolors component IDs, values, pin labels, and symbol marks such as `+` and `−`. |
| `show_component_ids: bool` | `True` or `False`. | `True` | Shows or hides IDs such as `R1` and `D1`. Pin labels remain visible when IDs are hidden. |
| `show_component_values: bool` | `True` or `False`. | `True` | Shows or hides values such as `360 Ω` or `red`. IDs, pin labels, and source polarity marks remain visible when values are hidden. |

For the three color fields, `None` leaves the base ink unchanged. Since the Python functions' `color` parameter defaults to `"#000000"`, the default base ink is black. `background=None` is invalid. Invalid style colors raise `ValueError`. The visibility fields are annotated as `bool`, but are not strictly type-checked at runtime; pass `True` or `False`.

The Python functions also accept `color: str` (default `"#000000"`) as a single-color ink override. It must be a six-digit hex color or raises `ValueError`. Use `SchematicStyle` to set component, wire, and text colors separately.

### Rendered examples

These four SVGs use the same 9 V battery, 360 Ω resistor, and red LED netlist. They were rendered by CircuitGen. Transparent output is shown on a light panel so the default black ink stays visible in either website theme.

<div className="customization-preview-grid">
  <figure className="customization-preview">
    <div className="customization-preview-canvas"><img src={useBaseUrl('/img/customization/default.svg')} alt="Battery, resistor, and LED with default appearance" /></div>
    <figcaption><strong>Default</strong><br />Transparent background; default ink; IDs and values visible.</figcaption>
  </figure>
  <figure className="customization-preview customization-preview--dark">
    <div className="customization-preview-canvas"><img src={useBaseUrl('/img/customization/dark-background.svg')} alt="Battery, resistor, and LED on black with white ink" /></div>
    <figcaption><strong>Dark background</strong><br /><code>background="black"</code> and white component, wire, and text colors.</figcaption>
  </figure>
  <figure className="customization-preview">
    <div className="customization-preview-canvas"><img src={useBaseUrl('/img/customization/custom-colors.svg')} alt="Battery, resistor, and LED with amber components, blue wires, and dark text" /></div>
    <figcaption><strong>Custom colors</strong><br />Amber components, blue wires, and dark text on white.</figcaption>
  </figure>
  <figure className="customization-preview">
    <div className="customization-preview-canvas"><img src={useBaseUrl('/img/customization/hidden-labels.svg')} alt="Battery, resistor, and LED with component IDs and values hidden" /></div>
    <figcaption><strong>Hidden labels</strong><br />Component IDs and values are off; source polarity marks remain.</figcaption>
  </figure>
</div>

## Configure customization

Use the tab for your interface. Output behavior and format precedence are summarized in the reference below.

<Tabs defaultValue="interactive" groupId="customization-interface">
<TabItem value="interactive" label="Interactive CLI">

1. Run `circuit` and open **Settings → Output**. Choose **Default export format** (SVG, PNG, PDF, JSON, HTML, KiCad, or SPICE) and set the default output directory, overwrite confirmation, automatic opening, and JSON sidecar options. See the [export guide](./exports.md) for component support.
2. Open **Settings → Schematic Preferences**. Choose a transparent, white, black, or custom hex background. Set component, wire, and text colors with the color picker or a hex code; choose **Default** to leave a color unchanged. Toggle component ID and value visibility.
3. Save the settings, then use Generate or Render. Their output directory and filename fields can override the saved folder and name for that schematic. Choosing another format updates the suggested extension for this operation only.

Settings start with output directory `.`, SVG format, overwrite confirmation on, automatic opening off, JSON sidecar off, transparent background, default colors, and both labels visible. A missing folder triggers a create-directory confirmation. If overwrite confirmation is on, the CLI asks before replacing the schematic or sidecar; turn it off to replace without asking.

</TabItem>
<TabItem value="command" label="Command Line">

Use the output extension to choose a format; there is no `--format` flag:

```sh
circuit render led.json -o exports/led.pdf --force
```

For `generate` and `render`, set appearance in the interactive CLI's **Settings → Schematic Preferences**. Direct commands use those saved colors, background, and visibility choices. They use the saved **File format** only when no `-o` path is supplied; with `-o`, its extension selects the format. Direct commands have no flags for appearance, saved output directory, confirmation prompts, automatic opening, or JSON sidecars. Add `--force` when you intend to replace an existing output file.

</TabItem>
<TabItem value="python" label="Python">

Pass `SchematicStyle` and output parameters directly. This example uses separate colors and writes a PNG:

```python
from circuitgen import SchematicStyle, from_netlist

style = SchematicStyle(
    background="white",
    component_color="#B54708",
    wire_color="#0969DA",
    text_color="#24292F",
)
result = from_netlist(netlist, output="exports/led.png", style=style)
```

To hide component IDs and values, set `show_component_ids=False` and `show_component_values=False`. To create a dark drawing, set `background="black"` and choose contrasting component, wire, and text colors. `optimize=True` requests a compact, verified layout when using `generate()`, `from_netlist()`, or `render()`.

Python uses only the parameters passed to its functions; it does not load CLI Settings. `render()` returns SVG text by default or PNG/PDF bytes. `from_netlist()` and `generate()` return a `CircuitResult` and save a file unless `output=None` is passed.

</TabItem>
</Tabs>

## Output and saving behavior

### Format and filename precedence

| Interface and call | Format selection | If the format and filename differ |
| --- | --- | --- |
| Interactive CLI | Generate and Render preselect the saved default. | A manually entered extension must match the selected format. |
| `circuit generate` / `circuit render` | Without `-o`, use the saved image format or SVG if the default is JSON, HTML, KiCad, or SPICE. | Only `.svg`, `.png`, and `.pdf` are accepted. |
| `circuit export` / `export_netlist()` | Infer from the path or specify `--format` / `output_format`. | An explicit format must agree with any extension. |
| Python `generate()` / `from_netlist()` | A recognized `output` suffix is inferred if `output_format` is omitted; otherwise the default is SVG. An explicit `output_format` takes precedence. | Explicit format controls the data but does not rename the file. For example, `output="led.svg", output_format="pdf"` writes PDF content to a `.svg` filename. |
| Python `CircuitResult.save()` | A recognized path suffix is inferred if `output_format` is omitted; otherwise the result's current format is used. An explicit format takes precedence. | The filename is not changed. Without a recognized suffix, `save()` uses the result's current format and does not append an extension. |
| Python `render()` | Uses `output_format` directly, default `"svg"`. | It returns SVG text or PNG/PDF bytes and does not write or infer a filename. |

The Python image functions accept `svg`, `png`, and `pdf` case-insensitively. Unsupported format names raise `ValueError`. For `generate()` or `from_netlist()`, no output path means `circuit.svg` in the current working directory by default. `output=None` suppresses the file write and keeps the result in memory.

### Paths, overwriting, and optional files

The table covers image generation and rendering. For [netlist exports](./exports.md), specify the destination and use `--force` or `overwrite=True` to replace an existing file.

| Behavior | Interactive CLI | Direct CLI commands | Python library |
| --- | --- | --- | --- |
| Default folder | Saved **Output directory**, initially `.` (current working directory). | Current working directory; the saved CLI output directory is not used. | Current working directory; Python does not load CLI folder settings. |
| Default filename | Generate and pasted JSON use `circuit.<format>`; rendering a file uses its stem, such as `led.<format>`. | `circuit.<format>`. | `circuit.svg` for `generate()` and `from_netlist()` with default arguments. |
| Missing folders | Prompts before creating them. | Creates parent folders for `-o` automatically. | `CircuitResult.save()` creates parent folders automatically. |
| Existing file | Prompts by default; disable **Confirm before replacing files** to replace automatically. | Stops with an error unless `--force` is supplied. | Replaced automatically when saving. |
| Open after save | **Open schematic after saving**, off by default, opens the saved file in the system viewer. | Not available. | Not available. |
| JSON sidecar | **Save JSON alongside schematic**, off by default, writes the netlist beside the image with a `.json` suffix. | Not available. | Not automatic; use `result.netlist` and save it yourself if needed. |

Interactive image exports and direct `generate` and `render` commands use the CLI's saved appearance preferences. Python does not inherit any CLI setting, including format, output directory, overwrite behavior, automatic opening, or sidecar behavior.

### Optional layout optimization

The Python functions `generate()`, `from_netlist()`, and `render()` accept `optimize: bool = False`. Set it to `True` to try a bounded set of more compact placements. The engine keeps a candidate only when it routes and passes its connectivity checks; otherwise it keeps the original verified layout. For the CLI, `circuit render` and image exports with `circuit export` support `--optimize`; there is no equivalent flag for `circuit generate` or a saved CLI setting.
