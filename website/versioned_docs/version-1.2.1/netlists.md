---
title: Netlists
description: Build and validate JSON circuit netlists with component IDs, pin references, and connected nets for netlist-to-schematic conversion.
---

import useBaseUrl from '@docusaurus/useBaseUrl';
import Tabs from '@theme/Tabs';
import TabItem from '@theme/TabItem';

# Netlists

<div className="docs-reading-time"><strong>Estimated read</strong><span>~4-6 min</span></div>

<div className="docs-tldr">
  <strong>TL;DR</strong>
  <ul>
    <li><strong>Structure:</strong> A netlist is one JSON object with <code>components</code> and <code>nets</code> arrays. Components describe the parts; nets describe which terminals are connected.</li>
    <li><strong>Component:</strong> Give each part a unique <code>id</code>, a supported <code>type</code>, and a display <code>value</code>. Built-in types have predefined pins; unknown types need an explicit <code>pins</code> list.</li>
    <li><strong>Connections:</strong> Write each terminal as <code>componentID.pinName</code>, such as <code>R1.a</code>. A net's <code>name</code> labels the connection; its <code>pins</code> array lists the terminals that share it.</li>
    <li><strong>Rules:</strong> IDs and net names start with a letter and then use letters, digits, or underscores. Each reference must point to an existing component and valid pin, and a pin can belong to only one net.</li>
    <li><strong>Check or draw:</strong> Run <code>circuit validate FILE.json</code> to check netlist structure and available electrical rules, or <code>circuit render FILE.json -o FILE.svg</code> to create a schematic.</li>
  </ul>
</div>

## Netlist structure

A netlist is a JSON object with two arrays: `components` and `nets`. Start with this shape, then add parts and connections to the arrays:

```json
{
  "components": [],
  "nets": []
}
```

Each item in `components` describes one part. Each item in `nets` describes one electrical connection shared by one or more component terminals.

Save netlist files as UTF-8 JSON. The current format is unversioned. Only `components` and `nets` are allowed at the top level. CircuitGen rejects unknown fields, including `version` and `schema_version`. The CLI and terminal interface also reject duplicate JSON keys and nonstandard numbers such as `NaN` and `Infinity`.

