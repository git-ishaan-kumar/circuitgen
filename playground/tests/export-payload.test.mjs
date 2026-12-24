import assert from "node:assert/strict";
import test from "node:test";
import { canDownload, downloadPayload, downloads, importNetlist, parseNetlist, downloadFilename, exportBackgroundFor, exportPayloadFor, previewAppearanceFor } from "../src/exportPayload.ts";

const defaults = {
  background: "theme",
  customBackground: "#123456",
  color: "",
  componentColor: "",
  wireColor: "",
  textColor: "",
};

test("theme-aware preview colors do not change the CLI-default export appearance", () => {
  for (const theme of ["light", "dark"]) {
    const preview = previewAppearanceFor(defaults, theme);
    assert.equal(preview.background, theme === "dark" ? "#111111" : "#ffffff");
    assert.equal(preview.color, theme === "dark" ? "#ffffff" : "#000000");

    const exported = exportPayloadFor({ netlist: {}, settings: preview }, defaults);
    assert.equal(exported.settings.background, "transparent");
    assert.equal(exported.settings.color, "#000000");
    assert.equal(exported.settings.component_color, null);
    assert.equal(exported.settings.wire_color, null);
    assert.equal(exported.settings.text_color, null);
  }
});

test("Same as Theme and Transparent use transparent export backgrounds", () => {
  assert.equal(exportBackgroundFor(defaults), "transparent");
  assert.equal(exportBackgroundFor({ ...defaults, background: "transparent" }), "transparent");
});

test("explicit backgrounds apply in preview and export", () => {
  for (const background of ["white", "black", "custom"]) {
    const preferences = { ...defaults, background };
    const preview = previewAppearanceFor(preferences, "dark");
    const exported = exportPayloadFor({ netlist: {}, settings: preview }, preferences);
    const expected = background === "custom" ? "#123456" : background === "white" ? "#ffffff" : "#000000";
    assert.equal(preview.background, expected);
    assert.equal(exported.settings.background, expected);
  }
});

test("explicit foreground choices are retained in both preview and export", () => {
  const preferences = {
    ...defaults,
    color: "#112233",
    componentColor: "#223344",
    wireColor: "#334455",
    textColor: "#445566",
  };
  for (const theme of ["light", "dark"]) {
    const preview = previewAppearanceFor(preferences, theme);
    const exported = exportPayloadFor({ netlist: {}, settings: preview }, preferences);
    assert.equal(preview.color, "#112233");
    assert.equal(exported.settings.color, "#112233");
    assert.equal(exported.settings.component_color, "#223344");
    assert.equal(exported.settings.wire_color, "#334455");
    assert.equal(exported.settings.text_color, "#445566");
  }
});

test("reset preferences restore theme-aware preview and CLI-default export values", () => {
  const reset = { ...defaults };
  assert.deepEqual(previewAppearanceFor(reset, "dark"), {
    background: "#111111", color: "#ffffff", component_color: null, wire_color: null, text_color: null,
  });
  const exported = exportPayloadFor({ netlist: {}, settings: previewAppearanceFor(reset, "dark") }, reset);
  assert.equal(exported.settings.color, "#000000");
  assert.equal(exported.settings.background, "transparent");
});

test("export resolution preserves the successful payload's netlist and non-appearance settings", () => {
  const payload = {
    netlist: { components: [{ id: "R1" }], nets: [] },
    settings: { ...previewAppearanceFor(defaults, "dark"), show_component_ids: true, optimize: true },
  };
  const exported = exportPayloadFor(payload, defaults);
  assert.deepEqual(exported.netlist, payload.netlist);
  assert.equal(exported.settings.optimize, true);
  assert.equal(exported.settings.show_component_ids, true);
  assert.notEqual(exported, payload);
  assert.notEqual(exported.settings, payload.settings);
});


test("engineering payloads omit image preferences and preserve explicit SPICE zero", () => {
  const netlist = { components: [], nets: [] };
  const payload = { netlist, settings: { optimize: true } };
  for (const format of ["json", "kicad"]) {
    assert.deepEqual(downloadPayload(format, payload, defaults), { netlist, format });
  }
  assert.deepEqual(downloadPayload("spice", payload, defaults, "GND", { V1: "0", V2: "-45" }),
    { netlist, format: "spice", spice: { reference_net: "GND", ac_phase_degrees: { V1: 0, V2: -45 } } });
  for (const phase of ["", " ", "NaN", "1e400"]) {
    assert.throws(() => downloadPayload("spice", payload, defaults, "", { V1: phase }));
  }
  assert.deepEqual(Object.values(downloads).map(([, ext]) => ext),
    [".svg", ".png", ".pdf", ".json", ".kicad_sch", ".cir"]);
});

test("only current valid results can be downloaded", () => {
  assert.equal(canDownload("a", "a", false, false), true);
  for (const args of [["", "", false, false], ["a", "b", false, false],
    ["a", "a", true, false], ["a", "a", false, true]]) {
    assert.equal(canDownload(...args), false);
  }
});

test("JSON import checks UTF-8, duplicate keys, file type, depth and size", async () => {
  const data = { components: [{ id: "R1", value: "1 k\u03a9" }], nets: [] };
  assert.deepEqual(JSON.parse(await importNetlist(new File([JSON.stringify(data)], "rc.JSON"))), data);
  for (const file of [new File(["{}"], "bad.cir"), new File([new Uint8Array([255])], "bad.json"),
    new File([" ".repeat(65537)], "big.json"), new File(["{"], "bad.json")]) {
    await assert.rejects(importNetlist(file));
  }
  assert.throws(() => parseNetlist('{"a":1,"\\u0061":2}'), /Duplicate/);
  assert.throws(() => parseNetlist('{"a":' + "[".repeat(16) + "]".repeat(16) + "}"), /deeply/);
});

test("all downloads use a fixed netlist filename", () => {
  assert.deepEqual(Object.keys(downloads).map(downloadFilename), [
    "netlist.svg", "netlist.png", "netlist.pdf", "netlist.json", "netlist.kicad_sch", "netlist.cir",
  ]);
});
