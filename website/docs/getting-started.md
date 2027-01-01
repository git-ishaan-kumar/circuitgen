---
title: Getting Started
description: Install CircuitGen and create a circuit schematic with Python or the CLI. Learn about AI setup, offline netlist rendering, validation, and diagnostics.
---

import useBaseUrl from '@docusaurus/useBaseUrl';
import Tabs from '@theme/Tabs';
import TabItem from '@theme/TabItem';

# Getting Started

<div className="docs-reading-time"><strong>Estimated read</strong><span>~4-6 min</span></div>

<div className="docs-tldr">
  <strong>TL;DR</strong>
  <ul>
    <li><strong>Install:</strong> Run <code>python -m pip install circuitgen</code> with Python 3.10 or newer.</li>
    <li><strong>Open the CLI:</strong> Run <code>circuit</code>, then choose Generate, Render, or Validate. Generate needs a selected AI provider, model, and API key; Render and Validate work offline.</li>
    <li><strong>Use Python:</strong> Call <code>generate()</code> for text prompts, or <code>from_netlist()</code>, <code>validate()</code>, and <code>render()</code> for JSON netlists.</li>
    <li><strong>Diagnose setup:</strong> Run <code>python -m circuitgen doctor</code> if CircuitGen or the <code>circuit</code> command does not work.</li>
  </ul>
</div>

CircuitGen is a Python library and CLI for generating circuit schematics from text descriptions or netlists.