To edit and render a netlist interactively, open the [CircuitGen Playground](https://circuitgen.vercel.app/playground). Download JSON to keep the editable input. The [export guide](./exports.md) covers the available formats and their component requirements.

## Built-in components

Use a built-in `type` when CircuitGen already has a symbol for the part. Its pin names are predefined, so you do not need to add a `pins` field. The [Components reference](./components.md) lists built-in types and their exact pins.

### Component fields

| Field | What it means | Rules |
| --- | --- | --- |
| `id` | Unique name for this instance, such as `R1` or `U1`. | Must begin with an ASCII letter; after that, use letters, digits, or `_`. Maximum 32 characters. |
| `type` | Symbol or component definition to use, such as `resistor`, `battery`, or `ne555`. | Must begin with a letter and use letters, digits, or `_`. Built-in types use their registered pin names. |
| `value` | Text shown as the component's value or label. | Required string. Recognized electrical values are formatted for display; descriptive labels are kept. |
| `pins` | Logical pin names for a custom or unknown type. | Optional for built-ins; required for unknown types. Pin names are case-sensitive. |

For example, these components use built-in symbols and pins:

```json
{"id": "R1", "type": "resistor", "value": "10 kΩ"}
{"id": "B1", "type": "battery", "value": "9 V"}
{"id": "D1", "type": "led", "value": "red"}
```

The resistor and LED have pins `a` and `b`; the battery has pins `p` and `n`. Use the exact pin spelling shown in the [Components reference](./components.md). Pin names are case-sensitive.

## Custom components

Use a custom component when the part has no built-in symbol. Supply its logical pin names in `pins`; CircuitGen draws it as a rectangular symbol. The names are yours to choose, but each must be 1–24 characters using letters, digits, `_`, `+`, or `-`, and no two pins on the same component may have the same name.

```json
{"id": "S1", "type": "soil_sensor_module", "value": "Sensor", "pins": ["VCC", "GND", "OUT"]}
```

Because this type is not built in, `pins` defines the terminals available to references such as `S1.OUT`. These are labels for the schematic, not a verified physical pinout. Do not add a custom `pins` list to redefine the pins of a built-in type; its list must match the registered pins.

## Terminal references and nets

A terminal reference identifies one pin on one component. It has exactly one dot:

```text
componentID.pinName
```

For example, `R1.a` means pin `a` on component `R1`. `R1` is the component ID; `a` is the pin name. Neither is a net name.

Every net has a `name` and a `pins` array. The net name labels the connection, while the array contains terminal references. All pins in one array are electrically connected. A net name starts with a letter and can then contain letters, digits, or underscores; names are unique within a netlist.

### Connect two terminals

This joins battery positive to one side of a resistor:

```json
{"name": "SUPPLY", "pins": ["B1.p", "R1.a"]}
```

`SUPPLY` is only the connection's label. The references `B1.p` and `R1.a` identify the actual terminals.

### Join several terminals

Add more references to the same array when they share one connection:

```json
{"name": "SUPPLY", "pins": ["B1.p", "R1.a", "S1.VCC"]}
```

This connects all three listed terminals to the same net. Every reference must name a component in `components` and one of that component's valid pins. A pin can appear in only one net.

### Connect nets through a component

A component joins its own terminals as part of the circuit, but its different terminals remain distinct pins. For example, if `R1.a` is on `SUPPLY` and `R1.b` is on `LED_IN`, the resistor connects those two nets through its body. `SUPPLY` and `LED_IN` remain separate net names.

```json
{"name": "SUPPLY", "pins": ["B1.p", "R1.a"]}
{"name": "LED_IN", "pins": ["R1.b", "D1.a"]}
```

### Ground and power connections

Names such as `GND`, `VCC`, or `5V` do not create a voltage source, power symbol, or ground symbol. They only label nets. Connect actual source terminals, such as `B1.p` and `B1.n`, to the appropriate nets. To draw a ground symbol, include a `ground` component and connect its `gnd` terminal. CircuitGen does not add power or ground symbols just because of a net's name.

## Complete LED example

Save this as `led.json`, or <a href={useBaseUrl('/examples/led.json')} download="led.json">download it</a>:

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

`SUPPLY` connects the battery's positive terminal to the resistor. `LED_ANODE` connects the resistor to the LED's anode (`a`). `RETURN` connects the LED's other terminal (`b`) to the battery's negative terminal. Together, the three nets and the components form one loop.

<div className="docs-schematic docs-schematic--compact">
  <img className="docs-schematic--dark" src={useBaseUrl('/img/led-dark.svg')} alt="Rendered battery, resistor, and LED loop" />
  <img className="docs-schematic--light" src={useBaseUrl('/img/led-light.svg')} alt="Rendered battery, resistor, and LED loop" />
</div>

## Common mistakes

**Referencing a component that does not exist**

Invalid: `R2` is not in the `components` array.

```json
{"name": "SUPPLY", "pins": ["V1.p", "R2.a"]}
```

Correct it by referencing an existing component, or add `R2` to `components`:

```json
{"name": "SUPPLY", "pins": ["V1.p", "R1.a"]}
```

**Using the wrong pin name**

Invalid: a battery uses `p` and `n`, not `+` and `-`.

```json
{"name": "SUPPLY", "pins": ["V1.+", "R1.a"]}
```

Correct: use the built-in battery pin name `p`:

```json
{"name": "SUPPLY", "pins": ["V1.p", "R1.a"]}
```

**Reusing a component ID**

Invalid: each component must have a unique ID.

```json
{"components": [{"id": "R1", "type": "resistor", "value": "1 kΩ"}, {"id": "R1", "type": "resistor", "value": "2 kΩ"}]}
```

Correct: assign the second part a different ID, such as `R2`.

**Assigning one pin to multiple nets**

Invalid: `R1.a` appears in both nets.

```json
{"name": "SUPPLY", "pins": ["V1.p", "R1.a"]}
{"name": "OTHER", "pins": ["R1.a", "D1.a"]}
```

Correct it by putting `R1.a` in only one net. If the terminals should all be connected together, place them in the same net's `pins` array.

## Validate and render

Use the interface that fits the current workflow to validate and render the netlist.

<Tabs defaultValue="command" groupId="netlist-workflow">
<TabItem value="command" label="Command Line">

Validate the JSON and its terminal references before rendering:

```sh
circuit validate led.json
```

Validation checks the netlist structure, component IDs, pin references, and available electrical rules. It is not a circuit simulation and does not certify electrical safety.

Render a schematic to SVG:

```sh
circuit render led.json -o led.svg
```

Rendering also checks that CircuitGen can create an electrically verified layout and route the wires. A valid netlist may still fail to render if a collision-free layout cannot be found.

</TabItem>
<TabItem value="interactive" label="Interactive CLI">

Run `circuit` and choose **Validate** to check the JSON structure and available electrical rules. Choose **Render** to open a JSON file and create a schematic. Both workflows work offline.

</TabItem>
<TabItem value="python" label="Python">

```python
from circuitgen import from_netlist, load_netlist, validate

netlist = load_netlist("led.json")
check = validate(netlist)
print(check.valid, check.errors)

result = from_netlist(netlist, output="led.svg")
```

`validate()` checks the netlist structure and available electrical rules. `from_netlist()` validates again before rendering and raises `NetlistRenderError` if the netlist cannot be rendered.

</TabItem>
<TabItem value="playground" label="Playground">

Open the [CircuitGen Playground](https://circuitgen.vercel.app/playground), load the LED example or import a JSON file, and select **Render**. The preview shows the rendered schematic or an error if the input cannot be rendered.

</TabItem>
</Tabs>
