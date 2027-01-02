"""Searchable help content for the desktop application.

This module is deliberately free of Qt imports so the topic data and the
search logic can be tested without a GUI. The help window in
:mod:`circuitgen.desktop.help_window` renders these topics; keep the text
here accurate to the shipped application and documentation, and do not
describe features that do not exist.

Topic bodies are Markdown. The literal token ``{version}`` is replaced by
the help window with the running CircuitGen version.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HelpTopic:
    """One help topic: stable id, display title, Markdown body, keywords."""

    id: str
    title: str
    body: str
    keywords: tuple[str, ...] = ()

    def matches(self, terms: tuple[str, ...]) -> bool:
        """Return True when every term appears in the title, body, or keywords."""
        haystack = " ".join((self.title, self.body, *self.keywords)).casefold()
        return all(term in haystack for term in terms)


def search_topics(
    query: str, topics: tuple[HelpTopic, ...] | None = None
) -> tuple[HelpTopic, ...]:
    """Return the topics matching ``query``, in their original order.

    Matching is case-insensitive. A query is split into whitespace-separated
    terms and every term must appear somewhere in a topic's title, body, or
    keywords. An empty or whitespace-only query returns every topic, so
    clearing the search box restores the full list.
    """
    if topics is None:
        topics = HELP_TOPICS
    terms = tuple(query.casefold().split())
    if not terms:
        return tuple(topics)
    return tuple(topic for topic in topics if topic.matches(terms))


HELP_TOPICS: tuple[HelpTopic, ...] = (
    HelpTopic(
        id="getting-started",
        title="Getting started",
        keywords=("welcome", "install", "launch", "recent", "start"),
        body="""\
CircuitGen generates circuit schematics from text descriptions or JSON
netlists. The welcome window offers **New Circuit** to start a blank circuit
and **Open Netlist** to pick a JSON file or paste one. Under **Get Started**:

- **Generate** opens a description form, then opens the generated circuit
  unsaved in the regular editor and preview.
- **Edit** opens a JSON netlist in the workspace with the AI Edit panel
  expanded, ready to propose a change for your review.
- **Render** opens a JSON netlist and displays its schematic.
- **Validate** shows structure diagnostics and electrical rule findings.
- **Configure provider** selects the AI provider and model used by Generate and Edit.
- **Help** opens this window.

Render and Validate work offline and need no API key. Generate and Edit
need a provider, a model, and a key (see *Generate and edit with AI*).

Circuits you open appear under **Recent Circuits**. Click one, or select it
and press Enter, to reopen it in the workspace. Right-click an entry to
remove it, or use **Clear list** to remove all entries; neither action
deletes the circuit file itself.

Install or upgrade the desktop application with:

```sh
python -m pip install "circuitgen[desktop]"
circuitgen-desktop
```

You can also launch it with `python -m circuitgen.desktop`.
""",
    ),
    HelpTopic(
        id="generate-edit",
        title="Generate and edit with AI",
        keywords=("ai", "provider", "model", "api key", "prompt", "describe"),
        body="""\
**Generate** turns a written description into a draft netlist. Describe the
components and how they connect, for example "A 9 V battery connected in
series with a 360 Ω resistor and a red LED", then choose **Generate
circuit**. The generated circuit opens unsaved in the regular editor and
preview; save it to keep it.

**Edit** opens an existing JSON netlist in the workspace with the AI Edit
panel expanded. Describe the change you want, such as "Change R1 to
2.2 kOhm", then choose **Propose edit**. Review the change summary and the
proposed preview, then choose **Apply changes** or **Reject**. The original
netlist stays in place until you apply a proposal, and accepted edits
remain unsaved until you save. **Undo AI edit** is available while the
netlist still matches the accepted proposal.

Both actions use the provider and model chosen in **Configure provider**. Desktop
and the interactive CLI share provider and model preferences and
credentials stored in the operating system credential store. Desktop can
also use a session-only key in the current Desktop process, or read the
provider's API key environment variable. If no provider or model is
selected, CircuitGen asks you to choose one first.

AI output is a draft: structural validation and electrical checks run
locally on every proposal, but you should still check the values and
connections before relying on a circuit.
""",
    ),
    HelpTopic(
        id="open-render-validate",
        title="Open, render, and validate netlists",
        keywords=("open", "schematic", "electrical checks", "erc", "offline",
                  "theme", "workspace"),
        body="""\
