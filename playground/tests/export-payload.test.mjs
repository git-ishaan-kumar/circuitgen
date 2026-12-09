import assert from "node:assert/strict";
import test from "node:test";
import { exportBackgroundFor, exportPayloadFor } from "../src/exportPayload.ts";

test("Same as Theme exports transparently", () => {
  assert.equal(exportBackgroundFor({ background: "theme", customBackground: "#123456" }), "transparent");
});

test("Transparent stays transparent on export", () => {
  assert.equal(exportBackgroundFor({ background: "transparent", customBackground: "#123456" }), "transparent");
});

test("an explicit custom background is retained on export", () => {
  assert.equal(exportBackgroundFor({ background: "custom", customBackground: "#123456" }), "#123456");
});

test("built-in solid color choices remain explicit export colors", () => {
  assert.equal(exportBackgroundFor({ background: "white", customBackground: "#123456" }), "#ffffff");
  assert.equal(exportBackgroundFor({ background: "black", customBackground: "#123456" }), "#000000");
});

test("export changes only the background in the successful render payload", () => {
  const payload = {
    netlist: { components: [], nets: [] },
    settings: {
      background: "#0d1117",
      color: "#ffffff",
      component_color: "#123456",
      wire_color: "#654321",
      text_color: "#abcdef",
      show_component_ids: true,
      show_component_values: false,
      optimize: true,
    },
  };

  const exported = exportPayloadFor(payload, { background: "theme", customBackground: "#123456" });

  assert.deepEqual(exported, {
    ...payload,
    settings: { ...payload.settings, background: "transparent" },
  });
  assert.notEqual(exported, payload);
  assert.notEqual(exported.settings, payload.settings);
});