Want to try netlist rendering in your browser without installing CircuitGen? The [CircuitGen Playground](https://circuitgen.vercel.app/playground) is an interactive JSON netlist editor and schematic renderer with appearance customization and SVG, PNG, PDF, and JSON downloads. Netlist rendering works without an API key; natural-language AI generation is not part of the playground.

## Install

The [Download page](/download) lists available standalone builds and Python installation options. Choose the Python package if a project needs to import `circuitgen`. Choose a standalone build, when available for the target system, to run the CLI with its bundled Python runtime.

### Install with Python

Install the library and CLI together using Python 3.10 or newer. Use a virtual environment for project dependencies.

```sh
python -m pip install circuitgen
```

For an isolated CLI installation, use one of these commands:

```sh
pipx install circuitgen
uv tool install circuitgen
```

Each tool provides the `circuit` command and keeps its dependencies in a separate environment. Python projects still need CircuitGen installed in their own environment.

### Launch the desktop application

Install the optional PySide6 dependencies in your virtual environment:

```sh
python -m pip install "circuitgen[desktop]"
circuitgen-desktop
```

From a source checkout, use `python -m pip install -e ".[desktop]"` instead. You can also launch it with `python -m circuitgen.desktop`.

The welcome window has seven actions. **Design** opens the visual editor described below. **Generate** opens a compact description form, then opens a generated, unsaved circuit in the regular editor and preview. **Edit** opens a JSON netlist in that same workspace with the **AI Edit** panel expanded. The panel proposes a validated change for review; the original netlist stays in place until you apply it. Accepted edits remain unsaved until you explicitly save. The workspace also offers **Undo AI edit** while the netlist still matches the accepted proposal. Configure the provider and model in **Settings**. Desktop and the interactive CLI share provider/model preferences and credentials stored in the operating system credential store. Desktop can also use a session-only key in the current Desktop process, or read the provider's environment variable. Python API calls continue to use an explicit `api_key=` value or environment variable. **Help** opens a window with documentation links.

**Render** opens a JSON netlist in its own editor window and displays its schematic. **Validate** opens the editor with structure diagnostics and electrical rule findings. Both work offline. **File ? New netlist** and **Open?** open separate editor windows. Double-click the filename to choose a new name. Enter confirms and Escape cancels. A new name for a saved circuit becomes the suggested filename the next time you save.

Use the toolbar's **Save** menu or **File ? Save as?** to export a schematic, netlist, or bill of materials. **File ? Save** saves the current JSON netlist. **Customization** controls schematic colors, visibility, and layout optimization. The default preview displays black schematic elements on white in both themes. SVG, PNG, and PDF exports are transparent by default and honor explicit background and color choices. Use **Hide editor** in the Preview header to give the schematic the full workspace, then restore the editor from the same control.

For a bill of materials, choose **CSV** or **JSON** under **Bill of materials** in the toolbar's **Save** menu. Review the Parts, Unknown physical status, and Excluded components sections, and optionally choose a preferred-value series (E6, E12, E24, or E96). Suggestions leave the circuit unchanged. The export uses the displayed report, including any unsaved netlist edits, and cannot overwrite the source netlist.

Click a file in **Recent Circuits**, or select it and press Enter, to reopen it directly in a separate editor. Use **Open** below the list to browse for another JSON netlist. The list is saved under the CircuitGen configuration directory. Right-click a file to remove it, or use **Clear list** to remove all entries. These actions only change the list. **Close window** returns to Welcome after the last editor closes. Use **View** to switch the app theme.

#### Visual editor

Choose **Design** on the welcome window, **File > New visual design**, or **Circuit > Visual editor** in a netlist editor window to draw a circuit by hand. The palette lists every built-in component type, including Arduino Uno, Raspberry Pi, and ESP32 boards. Click a palette entry to place it, or drag it onto the canvas. Drag components to move them on the grid, click one pin and then another to wire them together, and double-click a component to change its reference or value. Double-click a wire to rename its net. The Delete key removes the selected component or wire, R rotates the selected component, and the mouse wheel zooms. Drag empty canvas to pan.

When the design contains an ESP32 or a Raspberry Pi Pico, a MicroPython code panel opens beside the canvas. Write code using the usual `machine.Pin`, `machine.PWM`, and `machine.ADC` interfaces, then choose **Upload and run**. Wired components react while the code runs: LEDs light with PWM brightness, buzzers and servos follow their pins, clicking a wired push button drives its input pin, and dragging a wired potentiometer changes the ADC reading. The Pico onboard LED is `Pin("LED")`, also available as GP25. Print output and errors appear in the serial console, and **Stop** halts the program. Code is saved beside the netlist file, as `<name>.py` for one board or `<name>.<board id>.py` for several, and is loaded again when the netlist is reopened.

This is a functional MicroPython-level simulator for checking wiring and program logic. It is not cycle-accurate processor emulation, timing is approximate, and Arduino C++ sketches are not compiled. Check current limits, voltage levels, and pin functions against your board documentation before powering real hardware.

The status bar reports live electrical rule check results while you draw. Unconnected pins are marked with an open square. Use **Preview Schematic** to render the design with the usual schematic renderer, and **Save** or **Save As** to write it as a JSON netlist that the rest of CircuitGen can open. **Open** loads an existing JSON netlist into the editor with an automatic layout. Component positions are not stored in the netlist file, so reopening a design arranges it again.

Use `circuit` for the terminal interface or `import circuitgen` in Python. Both work with the standard install.

### Install the standalone CLI

CircuitGen 1.4.1 provides standalone downloads for several platforms. Every standalone build includes its Python runtime, so a separate Python installation is not needed to run the CLI. Check the [Download page](/download) for current files, architecture choices, setup steps, and SHA-256 checksums.

| Platform | Available downloads |
| --- | --- |
| Windows | Setup `.exe` installer or portable `.zip`, for x64 and ARM64. Windows may warn about or block either download. |
| macOS | Homebrew Cask or portable `.tar.gz` for Intel or Apple Silicon. macOS may warn about or block CircuitGen on first launch. |
| Linux | `.deb` for Debian or Ubuntu, `.rpm` for Fedora or RHEL-family distributions, or portable `.tar.gz`, for x64 and ARM64. |
| ChromeOS | Install the same Linux `.deb` in the Linux development environment. Choose x64 or ARM64 to match the container. |

### Verify and manage the installation

Open a new terminal and run `circuit --version`, then run `circuit` to open the interactive CLI. For a portable download, run `./circuit` on macOS or Linux, or `.\circuit.exe` in PowerShell, from the extracted folder. Add that folder to PATH to use the command from elsewhere. On Windows, the installer offers an optional PATH task.

If there are multiple installations, run `where.exe circuit` on Windows or `command -v circuit` on macOS or Linux to see which launcher the terminal uses. Run `circuit doctor` from the intended installation to check its runtime and settings.

| Installation method | Upgrade | Uninstall |
| --- | --- | --- |
| pip | `python -m pip install --upgrade circuitgen` | `python -m pip uninstall circuitgen` |
| pipx | `pipx upgrade circuitgen` | `pipx uninstall circuitgen` |
| uv | `uv tool upgrade circuitgen` | `uv tool uninstall circuitgen` |
| Homebrew Cask | `brew upgrade --cask circuitgen` | `brew uninstall --cask circuitgen` |
| Windows setup | Run the newer installer. | Use **Installed apps** in Windows Settings. |
| DEB or RPM | Install the newer package with the same package manager. | Use `sudo apt remove circuitgen` or `sudo dnf remove circuitgen`. |
| Portable archive | Extract the new version into a separate folder and update PATH if needed. | Remove the extracted folder and its PATH entry, if added. |

There is no macOS PKG installer in the current packaging plan. macOS users can install the Cask from the [Homebrew tap](https://github.com/ishaan-kumar0/homebrew-circuitgen) or use the portable archive.

## Python library or CLI?

Use the **Python library** when a script needs to generate, validate, or render a circuit and work with the returned netlist or SVG. Use the **interactive CLI** to describe a circuit, open JSON files, and choose settings in your terminal. The **direct CLI commands** do the same jobs from scripts or shell commands. Both interfaces share the same validation and rendering engine.

## Generate your first schematic

Create a schematic from a written circuit description. This requires a configured AI provider and its API key. Though each method below uses the same prompt, AI output may vary, so check its values and connections.

<Tabs defaultValue="interactive" groupId="getting-started-generate">
<TabItem value="interactive" label="Interactive CLI">

Open the terminal app:

```sh
circuit
```

Select **Generate**, enter the prompt below, choose an output file, and start generation. The first launch lets you set up a provider; you can also configure it in Settings.

**Prompt**

```text
A 9 V battery connected to a red LED through a 360 Ω resistor.
```

<div className="docs-schematic"><img className="docs-schematic--dark" src={useBaseUrl('/img/led-dark.svg')} alt="Example battery, resistor, and LED schematic" /><img className="docs-schematic--light" src={useBaseUrl('/img/led-light.svg')} alt="Example battery, resistor, and LED schematic" /></div>

</TabItem>
<TabItem value="command" label="Direct commands">

Pass the description directly. Replace the provider and model placeholders with values available to your account:

```sh
circuit generate "A 9 V battery connected to a red LED through a 360 Ω resistor." --provider YOUR_PROVIDER --model YOUR_MODEL_ID -o led.svg
```

<div className="docs-schematic"><img className="docs-schematic--dark" src={useBaseUrl('/img/led-dark.svg')} alt="Example battery, resistor, and LED schematic" /><img className="docs-schematic--light" src={useBaseUrl('/img/led-light.svg')} alt="Example battery, resistor, and LED schematic" /></div>

</TabItem>
<TabItem value="python" label="Python">

Pass the description to `generate()`. Set your provider's API key in an environment variable, then replace both placeholders with a provider ID and model available to your account:

```python
from circuitgen import generate

generate(
    "A 9 V battery connected in series with a 360 Ω resistor and a red LED.",
    provider="YOUR_PROVIDER",  # Replace with your provider.
    model="YOUR_MODEL_ID",     # Replace with a model available to your key.
    api_key="YOUR_API_KEY",    # Replace with your provider's API key.
    output="led.svg"
)
```

<div className="docs-schematic"><img className="docs-schematic--dark" src={useBaseUrl('/img/led-dark.svg')} alt="Example battery, resistor, and LED schematic" /><img className="docs-schematic--light" src={useBaseUrl('/img/led-light.svg')} alt="Example battery, resistor, and LED schematic" /></div>

</TabItem>
</Tabs>

The illustration shows the checked LED example netlist rendered by CircuitGen. It is a sample of the intended circuit, not a promise that every AI provider returns identical JSON.

## Render and validate netlists

CircuitGen can also check and draw a JSON netlist without an API key or internet access. Download this tested file, save it as `led.json`, and try either action:

<a className="docs-download" href={useBaseUrl('/examples/led.json')} download="led.json"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v8m0 0 3-3m-3 3L5 7M3 12v2h10v-2" /></svg> Download led.json</a>

<Tabs defaultValue="interactive" groupId="getting-started-netlist">
<TabItem value="interactive" label="Interactive CLI">

```sh
circuit
```

Select **Render**, open `led.json`, and save the schematic. Then return home, select **Validate**, and open the same file to see its checks without creating another image.

</TabItem>
<TabItem value="command" label="Direct commands">

```sh
circuit render led.json -o led.svg
circuit validate led.json
```

</TabItem>
<TabItem value="python" label="Python">

```python
import json
from pathlib import Path
from circuitgen import from_netlist, validate

netlist = json.loads(Path("led.json").read_text(encoding="utf-8"))
result = from_netlist(netlist, output="led.svg")
check = validate(netlist)
print(check.valid, check.errors)
```

</TabItem>
</Tabs>

## Export the circuit

Run `circuit export led.json -o led.kicad_sch` to edit the LED circuit in KiCad. Keep `led.json` for later changes in CircuitGen. For SPICE, start with the [RC filter](./exports.md#export-a-circuit). The LED requires a device model that CircuitGen does not supply.

## Troubleshooting

Start with the doctor command even if `circuit` will not launch:

```sh
python -m circuitgen doctor
```

It reports **PASS**, **WARNING**, or **FAIL** for Python, the installed package, the launcher, PATH, dependencies, configuration, credentials, and terminal. Read **Suggested Actions** under the summary. A warning can describe a limited feature, such as unavailable secure key storage; a failure needs attention.

If the `circuit` command still will not run, `python -m circuitgen` launches the same interactive app through your current Python installation. The module name is **circuitgen**.

### `circuit` is not found

If **Console Launcher** passes but **PATH Resolution** fails or warns, the launcher exists but this terminal cannot find the intended one. On Windows, check before changing anything, then run setup if needed:

```sh
python -m circuitgen setup-path --check
python -m circuitgen setup-path
```

Restart the terminal afterward. On macOS or Linux, add the installed scripts directory to PATH or use your environment's activation steps. `python -m circuitgen` can launch the app while PATH is being fixed.

### Wrong Python environment

If **Python Version**, **Python Environment Type**, or **CircuitGen Package** shows an unexpected version or location, activate the intended environment and install with its Python:

```sh
python -m pip install circuitgen
```

Run doctor again with that same `python` to confirm the package and launcher locations.

### Missing dependencies or settings access

If a **Dependency** check fails, try `python -m pip install --upgrade circuitgen`; if it remains broken, try `python -m pip install --force-reinstall circuitgen`. If **Config Directory** warns, check that the reported directory is writable. If **Credential Storage** warns, use the provider's environment variable instead of saving a key in Settings.

### Provider or generation errors

For an invalid or missing key, check the provider selected in Settings and its key or environment variable. If a model is unavailable or a quota is exhausted, check the provider account and choose an available model. If generation returns an invalid netlist, inspect the reported validation error and the generated connections; try a clearer description or a different model. Rendering and validation still work offline.
