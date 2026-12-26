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

Check the [Download page](https://git-ishaan-kumar.github.io/circuitgen/download) for installers and portable archives available for your system. Standalone builds include the Python runtime needed to run the CLI.

### Python library and CLI

Python 3.10 or newer is required when installing with pip. This installs both the library and the terminal command:

```sh
python -m pip install circuitgen
```

### Isolated CLI

Use either command to install the CLI in its own Python environment:

```sh
pipx install circuitgen
# Or:
uv tool install circuitgen
```

## Use CircuitGen

### Interactive CLI

Run `circuit` to open the terminal menu. Choose **Generate** for an AI description, **Render** to open or paste a JSON netlist, or **Validate** to check a netlist without drawing it. Review proposed edits and choose an export format from the review screen.

<p align="center">
  <img src="https://raw.githubusercontent.com/git-ishaan-kumar/circuitgen/main/assets/cli-preview.png" alt="CircuitGen interactive terminal menu" width="680" style="border-radius:8px">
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

This example works offline. To create a schematic from text, use [`generate()`](https://git-ishaan-kumar.github.io/circuitgen/api#generate) with a configured provider and model. Review AI-generated circuits before using them.

## Exports

- **SVG, PNG, and PDF** for schematic drawings.
- **JSON** to keep or reuse a CircuitGen netlist.
- **KiCad** to open and edit a schematic in KiCad.
- **SPICE** to use the circuit in an external simulator. Add analysis commands before running it.

See the [export guide](https://git-ishaan-kumar.github.io/circuitgen/docs/exports) for format options and component support.

## Documentation

Explore the documentation for installation guides, usage examples, and technical references.

[Open Playground](https://circuitgen.vercel.app/playground)

<a href="https://git-ishaan-kumar.github.io/circuitgen/docs/getting-started"><img alt="Get Started" src="https://img.shields.io/badge/Get_Started-181717?style=for-the-badge"></a>
<a href="https://git-ishaan-kumar.github.io/circuitgen/api"><img alt="API Reference" src="https://img.shields.io/badge/API_Reference-181717?style=for-the-badge"></a>
<a href="https://git-ishaan-kumar.github.io/circuitgen/help"><img alt="Help" src="https://img.shields.io/badge/Help-181717?style=for-the-badge"></a>



## License

Released under the [MIT License](https://github.com/git-ishaan-kumar/circuitgen/blob/main/LICENSE).
