---
title: From natural language to circuit schematics
description: Follow a transistor switch from a written description to a JSON netlist and review the checks CircuitGen runs before and after generation.
slug: from-natural-language-to-circuit-schematics
date: 2026-12-10
authors: [ishaan]
tags: [ai, netlists]
tldr:
  - label: Prompt
    text: 'Specify the circuit topology, component values, and terminal connections. For the transistor switch, connect the pull-down resistor between the base and the return.'
  - label: Generation
    text: '`generate()` requests a JSON netlist from the selected provider. CircuitGen validates the draft and renders the schematic locally.'
  - label: Review
    text: 'Compare `result.netlist` with the prompt. A valid pin reference can still connect a component to the wrong net.'
  - label: Electrical checks
    text: 'Run `circuit erc switch.json` to check for selected electrical faults. Simulation requires device models and operating conditions.'
---

CircuitGen uses AI to convert natural-language circuit descriptions into JSON netlists. It validates and renders those netlists locally using the same engine that processes manually created circuits.

<!-- truncate -->

## AI netlist generation

<span id="give-the-model-a-smaller-job" />

CircuitGen asks the model to specify components and connections in a structured format. Each component has an ID, a type, and a value. Each net lists the terminals that share a connection. These references allow structural checks before the renderer assigns symbol positions or draws wires.

A request to turn on an LED with a switch can describe several circuits. The switch may carry the LED current directly or drive a transistor. Specify the intended topology, terminal connections, and required values to reduce ambiguity.

<figure>

![A description goes through an AI provider while manual JSON goes straight to the shared netlist, local checks, layout, routing and rendering](/img/blog/inputs.svg)

<figcaption>Both inputs reach the same local drawing engine.</figcaption>
</figure>

The AI path checks the draft before passing it to the local renderer. The offline path starts with a supplied netlist. Either path can return electrical findings alongside the schematic.

## Transistor switch example

<span id="an-example-with-an-open-switch" />

The following prompt specifies a low-side switch. The transistor sits between the LED load and the return. A pull-down resistor provides a path from the base to the return when the switch opens.

> Draw a 5 V DC circuit with an NPN transistor switching a red LED on the low side. Connect the positive supply through a 330 Ω resistor and then the LED to the collector. Connect the emitter to the return. A switch from the positive supply drives the base through 1 kΩ. Add a 10 kΩ resistor from the base to the return.

The reference netlist below comes from the repository and can be rendered offline. It did not come from a live provider request. See the [transistor switch example](/docs/examples#transistor-led-switch).

```json
{
  "components": [
    {"id": "V1", "type": "dc_source", "value": "5 V"},
    {"id": "SW1", "type": "switch", "value": "control"},
    {"id": "RB", "type": "resistor", "value": "1 kΩ"},
    {"id": "RP", "type": "resistor", "value": "10 kΩ"},
    {"id": "RL", "type": "resistor", "value": "330 Ω"},
    {"id": "D1", "type": "led", "value": "red"},
    {"id": "Q1", "type": "npn", "value": "NPN"}
  ],
  "nets": [
    {"name": "SUPPLY", "pins": ["V1.p", "SW1.a", "RL.a"]},
    {"name": "SWITCHED", "pins": ["SW1.b", "RB.a"]},
    {"name": "BASE", "pins": ["RB.b", "RP.a", "Q1.B"]},
    {"name": "LED_ANODE", "pins": ["RL.b", "D1.a"]},
    {"name": "COLLECTOR", "pins": ["D1.b", "Q1.C"]},
    {"name": "RETURN", "pins": ["Q1.E", "RP.b", "V1.n"]}
  ]
}
```

The `BASE` net connects `RB.b`, `RP.a`, and `Q1.B`. The other end of the pull-down, `RP.b`, shares the `RETURN` net with the emitter and the negative supply terminal. These two nets establish that the pull-down connects the base to the return.

Moving `RP.a` from `BASE` to `SWITCHED` would preserve valid terminal references but place the pull-down on the switch side of the drive resistor. That change would conflict with the prompt even if the renderer could draw it.

## Python API

<span id="what-the-python-call-does" />

Save the prompt as `switch.txt` and replace `YOUR_MODEL_ID` with an exact model ID. The example uses the key in `GEMINI_API_KEY` and keeps the result in memory with `output=None`. See the [AI provider guide](/docs/ai-providers) for provider and model settings.

```python
from pathlib import Path
from circuitgen import generate

prompt = Path("switch.txt").read_text(encoding="utf-8")
result = generate(prompt, provider="gemini", model="YOUR_MODEL_ID", output=None)
for net in result.netlist["nets"]:
    print(net["name"], net["pins"])
```

CircuitGen screens the description, prepares the generation instructions, and sends a request to the selected provider. Gemini and Anthropic have separate request handlers. Several other providers use an OpenAI-compatible request format. The provider and model are selected separately, and the expected netlist schema stays the same. See [ai.py](https://github.com/git-ishaan-kumar/circuitgen/blob/v1.1.0/src/circuitgen/ai.py).

After parsing the response, CircuitGen normalizes component values and validates the netlist. For eligible failures, it sends validation feedback to the provider and requests a corrected netlist. It allows up to two correction attempts after the initial response. Retrying eligible temporary request failures is a separate option.

CircuitGen also checks numerical targets in the prompt for supported LED, voltage divider, and RC circuits. It tracks explicitly requested values during repair and reports conflicts with fixed values. These checks cover selected topologies and targets.

## Offline rendering

<span id="draw-the-reference-circuit-offline" />

Save the reference netlist as `switch.json`. Run structural validation, inspect the electrical findings, and render an SVG with the following commands.

```sh
circuit validate switch.json --json
circuit erc switch.json
circuit render switch.json -o switch.svg
```

<figure>

![Rendered transistor switch with the red LED in the collector branch and a pull-down on the base](/img/blog/transistor-switch.svg)

<figcaption>The transistor controls current through the LED.</figcaption>
</figure>

The local renderer chooses symbol orientations and routes wires from the component and pin definitions. See [How CircuitGen draws a circuit](/blog/how-circuitgen-draws-a-circuit).

## Validation and limitations

<span id="what-you-still-need-to-check" />

Compare the generated connections with the request. Confirm each required part, value, and terminal assignment. Review any additional connections or components as assumptions. See the [netlist guide](/docs/netlists) for the terminal reference format.

Structural validation checks the netlist format and references. ERC reports selected conditions such as shorted supplies. Simulation estimates circuit behavior for specific device models and operating conditions. A physical build also requires checking ratings, tolerances, and package pinouts. For example, `Q1.B` identifies the logical base terminal. The part datasheet supplies the package pin number.

## Export the reviewed circuit

Keep the reviewed JSON to reproduce the circuit without another provider request. Use `circuit render` to create SVG, PNG, or PDF drawings. CircuitGen 1.2.0 also supports [JSON, KiCad, and SPICE output](/docs/exports) through `circuit export`.

```sh
circuit export switch.json -o reviewed.json
circuit export switch.json -o switch.kicad_sch
```

This switch uses an NPN transistor and an LED. Both have KiCad symbols. The SPICE exporter lacks models for these devices and also does not support the switch. A more detailed prompt cannot add that support. For a complete SPICE example, see [Exporting a circuit to KiCad and SPICE](/blog/engineering-exports).
