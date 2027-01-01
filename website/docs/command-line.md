---
title: Command Line
description: Use the Circuit CLI to generate AI schematics, render and validate JSON netlists, manage settings, and troubleshoot installation.
---

import useBaseUrl from '@docusaurus/useBaseUrl';

# Command Line

<div className="docs-reading-time"><strong>Estimated read</strong><span>~9-14 min</span></div>

<div className="docs-tldr">
  <strong>TL;DR</strong>
  <ul>
    <li><strong>Interactive CLI:</strong> Run <code>circuit</code> and choose Generate (AI, provider and model required), Render (draw JSON), or Validate (check JSON). Render and Validate work offline.</li>
    <li><strong>Direct commands:</strong> Use <code>circuit generate "DESCRIPTION" --provider ID --model ID</code>, <code>circuit render FILE.json</code>, <code>circuit validate FILE.json</code>, <code>circuit erc FILE.json</code>, <code>circuit batch PATH...</code> for many netlists at once, and <code>circuit symbols</code>. Use <code>--json</code> for structured validation or ERC output, <code>--fail-on-warning</code> to make ERC warnings fail, <code>-o FILE</code> to choose an output path, and <code>--force</code> to replace an existing file.</li>
    <li><strong>Keys and models:</strong> Generate uses the provider and model saved in Settings unless you pass flags. Keys come from the provider environment variable first, then the CLI's secure credential store. New settings have no provider or model selected.</li>
    <li><strong>Setup help:</strong> Run <code>python -m circuitgen doctor</code> to check Python, installation, PATH, dependencies, settings, and credential storage.</li>
  </ul>
</div>

CircuitGen's CLI lets you generate schematics, render netlists, and check connections from a terminal.

## Open the CLI

```sh
circuit
```

Use a terminal at least 80 columns wide and 24 rows tall for the best fit.

## Navigation

To move between screens and choose options in the interactive CLI, use these navigation keys:

| Key | Action |
| --- | --- |
| ↑ / ↓ | Move through menus |
| Enter | Choose an item |
| Tab / Shift+Tab | Move between fields |
| Esc | Go back or cancel |
| Ctrl+Q | Quit CircuitGen |
| Ctrl+C / Ctrl+V | Copy and paste text |
| Ctrl+A | Select all text in an editor |

In a text editor, Enter adds a line. Clipboard shortcuts can vary by terminal; if Ctrl+C or Ctrl+V does not work, try Ctrl+Shift+C or Ctrl+Shift+V. Right-clicking selected text copies it, and right-clicking blank space pastes into the focused field.

## Generate

<div className="cli-screenshot"><img src={useBaseUrl('/img/cli-generate.png')} alt="CircuitGen Generate screen" /></div>

Choose **Generate** from Home. This uses an AI provider and requires internet access, a selected provider and model, and a key available from CLI Settings or the provider's environment variable.