Choose **Open Netlist**, **Render**, or **Validate** on the welcome window
to pick a JSON file or paste a netlist. You can also open files from the
File menu or Recent Circuits. CircuitGen loads
and checks the netlist in the background; the workspace then shows the file
name, its component and net counts, and how many electrical errors and
warnings were found.

- **Schematic** draws the open netlist.
- **Electrical checks** shows the validation report: whether the netlist
  structure is valid, plus the electrical rule findings.
- **Welcome** returns to the start screen without closing the document.

Structural validation is authoritative: unknown pins, duplicate IDs, and
malformed connections are errors, not layout problems. Electrical rule
checks (ERC) are reported separately as errors or warnings and do not
change the netlist. Validation does not simulate the circuit or guarantee
electrical safety.

Opening, rendering, and validating work offline and never contact an AI
provider. Use the **View** menu to switch between the light and dark
themes.
""",
    ),
    HelpTopic(
        id="netlists",
        title="JSON netlist format",
        keywords=("json", "components", "nets", "pins", "format", "example"),
        body="""\
A netlist is one JSON object with `components` and `nets` arrays. Only
those two top-level fields are allowed.

Each component has a unique `id`, a `type`, and a display `value`. Built-in
types have predefined pins; an unknown type must also declare its logical
`pins`. Each net has a `name` and a `pins` array of terminal references in
the form `componentID.pinName`, such as `R1.b`. Every pin in one net is
electrically connected, and a pin can belong to only one net.

IDs and net names start with a letter and then use letters, digits, or
underscores. Pin names are case-sensitive and must match the component's
registered pins exactly.

A complete LED circuit:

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

A net named `GND`, `VCC`, or `5V` is only a label: it does not add a
ground symbol or a power source. Connect actual source terminals, and add
a `ground` component to draw a ground symbol.
""",
    ),
    HelpTopic(
        id="components",
        title="Components and pins",
        keywords=("resistor", "capacitor", "led", "transistor", "opamp",
                  "ne555", "arduino", "custom", "symbols", "catalog"),
        body="""\
Use a built-in component's exact `type` and case-sensitive pin names:

- **Passive:** `resistor`, `capacitor`, and `inductor` connect through
  pins `a` and `b`.
- **Diodes:** `diode` and `led` use `a` for the anode and `b` for the
  cathode.
- **Sources and ground:** `battery`, `dc_source`, `ac_source`, and
  `current_source` use `p` (positive) and `n` (negative); `ground` uses
  its single `gnd` terminal.
- **Other parts:** `switch`, `lamp`, and `fuse` connect through `a` and
  `b`.
- **Transistors:** `npn` and `pnp` use `C`, `B`, and `E`; `nmos` and
  `pmos` use `G`, `D`, and `S`.
- **Integrated circuits:** `opamp` uses `IN+`, `IN-`, `OUT`, `V+`, and
  `V-`. `ne555` uses `TRIG`, `RESET`, `CTRL`, `THRES`, `OUT`, `DISCH`,
  `VCC`, and `GND`. `arduino_uno` exposes digital pins `D0`–`D13`, analog
  pins `A0`–`A5`, and `3V3`, `5V`, `VIN`, `GND`, and `RESET`.

Run `circuit symbols` in a terminal to list the built-in symbols.

For a part with no built-in type, declare a custom component with its own
`pins` list; CircuitGen draws it as a rectangular symbol. Pin names are
unique, case-sensitive strings of 1–24 characters using letters, digits,
`_`, `+`, or `-`.

These pins describe the logical symbol only. CircuitGen does not verify a
part's physical package pinout, voltage levels, or electrical ratings.
""",
    ),
    HelpTopic(
        id="exports",
        title="Saving and exporting",
        keywords=("export", "svg", "png", "pdf", "kicad", "spice", "save",
                  "download", "format"),
        body="""\
In the desktop application, a generated circuit opens unsaved in the
editor, and an accepted edit stays unsaved until you save it. Use the
**Save** menu to write the netlist as a JSON file or export the schematic.
Keep the JSON file: it is the editable source CircuitGen can reload.

The desktop **Save** menu offers these formats, also available through
the shared export tools:

| Format | Extension | Contents |
| --- | --- | --- |
| SVG | `.svg` | Vector symbols, wires, and text |
| PNG | `.png` | Bitmap image |
| PDF | `.pdf` | Document containing a rasterized schematic |
| JSON | `.json` | Components, values, pins, and nets |
| KiCad | `.kicad_sch` | Editable single-sheet schematic |
| SPICE | `.cir` | Device statements for external analysis |

Under **Bill of materials**, choose CSV or JSON to review parts, unknown
physical status, and excluded components before export. Preferred-value
suggestions leave the circuit unchanged.

