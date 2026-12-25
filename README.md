<p align="center">
  <img src="https://raw.githubusercontent.com/git-ishaan-kumar/circuitgen/main/assets/banner-dark.png#gh-dark-mode-only" alt="CircuitGen" width="460">
  <img src="https://raw.githubusercontent.com/git-ishaan-kumar/circuitgen/main/assets/banner-light.png#gh-light-mode-only" alt="CircuitGen" width="460">
  <br>
  Generate circuit schematics from text descriptions or netlists.
</p>

<p align="center">
  <a href="https://github.com/git-ishaan-kumar/circuitgen"><img alt="GitHub" src="https://img.shields.io/badge/GitHub-24292f?style=for-the-badge&logo=github&logoColor=white"></a>
  <a href="https://git-ishaan-kumar.github.io/circuitgen/"><img alt="Documentation" src="https://img.shields.io/badge/Documentation-181717?style=for-the-badge&logo=readthedocs&logoColor=white"></a>
  <a href="https://pypi.org/project/circuitgen/"><img alt="PyPI" src="https://img.shields.io/badge/PyPI-3775a9?style=for-the-badge&logo=pypi&logoColor=white"></a>
</p>



## Overview

CircuitGen is a Python library and CLI for generating circuit schematics from text descriptions or netlists.

<p align="center">
  <img src="https://raw.githubusercontent.com/git-ishaan-kumar/circuitgen/main/assets/example-dark.svg#gh-dark-mode-only" alt="Battery, resistor, and LED schematic generated with CircuitGen" width="440">
  <img src="https://raw.githubusercontent.com/git-ishaan-kumar/circuitgen/main/assets/example-light.svg#gh-light-mode-only" alt="Battery, resistor, and LED schematic generated with CircuitGen" width="440">
</p>



## Features

- **Natural Language Generation**
  > Generate schematics from written circuit descriptions using your preferred AI provider.
- **Automatic Layout and Routing**
  > Place components and route wires automatically from a netlist.
- **Interactive CLI**
  > Generate, render, and validate circuits; check electrical rules with `circuit erc`; discover built-in symbols with `circuit symbols`.
- **Offline Rendering**
  > Render existing netlists without an API key or internet connection.
- **Flexible Export**
  > Export JSON netlists, editable KiCad schematics, SPICE simulation netlists, and SVG, PNG, or PDF drawings.



## Quickstart

### Playground

Render and customize schematics in your browser without installing CircuitGen.

[Open Playground](https://circuitgen.vercel.app/playground)

### Python library

```sh
pip install circuitgen
```

### CLI

```sh
pip install circuitgen
circuit
```

<p><sub>If the CLI fails to start or behaves unexpectedly, run <code>python -m circuitgen doctor</code> to check your setup.</sub></p>



## Python example

```python
from circuitgen import generate

generate(
    "A 9 V battery connected in series with a 360 Ω resistor and a red LED.",
    provider="YOUR_PROVIDER",  # Replace with your provider.
    model="YOUR_MODEL_ID",     # Replace with a model available to your key.
    api_key="YOUR_API_KEY",    # Replace with your provider's API key.
    output="circuit.svg"
)
```

<p><sub>Requires a configured API key.</sub></p>
<p><sub>AI output can be wrong or invalid. Choose a model suited to your task and review generated circuits.</sub></p>



## Command-line interface

The CLI also supports JSON validation reports, quiet output, custom schematic colors, and optional layout optimization. For example:

```sh
circuit validate circuit.json --json
circuit erc circuit.json --fail-on-warning
circuit symbols --json
circuit render circuit.json --color "#3366AA" --optimize -o circuit.svg
```

See the [command-line guide](https://git-ishaan-kumar.github.io/circuitgen/docs/command-line) for all commands, options, input forms, and exit codes.

<p align="center">
  <img src="https://raw.githubusercontent.com/git-ishaan-kumar/circuitgen/main/assets/cli-preview.png" alt="CircuitGen interactive command-line interface" width="680" style="border-radius:8px">
</p>



## Edit circuits and list parts

Use an AI provider to propose changes to an existing netlist. The interactive CLI lets you review, accept, discard, or undo edits before export.

```sh
circuit edit examples/led.json "Change R1 to 470 ohms" --provider gemini --model YOUR_MODEL_ID -o edited.json
circuit bom examples/led.json
circuit bom examples/led.json -o led-bom.csv --series E24
```

The bill of materials works offline and lists unknown and excluded parts separately. Preferred-value suggestions leave the circuit unchanged. See the [command line guide](https://git-ishaan-kumar.github.io/circuitgen/docs/command-line) for setup and options.

## Engineering exports

Export an existing JSON netlist in any supported format without configuring an AI provider. For example, export the included RC low-pass filter:

```bash
circuit export examples/rc_low_pass.json -o filter.svg
circuit export examples/rc_low_pass.json -o filter.png
circuit export examples/rc_low_pass.json -o filter.pdf
circuit export examples/rc_low_pass.json -o filter.json
circuit export examples/rc_low_pass.json -o filter.kicad_sch
circuit export examples/rc_low_pass.json -o filter.cir --reference-net RETURN --ac-phase V1=0
```

The JSON file remains a CircuitGen netlist that can be edited and exported again. Open the KiCad file in KiCad to edit the schematic. The SPICE file contains device and node definitions for an external simulator; add analysis commands before `.end` to run a simulation. See the [export guide](https://git-ishaan-kumar.github.io/circuitgen/docs/exports) for component support and format-specific options.

## Documentation

Explore the documentation for installation guides, usage examples, and technical references.

<a href="https://git-ishaan-kumar.github.io/circuitgen/docs/getting-started"><img alt="Get Started" src="https://img.shields.io/badge/Get_Started-181717?style=for-the-badge"></a>
<a href="https://git-ishaan-kumar.github.io/circuitgen/api"><img alt="API Reference" src="https://img.shields.io/badge/API_Reference-181717?style=for-the-badge"></a>
<a href="https://git-ishaan-kumar.github.io/circuitgen/help"><img alt="Help" src="https://img.shields.io/badge/Help-181717?style=for-the-badge"></a>



## License

Released under the [MIT License](https://github.com/git-ishaan-kumar/circuitgen/blob/main/LICENSE).