1. **Describe your circuit.** Enter the components and how they connect. Use clear terminal or pin names when they matter.
2. **Choose a provider and model.** The line below the description shows the current selection. Select **Change provider / model** to change it, browse models, manage the API key, or test the connection.
3. **Choose an export format.** Keep the default or select another format for this circuit. Set the output folder and filename.
4. Select **Generate schematic**. CircuitGen requests a netlist and can ask for clarification if a wiring detail is unclear. A valid netlist opens in the [review screen](#review-and-edit-a-netlist).

The generation screen shows progress through the provider request. If generation fails, it shows the provider or validation error and keeps the description.

## Render

<div className="cli-screenshot"><img src={useBaseUrl('/img/cli-render.png')} alt="CircuitGen Render screen" /></div>

Choose **Render** to draw an existing JSON netlist. This uses the local schematic engine and works without an API key or internet connection. Select one of two input methods:

- **Open JSON file:** choose an existing netlist on disk. You can type its path or use the file browser.
- **Paste JSON:** enter the netlist directly in the editor. This is useful for a small netlist or one copied from another tool.

Set the output directory, filename, and **Export format**, then select **Render schematic**. Images render and save directly. JSON, KiCad, and SPICE open the [export options](#interactive-export) for the validated netlist.

After rendering, choose **Open schematic**, **View netlist**, **Render another**, or **Back to home**. If **Open schematic** cannot launch a viewer, the file remains saved at the displayed path.

The review screen after generation and the saved schematic screen also provide **View bill of materials**. This opens the BOM for the current netlist and can save CSV or JSON without changing schematic export settings.

## Review and edit a netlist

From Home, choose **Edit**, then **Open JSON file** or **Paste JSON**. Browse to a file or enter its path, or paste the full netlist into the multiline editor. Choose **Continue to Edit** to validate it and open the review screen. Enter an instruction such as "Change R1 to 2.2 kOhm" and select **Propose edit**. Review the updated JSON, change summary, and electrical findings before accepting or discarding the proposal. After accepting, use **Export schematic or netlist** to save JSON or render an image. Choose a separate filename to keep the source intact.

The review screen also opens after generation. To open it for existing JSON, select **Review and edit netlist** on either Render input screen. Opening the review and exporting an unchanged netlist work offline.

1. Enter an instruction such as “Change R1 to 220 ohms” and select **Propose edit**. CircuitGen sends the current netlist and instruction to the configured provider.
2. Review the changed components and nets and the separate electrical rule findings. Select **Accept edit** or **Discard edit**. Press **Esc** during a request to cancel waiting for the proposal.
3. Repeat as needed. Select **Undo last edit** to restore the previous accepted netlist.
4. Select **Export schematic or netlist**, check the format and destination, and select **Save export**. Return from the export screen to continue editing.
5. Select **View bill of materials** to inspect the current netlist's parts or save a CSV or JSON file.

## Interactive export

The interactive CLI can export SVG, PNG, PDF, JSON, KiCad, and SPICE. See the [export guide](./exports.md) for component support and format-specific options.

Set **Settings → Output → Default export format** to SVG, PNG, PDF, JSON, KiCad (`.kicad_sch`), or SPICE (`.cir`). **Generate** and both **Render** input methods preselect this format and list it first. Selecting a different format updates the suggested filename extension for this operation only. A manually entered extension must match the selection.

Image exports use the schematic preferences, auto-open, and optional JSON sidecar settings. Choose **Export as...** from the saved schematic screen to export the original netlist again.

For JSON, KiCad, and SPICE, review the destination and select **Save export**. Use a different path from the input JSON file. For SPICE, enter the reference net for node `0` or leave it blank for a connected ground symbol. Enter a small-signal phase in degrees for each AC voltage source.

Review any diagnostics and adjust the options or explicitly choose another format to retry with the same netlist. Press **Esc** to return without saving.

## Validate

<div className="cli-screenshot"><img src={useBaseUrl('/img/cli-validate.png')} alt="CircuitGen Validate screen" /></div>

Choose **Validate** to inspect a JSON netlist without creating a schematic. Open a file or paste JSON into the editor, then select **Validate netlist**.

The result reports structural errors and any warnings from CircuitGen's available electrical checks. If validation fails, use **View details** for the full report, then **Edit JSON** or **Change file** to fix the input. You can also validate another netlist or return home.

Validation checks netlist structure and selected electrical rules. It does not render the schematic, simulate analog behavior, guarantee electrical safety, or certify a design for manufacturing. The direct `circuit validate` command reports both structural and electrical findings; use `circuit erc` when you only want the electrical-rule report.

## Settings

<div className="cli-screenshot"><img src={useBaseUrl('/img/cli-settings.png')} alt="CircuitGen Settings screen" /></div>

Open **Settings** from Home to configure these categories. Changes are saved on confirmation.

| Category | What it controls |
| --- | --- |
| **AI Providers** | Select provider and model, browse models, manage its key, or test connection. None selected initially. |
| **Generation** | Set retry, clarification, and request timeout. Defaults: retry off, clarification on, 120 seconds. |
| **Output** | Set folder, default export format, overwrite prompt, auto-open, and JSON sidecar. Defaults: current folder, SVG, prompt on; auto-open and sidecar off. |
| **Schematic Preferences** | Set background and colors; show or hide component IDs and values. Defaults keep the current style and show labels. |
| **Interface** | Choose PCB Green (default), Midnight Blue, Light, Monochrome, or Regular terminal; set motion and terminal color options. |
| **Reset Settings** | Restore defaults after confirmation. Stored API keys stay saved. |
| **Run Setup Again** | Reopen setup. Existing settings remain unless changed. |

## Help

Choose **Help** from Home for getting started instructions, keyboard shortcuts, example prompts, common troubleshooting tips, and command help. Select **Documentation** to open the [hosted documentation](https://ishaan-kumar0.github.io/circuitgen/) or the GitHub repository.

## Direct commands

Direct commands run one operation and return to the shell. Use `circuit --help` for the top-level command list, or `circuit help COMMAND` for a specific command.

### Generate from a description

```sh
circuit generate "A 9 V battery connected to an LED through a resistor." --provider YOUR_PROVIDER --model YOUR_MODEL_ID -o led.svg
```

| Argument or flag | Meaning |
| --- | --- |
| `DESCRIPTION` | Required circuit description, unless `--stdin` is used. |
| `--provider ID` | Provider ID. Required unless saved in Settings. |
| `--model ID` | Exact model ID available to your key. Required unless saved in Settings. |
| `-o FILE`, `--output FILE` | Output path. If omitted, uses `circuit.<format>` in the current directory. The saved image format applies, or SVG if the default is JSON, KiCad, or SPICE. |
| `--force` | Replace an existing output file without stopping for confirmation. Without this flag, an existing file causes an error. |
| `--stdin` | Read the description from standard input instead of the positional description. These input forms cannot be used together. |
| `--color HEX` | Set the default six-digit hexadecimal ink color. Quote the value, for example `--color "#CC0000"`. Saved component, wire, and text color overrides still apply. |
| `--quiet`, `-q` | Suppress the saved-file path, generated model name, and informational electrical notes. Errors and electrical warnings remain visible. |
| `--no-color` | Print plain text without terminal colors. |

For example, pipe a description from a file:

```sh
type prompt.txt | circuit generate --stdin --provider YOUR_PROVIDER --model YOUR_MODEL_ID -o led.svg
```

The command gets its API key from the provider's environment variable or the key saved in CLI Settings. If both exist, the environment variable is used. It also uses saved generation and schematic preferences. Python library code does not read the CLI's stored key.

### Render a netlist

```sh
circuit render led.json -o led.pdf
```

| Argument or flag | Meaning |
| --- | --- |
| `FILE` | JSON netlist file, required unless `--stdin` is used. |
| `-o FILE`, `--output FILE` | Output path. If omitted, uses `circuit.<format>` in the current directory, using the saved image format or SVG if the default is JSON, KiCad, or SPICE. `.svg`, `.png`, or `.pdf` selects the output type. |
| `--force` | Replace an existing output file. Otherwise, the command stops with an error if the path already exists. |
| `--stdin` | Read JSON from standard input instead of a file path. These input forms cannot be used together. |
| `--color HEX` | Set the default six-digit hexadecimal ink color. Quote the value, for example `--color "#3366AA"`. Saved component, wire, and text color overrides still apply. |
| `--quiet`, `-q` | Suppress the saved-file path and informational electrical notes. Errors and warnings remain visible. |
| `--optimize` | Try extra verified compact placements. This can take longer on dense circuits; it keeps the default layout unchanged when omitted. |
| `--no-color` | Print plain text without terminal colors. |

For example, render with a quoted color and optimized placement:

```sh
circuit render led.json --color "#3366AA" --optimize -o led.svg
```

Rendering is offline. It applies saved schematic appearance settings and does not use provider keys.

### Export a netlist

Use `circuit export` to save a netlist in any supported format. Download the LED and [RC low-pass filter](/docs/examples#rc-low-pass-filter) examples and run these commands in the download directory.

```sh
circuit export led.json -o led.kicad_sch
circuit export led.json -o copy.json
circuit export rc_low_pass.json -o filter.cir --reference-net RETURN --ac-phase V1=0 --json
circuit export led.json --format svg -o figure --color "#336699"
```

Choose one input. A filename or `--stdin` reads JSON offline. Use `--description` to request a netlist from the provider and model configured in Settings, or pass `--provider` and `--model` with the description.

```sh
circuit export --description "A 9 V battery in series with a 360 ohm resistor and a red LED" -o proposal.json
```

Review the saved JSON before exporting the same circuit to other formats. Only the description requires a provider request.

| Option | Behavior |
| --- | --- |
| `-o FILE`, `--output FILE` | Required. The suffix selects `.json`, `.kicad_sch`, `.cir`, `.svg`, `.png`, or `.pdf`. Missing parent directories are created. |
| `--format` | Use `json`, `kicad`, `spice`, `svg`, `png`, or `pdf`. Required for extensionless files. An existing suffix must agree. |
| `--force` | Allow replacement of an existing file. |
| `--reference-net NAME` | Select SPICE node 0. Required unless a connected ground marker supplies the reference. |
| `--ac-phase ID=DEGREES` | Repeat once per AC voltage source for SPICE small-signal analysis. |
| `--color HEX`, `--optimize` | Set image ink color or enable layout optimization for SVG, PNG, and PDF only. |
| `--quiet`, `-q` | Suppress routine success output. Warnings and errors still go to stderr. |
| `--json` | Print a status object to stdout, even with `--quiet`. The file format still comes from the output path or `--format`. |

Exit code `0` means the file was saved. Export or input failures return `1`. Argument parsing errors return `2` and print usage to stderr. JSON status includes `ok`, the output path and format, device and net mappings, and diagnostics on success, or an `error` object on failure.

See the [supported components and format limits](/docs/exports#component-support). Run `circuit erc` separately for electrical checks.

### Batch render or validate netlists

Use `circuit batch` to process many netlists in one offline command, for example in a script or CI job. Give it netlist files, directories, or a mix of both:

```sh
circuit batch led.json rc_low_pass.json --out-dir schematics
circuit batch netlists --recursive --format png --out-dir figures
circuit batch netlists --recursive --validate-only
circuit batch netlists --validate-only --json
```

| Argument or flag | Meaning |
| --- | --- |
| `PATH...` | One or more JSON netlist files and/or directories. A directory contributes its `.json` files (hidden files and folders are skipped); an explicitly named file is processed whatever its suffix. |
| `--out-dir DIR` | Directory for rendered outputs, created if needed. Defaults to `batch-output` in the current directory. |
| `--format` | `svg` (default), `png`, `pdf`, `json`, `kicad`, or `spice`, applied to every input. |
| `--recursive`, `-r` | Also include `.json` files in subdirectories of directory inputs. Without it, only the top level of each directory is used. |
| `--validate-only` | Check structure and electrical rules exactly like `circuit validate` (warnings alone pass, definite electrical errors fail) without writing any files. The output options are ignored in this mode. |
| `--fail-fast` | Stop at the first failure; remaining inputs are reported as skipped. Without it, every input is attempted. |
| `--force` | Replace existing output files. Without it, an existing output counts as a failure for that input and is left untouched. |
| `--color HEX`, `--optimize` | Image ink color and layout optimization for `svg`, `png`, and `pdf` only. |
| `--reference-net NAME` | SPICE node 0 for `--format spice`. |
| `--json` | Print one JSON summary object with `ok`, succeeded/failed/skipped counts, and a per-file `results` list (`input`, `output`, `status`, `error`, `code`, `diagnostics`). |
| `--quiet`, `-q` | Suppress per-file success lines; failures, skips, and the summary remain. |
| `--no-color` | Print plain text without terminal colors. |

Inputs are processed in the order given, with directory contents sorted by path. Each output keeps the input's base name: `led.json` becomes `led.svg`, `led.png`, `led.kicad_sch`, or `led.cir`, depending on `--format`. If two inputs would produce the same output name, the first keeps the plain name and later ones get `-2`, `-3`, and so on appended (`a/led.json` and `b/led.json` produce `led.svg` and `led-2.svg`). Giving the same file twice, directly or through a directory, processes it once and reports later occurrences as skipped. An output that would replace its own input file always fails.

Every run ends with a per-file status and a summary such as `Summary: 3 succeeded, 1 failed, 0 skipped (4 total).` A missing path or a directory with no matching `.json` files counts as a failure, and the remaining inputs still run. Outputs are written atomically, so a failed input never leaves a partial file, and a failed re-render with `--force` keeps the previous output. Batch rendering does not apply saved Settings appearance; pass `--color` or `--optimize` explicitly. SPICE batches support `--reference-net` only; use `circuit export` for AC phases and model bindings.

Exit code `0` means every input succeeded (skipped duplicates do not fail the run). Exit code `1` means at least one input failed or a batch option was invalid, such as `--color` with a non-image format. Argument parsing errors, such as giving no paths or an unknown `--format`, return `2`.

### Edit a netlist

Run `circuit edit circuit.json` in an interactive terminal to open and validate the file in the same editor. For scripts, supply an instruction and an output as shown below.

Use `circuit edit` to propose changes to an existing JSON netlist. The configured provider receives the netlist and the instruction. The command validates the candidate and saves it to a separate destination.

```bash
circuit edit rc_low_pass.json "Change R1 to 3.3 kOhm" --provider gemini --model YOUR_MODEL_ID -o edited.json
circuit validate edited.json
```

The command uses a saved provider and manual model when available. It never prompts for confirmation. Use a new destination or pass `--force` to replace an existing output. The input file cannot be the destination.

The same formats and format-specific options as `circuit export` apply. Use `--json` for a structured report that includes changes and electrical findings. Use `--stdin` in place of the input filename to read a netlist from a pipe, and `-o -` to write only the candidate JSON to stdout. In that mode, change summaries and diagnostics go to stderr.

Review the changes and electrical findings before using the circuit. Structural validation does not verify circuit behavior.

Use [Review and edit a netlist](#review-and-edit-a-netlist) in the interactive CLI to accept, discard, or undo a proposal before export. The provider receives the current netlist and instruction, so send only circuit details appropriate for that provider. Use local exports and BOM generation for work that must stay offline.

### Build a bill of materials

`circuit bom` builds a BOM locally from a structurally valid JSON netlist. It does not call an AI provider or infer supplier part numbers.

```sh
circuit bom led.json
circuit bom led.json -o led-bom.csv
circuit bom led.json -o led-bom.json --series E24
```

Without `-o`, the command prints a terminal table. A `.csv` or `.json` extension selects the file format. `--format csv` or `--format json` writes that representation to standard output when no output path is provided. `--format table` is the default for terminal output. A format that conflicts with the filename is rejected. Existing files require `--force`.

| Option | Meaning |
| --- | --- |
| `--stdin` | Read JSON from standard input instead of a file. |
| `-o`, `--output` | Save CSV or JSON to a file. |
| `--format table/csv/json` | Select terminal or standard-output representation. |
| `--series E6/E12/E24/E96` | Add informational nearest preferred-value suggestions for supported passive parts. Suggestions do not change the netlist or assert electrical suitability. |
| `--force` | Replace an existing file. |

The BOM includes physical items, ambiguous components, and excluded ideal or virtual elements in separate categories. Parts are grouped only when explicit identity and supplied specifications match. Unknown physical status remains visible.

The interactive [review screen](#review-and-edit-a-netlist) and the saved schematic screen both offer **View bill of materials**. In the Playground, render the current netlist and choose **CSV** or **JSON** under **Download → Bill of materials (BOM)** when the backend supports it. If the netlist changes, render it again before downloading.

### Validate a netlist

```sh
circuit validate led.json
```

| Argument or flag | Meaning |
| --- | --- |
| `FILE` | JSON netlist file, required unless `--stdin` is used. |
| `--stdin` | Read JSON from standard input instead of a file path. |
| `--no-color` | Print plain text without terminal colors. |

Validation checks structure and the available electrical rules. It does not write an output file. A structurally invalid netlist or a definite electrical error exits with code `1`; warnings alone do not fail the command. `--json` writes one JSON result to stdout, including separate structural and electrical results. Its top-level `valid` is false for either a structural failure or a definite electrical error.

```sh
circuit validate led.json --json
```

To validate piped JSON, use `type led.json | circuit validate --stdin --json` in Windows Command Prompt or PowerShell; use `cat led.json | circuit validate --stdin --json` on macOS or Linux. In JSON mode, malformed or unreadable input is also reported as JSON on stdout, with exit code `1`.

### Check electrical rules

```sh
circuit erc led.json
circuit erc led.json --json
```

`erc` runs the electrical-rule checker and prints its error, warning, and informational findings. It does not replace `validate`: `validate` reports both structure and electrical checks, while `erc` focuses on electrical findings. Both commands require a file or `--stdin`.

| Option | Meaning |
| --- | --- |
| `--json` | Print only the structured ERC report to stdout. Invalid input is returned as a JSON error object. |
| `--fail-on-warning` | Return exit code `1` when any warning is present. Without it, warnings alone return `0`. |
| `--stdin` | Read the JSON netlist from standard input instead of a file. Do not also provide a filename. |

For `circuit erc`, exit code `0` means no definite electrical errors (warnings are allowed unless `--fail-on-warning` is set); `1` means electrical errors or warnings with that option; `2` means the file, JSON, or netlist could not be read or validated. To pipe JSON, use `type led.json | circuit erc --stdin --json` on Windows or `cat led.json | circuit erc --stdin --json` on macOS or Linux.

The equivalent module command requires an explicit file path or `-` for standard input. Omitting the argument is a usage error (exit code `2`):

```sh
python -m circuitgen.erc led.json --json
cat led.json | python -m circuitgen.erc - --json
```

#### Example: interpreting ERC findings

The repository includes `examples/erc_issues.json` to demonstrate how `circuit erc` reports electrical issues on a netlist that is already structurally valid. Run it from the repository root:

```sh
circuit erc examples/erc_issues.json
```

It exits with code `1` because of one definite electrical error, and prints:

```text
ERC: 1 error(s), 7 warning(s), 0 info message(s)
ERROR CONFLICTING_VOLTAGE_SOURCES [V1, V2]: Parallel sources V1 (9 V) and V2 (5 V) specify different DC voltages.
  Suggestion: Avoid directly paralleling voltage sources with different voltages.
WARNING BYPASSED_COMPONENT [POWER, R1]: Both terminals of R1 connect to the same net; the component is bypassed.
  Suggestion: Check whether the two terminals were assigned to the intended nets.
WARNING DANGLING_NET [U1.IN+, UNUSED]: Net UNUSED has only one attached pin.
  Suggestion: Connect another terminal or remove an unused net declaration.
WARNING OUTPUT_CONFLICT [POWER, U1.OUT, U2.OUT]: More than one potentially driven output is connected to POWER.
  Suggestion: Check whether the outputs are push-pull, open-drain, or intentionally shared.
WARNING UNCONNECTED_POWER_PIN [U1.V+]: U1.V+ does not have a connection to another component.
  Suggestion: Check its power and ground connections against the device datasheet.
WARNING UNCONNECTED_POWER_PIN [U1.V-]: U1.V- does not have a connection to another component.
  Suggestion: Check its power and ground connections against the device datasheet.
WARNING UNCONNECTED_POWER_PIN [U2.V+]: U2.V+ does not have a connection to another component.
  Suggestion: Check its power and ground connections against the device datasheet.
WARNING UNCONNECTED_POWER_PIN [U2.V-]: U2.V- does not have a connection to another component.
  Suggestion: Check its power and ground connections against the device datasheet.
```

Each finding includes its severity, code, affected components/nets/pins in brackets, a short message, and a suggestion:

- **`CONFLICTING_VOLTAGE_SOURCES` (error):** `V1` (9 V) and `V2` (5 V) share both `POWER` and `RETURN`, directly paralleling different DC voltages.
- **`BYPASSED_COMPONENT` (warning):** Both `R1.a` and `R1.b` are attached to `POWER`, so `R1` is shorted across the same net.
- **`DANGLING_NET` (warning):** `UNUSED` connects only to `U1.IN+`.
- **`OUTPUT_CONFLICT` (warning):** Both `U1.OUT` and `U2.OUT` are connected to the same `POWER` net.
- **`UNCONNECTED_POWER_PIN` (warning):** Neither op-amp (`U1`, `U2`) has its `V+` or `V-` supply pin connected to another component.

Pass `--json` to get the same findings as a structured object with `ok`, `summary`, and `issues` fields.

**Validation vs. ERC:** Netlist validation checks the JSON schema and basic structure (required fields, valid component types, and pin references), so a file like `examples/erc_issues.json` can be structurally well-formed. Electrical rule checks inspect how those components are wired together to flag issues such as conflicting sources, bypassed parts, dangling nets, output conflicts, and unconnected power pins. `circuit validate` runs both; `circuit erc` reports only the electrical-rule findings.

### List built-in symbols

Use `symbols` to discover the built-in component symbol names accepted by CircuitGen. It does not require a netlist, provider key, or network connection.

```sh
circuit symbols
circuit symbols --json
circuit help symbols
```

| Option | Meaning |
| --- | --- |
| `--json` | Print the names as a JSON array, one string per built-in symbol. |
| `--no-color` | Request plain text output. The default text output is already uncolored; JSON remains machine-readable. |

The command prints one name per line by default and exits with code `0`. Invalid command-line arguments, such as an unknown option, use argparse's usage error exit code `2`.

### Show or open Settings

```sh
circuit config --show
```

| Argument or flag | Meaning |
| --- | --- |
| `--show` | Print saved preferences as JSON, without API keys. |
| `--no-color` | Print plain text without terminal colors. |

With no flags, `circuit config` opens the interactive Settings screen in a terminal. If standard input or output is not interactive, it prints the saved configuration instead.

## Troubleshooting

### Run diagnostics

```sh
python -m circuitgen doctor
python -m circuitgen doctor --debug
```

`doctor` checks the Python environment, installed package, launcher and PATH, dependencies, configuration, credential storage, and terminal. It does not change settings. `--debug` shows full tracebacks if a check fails.

### Check or update Windows PATH

```sh
python -m circuitgen setup-path --check
python -m circuitgen setup-path
```

| Flag | Meaning |
| --- | --- |
| `--check` | Report whether PATH needs an update without changing it. |
| `--yes`, `-y` | Apply the PATH update without asking for confirmation. |

Without `--check` or `--yes`, the command asks before updating the Windows user PATH. Restart the terminal after a PATH change. This command is for Windows; on other systems, use the relevant shell or environment setup.

### CircuitGen uses the wrong Python environment

Run `python -m circuitgen doctor`. If **Python Version**, **Python Environment Type**, or **CircuitGen Package** shows an unexpected version or location, activate the intended environment and install CircuitGen with that Python:

```sh
python -m pip install circuitgen
```

### CircuitGen or a dependency is missing

If Doctor reports a failed **CircuitGen Package** or **Dependency** check, reinstall or upgrade CircuitGen with the Python shown in the report:

```sh
python -m pip install --upgrade circuitgen
```

### Settings cannot be saved

The **Config Directory** check uses the same folder as Settings, including any override set through `CIRCUITGEN_CONFIG_DIR`. If it warns or fails, make sure the reported folder is writable by your account.

### Secure API key storage is unavailable

If **Credential Storage** warns, set the provider's environment variable. The CLI can use that key without saving it in Settings.

### Shared command options

| Option | Meaning |
| --- | --- |
| `--help`, `-h` | Show help for a command and exit. For example, `circuit render --help`. |
| `--version`, `-v` | Print the CircuitGen version and exit. |
| `--debug` | Enable diagnostic traceback output. Use `circuit --debug COMMAND` for global debug mode; `python -m circuitgen doctor --debug` is also supported. |

`--stdin` cannot be combined with a description or input filename. Use `--force` to replace an existing output file. The `generate` and `render` commands accept `.svg`, `.png`, or `.pdf`. Use `export` for additional formats.


