
<h1 align="center"><sup><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/ishaan-kumar0/circuitgen/main/assets/icon-dark.svg"><source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/ishaan-kumar0/circuitgen/main/assets/icon-light.svg"><img src="https://raw.githubusercontent.com/ishaan-kumar0/circuitgen/main/assets/icon-light.svg" alt="CircuitGen icon" width="80" align="middle"></picture></sup>&nbsp;&nbsp;<big>CircuitGen</big></h1>

<p align="center">Generate circuit schematics from text descriptions or netlists.</p>

<p align="center">
  <a href="https://github.com/ishaan-kumar0/circuitgen"><img alt="GitHub" src="https://img.shields.io/badge/GitHub-24292f?style=for-the-badge&logo=github&logoColor=white"></a>
  <a href="https://ishaan-kumar0.github.io/circuitgen/"><img alt="Documentation" src="https://img.shields.io/badge/Documentation-181717?style=for-the-badge&logo=readthedocs&logoColor=white"></a>
  <a href="https://ishaan-kumar0.github.io/circuitgen/download"><img alt="Download" src="https://img.shields.io/badge/Download-238636?style=for-the-badge&amp;logo=data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgZmlsbD0ibm9uZSIgc3Ryb2tlPSJ3aGl0ZSIgc3Ryb2tlLXdpZHRoPSIyIiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiPjxwYXRoIGQ9Ik0yMSAxNXY0YTIgMiAwIDAgMS0yIDJINWEyIDIgMCAwIDEtMi0ydi00Ii8%2BPHBhdGggZD0ibTcgMTAgNSA1IDUtNSIvPjxwYXRoIGQ9Ik0xMiAxNVYzIi8%2BPC9zdmc%2B&amp;logoColor=white"></a>
  <a href="https://circuitgen.vercel.app"><img alt="Playground" src="https://img.shields.io/badge/Playground-000000?style=for-the-badge&amp;logo=vercel&amp;logoColor=white"></a>
  <a href="https://pypi.org/project/circuitgen/"><img alt="PyPI" src="https://img.shields.io/badge/PyPI-3775a9?style=for-the-badge&logo=pypi&logoColor=white"></a>
</p>

## Overview

CircuitGen is a Python library and CLI for generating circuit schematics from text descriptions or netlists.


<p align="center">
  <img src="https://raw.githubusercontent.com/ishaan-kumar0/circuitgen/main/assets/example-dark.svg#gh-dark-mode-only" alt="Battery, resistor, and LED schematic generated with CircuitGen" width="440">
  <img src="https://raw.githubusercontent.com/ishaan-kumar0/circuitgen/main/assets/example-light.svg#gh-light-mode-only" alt="Battery, resistor, and LED schematic generated with CircuitGen" width="440">
</p>

## Features

- **Natural Language Generation**
  > Generate a circuit from a description or ask an AI provider to propose edits to an existing netlist.
- **Automatic Layout and Routing**
  > Place component symbols and route wires from a netlist.
- **Interactive CLI**
  > Generate, render, and validate circuits from a terminal menu.
- **Offline Netlist Tools**
  > Render JSON netlists, run electrical rule checks, and build a bill of materials without an API key.
- **Flexible Export**
  > Save schematic images, reusable JSON netlists, editable KiCad schematics, or SPICE netlists.

## Installation

### Standalone CLI

Check the [Download page](https://ishaan-kumar0.github.io/circuitgen/download) for installers and portable archives available for your system. Standalone builds include the Python runtime needed to run the CLI.

### Python library and CLI

Python 3.10 or newer is required when installing with pip. This installs both the library and the terminal command:

```sh
python -m pip install circuitgen
```

### Isolated CLI

Use either command to install the CLI in its own Python environment:

#### ``pipx``

```sh
pipx install circuitgen
```

#### ``uv``

```sh
uv tool install circuitgen
```

## Use CircuitGen

### Interactive CLI

Run `circuit` to open the terminal menu. Choose **Generate** for an AI description, **Edit** to propose changes to an existing netlist, **Render** to draw a JSON netlist, or **Validate** to check a netlist without drawing it. Review proposed edits and choose an export format from the review screen.

<p align="center">
  <img src="https://raw.githubusercontent.com/ishaan-kumar0/circuitgen/main/assets/cli-preview.png" alt="CircuitGen interactive terminal menu" width="680" style="border-radius:8px">
</p>

### Direct commands

Run a single operation from a shell or script. These examples use the LED netlist included in the repository and work offline:

```sh
circuit validate examples/led.json
circuit export examples/led.json -o led.svg
circuit bom examples/led.json
```

Run `circuit --help` to see the available commands or `circuit doctor` to check your installation.

### Python

Use the library when a script needs the schematic or netlist directly:

```python
from circuitgen import from_netlist, load_netlist

netlist = load_netlist("examples/led.json")
result = from_netlist(netlist, output="led.svg")
```

This example works offline. To create a schematic from text, use [`generate()`](https://ishaan-kumar0.github.io/circuitgen/api#generate) with a configured provider and model. Review AI-generated circuits before using them.

## Exports

- **SVG, PNG, and PDF** for schematic drawings.
- **JSON** to keep or reuse a CircuitGen netlist.
- **KiCad** to open and edit a schematic in KiCad.
- **SPICE** to use the circuit in an external simulator. Add analysis commands before running it.

See the [export guide](https://ishaan-kumar0.github.io/circuitgen/docs/exports) for format options and component support.

## Documentation

Explore the documentation for installation guides, usage examples, and technical references.

[Open Playground](https://circuitgen.vercel.app/playground)

<a href="https://ishaan-kumar0.github.io/circuitgen/docs/getting-started"><img alt="Get Started" src="https://img.shields.io/badge/Get_Started-181717?style=for-the-badge"></a>
<a href="https://ishaan-kumar0.github.io/circuitgen/api"><img alt="API Reference" src="https://img.shields.io/badge/API_Reference-181717?style=for-the-badge"></a>
<a href="https://ishaan-kumar0.github.io/circuitgen/help"><img alt="Help" src="https://img.shields.io/badge/Help-181717?style=for-the-badge"></a>



## Contributing

Contributions are welcome, whether you're fixing a bug, adding a feature, or improving the documentation. See the [contribution guidelines](CONTRIBUTING.md) for development setup and pull request instructions.

Browse [open issues](https://github.com/ishaan-kumar0/circuitgen/issues?q=is%3Aissue+is%3Aopen) or start with a [good first issue](https://github.com/ishaan-kumar0/circuitgen/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).

## License

Released under the [MIT License](https://github.com/ishaan-kumar0/circuitgen/blob/main/LICENSE).