Export an existing netlist from a terminal; the extension selects the
format, and existing files require `--force`:

```sh
circuit export led.json -o led.svg
circuit export led.json -o led.kicad_sch
circuit export rc_low_pass.json -o filter.cir --reference-net RETURN --ac-phase V1=0
```

SPICE export needs a reference net (node `0`) and a phase in degrees for
each AC source, and some component types need an explicit device model or
subcircuit binding. Changes made in KiCad or a SPICE editor cannot be
imported back into CircuitGen.
""",
    ),
    HelpTopic(
        id="keyboard-shortcuts",
        title="Keyboard shortcuts",
        keywords=("keys", "shortcut", "f1", "quit", "delete", "enter"),
        body="""\
Desktop shortcuts:

- **F1** — open this help window (also **Help → CircuitGen Help**).
- **Alt+F4** on Windows, or **Ctrl+Q** on Linux and **⌘Q** on macOS —
  quit CircuitGen (**File → Quit**).
- **Enter** — reopen the selected entry in **Recent Circuits**.
- **Delete** — remove the selected entry from **Recent Circuits** while
  the list has focus. The circuit file is not deleted.
- **Esc** — close a dialog such as this help window.

In this window, type in the search box to filter the topic list as you
type; clearing the box shows every topic again.
""",
    ),
    HelpTopic(
        id="command-line",
        title="Command line and Python",
        keywords=("cli", "terminal", "circuit", "python", "api", "commands",
                  "bom", "doctor"),
        body="""\
The same engine is available in a terminal and from Python. Run `circuit`
for the interactive interface, or use the direct commands:

- `circuit generate "DESCRIPTION"` — make a schematic from a description
  (AI provider and model required).
- `circuit render FILE.json -o FILE.svg` — draw a JSON netlist, offline.
- `circuit validate FILE.json` — check structure and electrical rules.
- `circuit erc FILE.json` — show only the electrical rule report.
- `circuit edit FILE.json` — propose AI changes to a netlist.
- `circuit export FILE.json -o FILE.kicad_sch` — export another format.
- `circuit bom FILE.json` — build an offline bill of materials.
- `circuit symbols` — list the built-in symbols.
- `circuit config` — open Settings or show saved preferences.
- `circuit doctor` — diagnose the installation and settings.
- `circuit help` — show command help.

From Python, `generate()` creates a circuit from a description, while
`from_netlist()`, `validate()`, and `render()` work with JSON netlists
offline:

```python
from circuitgen import from_netlist, validate

check = validate(netlist)
result = from_netlist(netlist, output="led.svg")
```
""",
    ),
    HelpTopic(
        id="troubleshooting",
        title="Troubleshooting",
        keywords=("error", "doctor", "missing", "provider", "invalid",
                  "problem", "fix"),
        body="""\
**The desktop application does not start.** Install the optional desktop
dependencies with `python -m pip install "circuitgen[desktop]"`, then run
`circuitgen-desktop` or `python -m circuitgen.desktop`.

**Generate or Edit asks for a provider and model.** Open **Configure provider**,
choose a provider, enter a model available to your account, and make sure
a key is saved in the operating system credential store, entered for this
session only, or set in the provider's API key environment variable.
Rendering and validating do not need a key.

**A netlist will not open.** The status bar shows the error and the
previously open document is kept. Common causes are invalid JSON, a
terminal reference such as `R2.a` naming a component that does not exist,
a pin name that does not match the component's registered pins (pin names
are case-sensitive), or one pin appearing in two nets. **Validate** shows
the full diagnostics.

**The window will not close.** An operation is still running; wait for it
to finish, then close the window.

**Something else is wrong.** Run `python -m circuitgen doctor` in a
terminal. It reports PASS, WARNING, or FAIL for Python, the installed
package, the launcher, PATH, dependencies, configuration, credentials, and
the terminal, with suggested actions under the summary.
""",
    ),
    HelpTopic(
        id="about",
        title="About CircuitGen",
        keywords=("version", "about", "license", "documentation", "website"),
        body="""\
CircuitGen {version} generates circuit schematics from text descriptions
or JSON netlists. AI providers draft netlists; validation, electrical
checks, component placement, wire routing, rendering, and export are
handled locally by deterministic code, so manual netlist workflows work
offline and without credentials.

The buttons below this window open the online documentation: Getting
Started, Examples, and the Command Line reference. The project home page
is <https://github.com/ishaan-kumar0/circuitgen>.
""",
    ),
)
