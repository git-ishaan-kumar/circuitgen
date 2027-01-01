---
title: Examples
description: Explore downloadable, rendered circuit netlists, including filters, rectifiers, amplifiers, timers, and Arduino circuits.
---

import useBaseUrl from '@docusaurus/useBaseUrl';

# Examples

Each schematic below was rendered from its downloadable JSON netlist. Download a file, then run:

```sh
circuit validate FILE.json
circuit render FILE.json -o FILE.svg
```

Validation checks the netlist and available electrical rules. It does not simulate the circuit or guarantee electrical safety.

You can also load and render these built-in circuits in the [CircuitGen Playground](https://circuitgen.vercel.app/playground), an interactive JSON netlist editor and schematic renderer.

The [export guide](./exports.md#export-a-circuit) uses `rc_low_pass.json` for all seven formats. The LED example supports KiCad but needs a device model for SPICE.

## Battery, resistor, and LED

<span className="docs-gallery-meta">3 components · 3 nets</span>

A 9 V battery drives a red LED through a 360 Ω resistor. This shows a complete supply and return path.

<a className="docs-download" href={useBaseUrl('/examples/led.json')} download="led.json"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v8m0 0 3-3m-3 3L5 7M3 12v2h10v-2" /></svg> Download led.json</a>

<div className="docs-schematic docs-gallery-schematic">
  <img className="docs-schematic--dark" src={useBaseUrl('/img/led-dark.svg')} alt="Battery, resistor, and LED in a loop" />
  <img className="docs-schematic--light" src={useBaseUrl('/img/led-light.svg')} alt="Battery, resistor, and LED in a loop" />
</div>

## Voltage divider

<span className="docs-gallery-meta">3 components · 3 nets</span>

R1 (2 kΩ) and R2 (1 kΩ) are in series across a 9 V battery. Measure `VOUT` at their junction relative to the negative terminal (`GND`). With no load, `VOUT = 9 V × R2 / (R1 + R2) = 3 V`.

<a className="docs-download" href={useBaseUrl('/examples/voltage_divider.json')} download="voltage_divider.json"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v8m0 0 3-3m-3 3L5 7M3 12v2h10v-2" /></svg> Download voltage_divider.json</a>

<div className="docs-schematic docs-gallery-schematic">
  <img className="docs-schematic--dark" src={useBaseUrl('/img/voltage_divider-dark.svg')} alt="9 V battery with a 2 kΩ resistor and a 1 kΩ resistor in series" />
  <img className="docs-schematic--light" src={useBaseUrl('/img/voltage_divider-light.svg')} alt="9 V battery with a 2 kΩ resistor and a 1 kΩ resistor in series" />
</div>

## RC low-pass filter

<span className="docs-gallery-meta">3 components · 3 nets</span>

A resistor and capacitor form a first-order filter. At 1.6 kΩ and 100 nF, its ideal unloaded cutoff is about 995 Hz. The output is their junction.

<a className="docs-download" href={useBaseUrl('/examples/rc_low_pass.json')} download="rc_low_pass.json"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v8m0 0 3-3m-3 3L5 7M3 12v2h10v-2" /></svg> Download rc_low_pass.json</a>

<div className="docs-schematic docs-gallery-schematic">
  <img className="docs-schematic--dark" src={useBaseUrl('/img/rc_low_pass-dark.svg')} alt="AC source, resistor, and capacitor low-pass filter" />
  <img className="docs-schematic--light" src={useBaseUrl('/img/rc_low_pass-light.svg')} alt="AC source, resistor, and capacitor low-pass filter" />
</div>

## Full-wave bridge rectifier

<span className="docs-gallery-meta">6 components · 4 nets</span>

Four diodes steer both halves of an isolated low-voltage AC input through a load resistor. The output is pulsating DC; there is no smoothing capacitor.

<a className="docs-download" href={useBaseUrl('/examples/bridge_rectifier.json')} download="bridge_rectifier.json"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v8m0 0 3-3m-3 3L5 7M3 12v2h10v-2" /></svg> Download bridge_rectifier.json</a>

<div className="docs-schematic docs-gallery-schematic">
  <img className="docs-schematic--dark" src={useBaseUrl('/img/bridge_rectifier-dark.svg')} alt="Four-diode bridge rectifier with AC input and load" />
  <img className="docs-schematic--light" src={useBaseUrl('/img/bridge_rectifier-light.svg')} alt="Four-diode bridge rectifier with AC input and load" />
</div>

## Transistor LED switch

<span className="docs-gallery-meta">7 components · 6 nets</span>

A switch feeds an NPN transistor's base through a resistor. The transistor controls LED current; a pull-down resistor keeps the base low when the switch is open.

<a className="docs-download" href={useBaseUrl('/examples/transistor_switch.json')} download="transistor_switch.json"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v8m0 0 3-3m-3 3L5 7M3 12v2h10v-2" /></svg> Download transistor_switch.json</a>

<div className="docs-schematic docs-gallery-schematic">
  <img className="docs-schematic--dark" src={useBaseUrl('/img/transistor_switch-dark.svg')} alt="NPN transistor switching an LED" />
  <img className="docs-schematic--light" src={useBaseUrl('/img/transistor_switch-light.svg')} alt="NPN transistor switching an LED" />
</div>

## Unbalanced Wheatstone bridge

<span className="docs-gallery-meta">6 components · 4 nets</span>

Four resistors make two divider branches, with a fifth joining their midpoints. The chosen ratios differ, so current can flow through the middle resistor.

<a className="docs-download" href={useBaseUrl('/examples/wheatstone.json')} download="wheatstone.json"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v8m0 0 3-3m-3 3L5 7M3 12v2h10v-2" /></svg> Download wheatstone.json</a>

<div className="docs-schematic docs-gallery-schematic">
  <img className="docs-schematic--dark" src={useBaseUrl('/img/wheatstone-dark.svg')} alt="Unbalanced five-resistor bridge" />
  <img className="docs-schematic--light" src={useBaseUrl('/img/wheatstone-light.svg')} alt="Unbalanced five-resistor bridge" />
</div>

## Non-inverting op-amp amplifier

<span className="docs-gallery-meta">7 components · 6 nets</span>

An op-amp with +/-9 V supplies and a feedback divider has an ideal gain of 11. A 100 mV input would give about 1.1 V in an ideal linear amplifier. A real op-amp must support the chosen rails and signal range.

<a className="docs-download" href={useBaseUrl('/examples/noninverting_opamp.json')} download="noninverting_opamp.json"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v8m0 0 3-3m-3 3L5 7M3 12v2h10v-2" /></svg> Download noninverting_opamp.json</a>

<div className="docs-schematic docs-gallery-schematic docs-gallery-schematic--wide">
  <img className="docs-schematic--dark" src={useBaseUrl('/img/noninverting_opamp-dark.svg')} alt="Non-inverting op-amp with dual supplies and feedback" />
  <img className="docs-schematic--light" src={useBaseUrl('/img/noninverting_opamp-light.svg')} alt="Non-inverting op-amp with dual supplies and feedback" />
</div>

## NE555 astable oscillator

<span className="docs-gallery-meta">8 components · 7 nets</span>

An NE555, two timing resistors, and a 10 µF capacitor form an astable oscillator. The standard approximation gives about 0.69 Hz; the LED follows its output.

<a className="docs-download" href={useBaseUrl('/examples/ne555.json')} download="ne555.json"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v8m0 0 3-3m-3 3L5 7M3 12v2h10v-2" /></svg> Download ne555.json</a>

<div className="docs-schematic docs-gallery-schematic docs-gallery-schematic--wide">
  <img className="docs-schematic--dark" src={useBaseUrl('/img/ne555-dark.svg')} alt="NE555 astable oscillator with LED output" />
  <img className="docs-schematic--light" src={useBaseUrl('/img/ne555-light.svg')} alt="NE555 astable oscillator with LED output" />
</div>

## Arduino Uno with I2C sensor and LED

<span className="docs-gallery-meta">4 components · 6 nets</span>

The Arduino shares 5 V and GND with a custom sensor, uses A4/A5 for I2C, and drives an LED from D9 through 330 Ω. This assumes a 5 V-compatible module with suitable I2C pull-ups fitted; otherwise add pull-ups and any required level shifting.

<a className="docs-download" href={useBaseUrl('/examples/controller.json')} download="controller.json"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v8m0 0 3-3m-3 3L5 7M3 12v2h10v-2" /></svg> Download controller.json</a>

<div className="docs-schematic docs-gallery-schematic docs-gallery-schematic--wide">
  <img className="docs-schematic--dark" src={useBaseUrl('/img/controller-dark.svg')} alt="Arduino Uno, I2C sensor module, and LED" />
  <img className="docs-schematic--light" src={useBaseUrl('/img/controller-light.svg')} alt="Arduino Uno, I2C sensor module, and LED" />
</div>
