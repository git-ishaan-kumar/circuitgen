---
title: CircuitGen in the browser
description: Load, edit, validate, and render an NE555 oscillator in the CircuitGen Playground. Export the schematic or save JSON for offline rendering.
slug: circuitgen-in-the-browser
date: 2026-12-08
authors: [ishaan]
tags: [playground]
tldr:
  - label: Edit an example
    text: 'Open the NE555 Astable Oscillator, change `C1` to `22 µF`, and select Render.'
  - label: Validation
    text: 'An unknown pin stops rendering. Electrical warnings can appear alongside a completed schematic.'
  - label: Downloads
    text: 'Save the schematic as SVG, PNG, or PDF. Download JSON to keep an editable copy of the circuit.'
  - label: Offline rendering
    text: 'The hosted Playground requires an internet connection to render. Run `circuit render oscillator.json -o local-oscillator.svg` locally with the saved netlist.'
---

The CircuitGen Playground is a browser-based JSON netlist editor and schematic renderer. It supports built-in circuit examples, appearance customization, and SVG, PNG, PDF, and JSON downloads without requiring a local installation or API key.

<!-- truncate -->

## Circuit examples

<span id="open-a-filter" />

Open the example gallery and choose **NE555 Astable Oscillator**. The netlist uses an NE555 timer, two timing resistors, and a timing capacitor to drive a red LED. On smaller screens, switch between the editor and preview tabs. [Open the CircuitGen Playground](https://circuitgen.vercel.app/playground).

<figure>

![NE555 astable oscillator with a battery supply, timing network, and LED output](/img/ne555-light.svg)

<figcaption>The oscillator example uses a 10 µF timing capacitor.</figcaption>
</figure>

Change the timing capacitor `C1` from `10µF` to `22 µF` in the editor. Keep the value in quotation marks.

```json
{"id": "C1", "type": "capacitor", "value": "22 µF"}
```

Select **Render** or press Ctrl+Enter (Cmd+Enter on macOS). The new value appears without changing the capacitor's connections to `TIMING` and `GND`. Increasing the capacitance lowers the nominal oscillation frequency. The preview shows the schematic without simulating the output waveform.

The editor uses Monaco and supports importing a local JSON file. Select **Format** or press Ctrl+Shift+F (Cmd+Shift+F on macOS) to format the netlist.

## Netlist validation

<span id="try-a-deliberate-error" />

To check how the Playground reports an invalid terminal, change `C1.a` to `C1.x` in the timing net and select **Render**. The JSON remains syntactically valid, but the capacitor symbol defines only pins `a` and `b`. Validation rejects the unknown pin. Restore `C1.a` and render again.

Open the electrical findings in the preview to inspect any reported warnings or errors. A warning can accompany a successful render. A structural error stops the render. The preview can retain a previous drawing while the editor contains unrendered changes. Schematic downloads require a successful render of the current netlist and settings.

## Preview and appearance

<span id="make-the-preview-comfortable-to-read" />

The **Arduino Uno Controller** example illustrates a controller with several external connections. Use the zoom buttons or scroll over the preview to change the zoom. Enable panning and drag to move the drawing. Select the zoom percentage to fit the schematic to the preview.

Open **Settings** to set the background and choose separate component, wire, and text colors. Select **Apply & Render** to update the schematic.

The preview theme and export appearance have separate defaults. Dark mode can display light ink on a dark canvas. The default SVG export uses black ink and a transparent background. Set explicit colors and a background when the exported drawing requires them.

## Export formats

<span id="which-file-should-you-take-with-you" />

Choose **Download** to save SVG, PNG, PDF, or JSON. SVG preserves vector geometry. PNG saves a bitmap, and PDF contains a rasterized schematic. JSON saves the netlist independently of the preview zoom and appearance settings.

The Playground stores workspace data and preferences in browser storage when available. Download the JSON before clearing browser data or switching devices.

## Rendering backend

<span id="where-rendering-happens" />

The editor runs in the browser. For rendering, the hosted Playground sends the netlist and appearance settings to a Python service that uses the published CircuitGen package. The service returns SVG and electrical findings. Hosted rendering and schematic exports require an internet connection. The workflow uses JSON netlists and makes no AI provider requests.

For local offline rendering, install CircuitGen and save the edited example as `oscillator.json`. See [Getting started with CircuitGen](/blog/getting-started-with-circuitgen).

```sh
circuit render oscillator.json -o local-oscillator.svg
```

The [netlist guide](/docs/netlists) describes the component and pin references used in the oscillator and the rules for adding more terminals to a net.
