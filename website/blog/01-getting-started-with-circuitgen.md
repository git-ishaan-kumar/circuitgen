---
title: Getting started with CircuitGen
description: Install CircuitGen, generate an LED schematic from text, save the netlist with Python, and render JSON offline with the CLI.
slug: getting-started-with-circuitgen
date: 2026-12-19
authors: [ishaan]
tags: [python, tutorials, netlists]
tldr:
  - label: Install
    text: 'Run `python -m pip install circuitgen` with Python 3.10 or newer.'
  - label: Generate from text
    text: 'Run `circuit`, configure a provider, model, and API key, then select Generate.'
  - label: Save the netlist
    text: 'In Python, save `result.netlist` from `generate()` as JSON to reuse the same connections.'
  - label: Render offline
    text: 'Run `circuit validate led.json` and `circuit render led.json -o led.svg` without an API key.'
---

CircuitGen is a Python library and CLI for generating circuit schematics from text descriptions or JSON netlists. This guide covers installation, AI generation, offline rendering, and saving a generated netlist with Python.

<!-- truncate -->

The example uses a 9 V battery, a 360 Ω resistor, and a red LED connected in series. CircuitGen rendered the following schematic from the [complete JSON netlist](#render-a-netlist). Only generation from text requires an AI provider.

<figure>

![A 9 V battery, 360 Ω resistor and red LED in one closed loop](/img/led-light.svg)

<figcaption>The LED and its current-limiting resistor share a single path.</figcaption>
</figure>

## Install CircuitGen

<span id="check-the-installation" />

CircuitGen requires Python 3.10 or newer. Activate the intended virtual environment, then run the following commands in a writable directory.

```sh
python -m pip install circuitgen
python -m circuitgen --version
circuit --help
```

The first command installs the library and the `circuit` launcher. The version check uses the current Python interpreter. The help command checks that the shell can find the launcher.

If the version check succeeds but the shell cannot find `circuit`, run `python -m circuitgen doctor`. Check the Python environment, package location, and PATH results. The commands below also accept `python -m circuitgen` in place of `circuit`.

## Generate from text

<span id="try-a-sentence" />

Run `circuit` to open the interactive CLI. Select **Set up AI generation** on the first launch or open **Settings → AI Providers**.

1. Select a provider.
2. Choose **Manage API key** to save a key in the operating system's secure credential store, or set the provider's environment variable. The CLI checks the environment first.
3. Choose **Browse models** or enter an exact model ID. Save the selection.

The [AI provider guide](/docs/ai-providers) lists the supported providers, environment variables, and model selection options.

Select **Generate**, enter the following description, and save the schematic as `prompt.svg`.

> A 9 V battery connected in series with a 360 Ω resistor and a red LED. Connect the resistor to the LED anode and the cathode to battery negative.

Open the SVG in a browser. Check that the positive battery terminal connects to the resistor, the resistor connects to the LED anode, and the cathode connects to the negative terminal. Check the component values as well. The provider can return different netlists for the same description.

The direct CLI command uses the provider and model saved in Settings. Use a separate output file to compare the two results.

```sh
circuit generate "A 9 V battery in series with a 360 Ω resistor and a red LED, cathode to battery negative." -o second.svg
```

## Save the generated netlist

<span id="keep-the-proposed-connections-in-python" />

The Python function `generate()` returns a `CircuitResult`. Its `netlist` attribute contains the components and connections used to render the schematic.

The following example uses OpenAI. Set `OPENAI_API_KEY` in the environment and replace `YOUR_MODEL_ID` with an available model ID. Python requires an explicit provider and model and does not read keys saved in CLI Settings.

```python
import json
from pathlib import Path
from circuitgen import generate

result = generate(
    "A 9 V battery in series with a 360 Ω resistor and a red LED, "
    "cathode to battery negative.",
    provider="openai",
    model="YOUR_MODEL_ID",
    output="proposal.svg",
)
Path("proposal.json").write_text(
    json.dumps(result.netlist, indent=2, ensure_ascii=False),
    encoding="utf-8",
)
```

The script saves the schematic as `proposal.svg` and the netlist as `proposal.json`. Render the saved JSON to change the appearance or output format without another provider request.

## Render a netlist

<span id="draw-the-same-loop-offline" />

A netlist describes the components and their electrical connections. Save the following JSON as `led.json` using UTF-8 encoding. Validation and rendering work offline without an API key.

```json
{
  "components": [
    {"id": "V1", "type": "battery", "value": "9 V"},
    {"id": "R1", "type": "resistor", "value": "360 Ω"},
    {"id": "D1", "type": "led", "value": "red"}
  ],
  "nets": [
    {"name": "SUPPLY", "pins": ["V1.p", "R1.a"]},
    {"name": "LED_ANODE", "pins": ["R1.b", "D1.a"]},
    {"name": "RETURN", "pins": ["D1.b", "V1.n"]}
  ]
}
```

Each terminal reference combines a component ID and a pin name. For example, `R1.b` identifies pin `b` on resistor `R1`. The `LED_ANODE` net connects that pin to `D1.a`. The battery uses `p` and `n` for its positive and negative terminals. See the [component catalog](/docs/components) for the pin names of each built-in symbol.

Validate the netlist and render it as SVG.

```sh
circuit validate led.json
circuit render led.json -o led.svg
```

To check how validation handles an invalid pin, change `D1.a` to `D1.x` and run `circuit validate led.json` again. The LED has no pin named `x`, so validation fails. Restore `D1.a` before rendering.

## Export formats

<span id="make-a-version-for-a-document" />

For `circuit render`, the output filename extension selects SVG, PNG, or PDF. To save a PNG with blue ink, quote the hex color so the shell passes the leading `#` to CircuitGen.

```sh
circuit render led.json --color "#245EAB" -o led.png
```

In Python, pass `output=None` to `from_netlist()` to render in memory. Call `save()` on the same result for each image format.

```python
import json
from pathlib import Path
from circuitgen import from_netlist

data = json.loads(Path("led.json").read_text(encoding="utf-8"))
drawing = from_netlist(data, output=None)
drawing.save("report.svg")
drawing.save("report.pdf")
```

SVG preserves vector lines and text. PNG is a bitmap, and PDF contains a rasterized schematic. The [customization guide](/docs/customization) covers separate colors for components, wires, and text.

CircuitGen also supports [JSON, KiCad, and SPICE exports](/docs/exports). Keep a copy of the LED netlist or open the circuit in KiCad with these commands.

```sh
circuit export led.json -o led-copy.json
circuit export led.json -o led.kicad_sch
```

An LED needs a device model for SPICE. CircuitGen reports a missing model for this example. The [voltage divider example](/blog/engineering-exports) uses components supported by both engineering formats.

To extend the circuit, add a second resistor `R2` in series. Replace `D1.a` on the existing resistor's output net with `R2.a`, then connect `R2.b` and `D1.a` on a new net. Give each net a unique name and validate the edited file. The [netlist guide](/docs/netlists) explains how to assign terminals to nets.

See the [command reference](/docs/command-line), [Python guide](/docs/python), and [API reference](/api) for additional options.
