import assert from "node:assert/strict";
import test from "node:test";
import { formatShortcut, isMacPlatform, shortcutFor, shortcutLabel, shortcuts } from "../src/shortcuts.ts";

const key = (value, modifiers = {}) => ({ key: value, ctrlKey: false, metaKey: false, shiftKey: false, altKey: false, ...modifiers });

test("modifier shortcuts work with Ctrl and Cmd", () => {
  for (const modifier of ["ctrlKey", "metaKey"]) {
    assert.equal(shortcutFor(key("Enter", { [modifier]: true }), true), "render");
    assert.equal(shortcutFor(key("s", { [modifier]: true, shiftKey: true }), true), "export");
    assert.equal(shortcutFor(key("o", { [modifier]: true }), true), "import");
    assert.equal(shortcutFor(key("f", { [modifier]: true, shiftKey: true }), true), "format");
  }
  assert.equal(shortcutFor(key("Enter", { ctrlKey: true, shiftKey: true }), true), null);
  assert.equal(shortcutFor(key("s", { ctrlKey: true }), true), null);
});

test("view shortcuts ignore text editing and other modifiers", () => {
  assert.equal(shortcutFor(key("+"), false), "zoomIn");
  assert.equal(shortcutFor(key("="), false), "zoomIn");
  assert.equal(shortcutFor(key("-"), false), "zoomOut");
  assert.equal(shortcutFor(key("0"), false), "resetView");
  assert.equal(shortcutFor(key("+"), true), null);
  assert.equal(shortcutFor(key("0"), true), null);
  assert.equal(shortcutFor(key("+", { altKey: true }), false), null);
  assert.equal(shortcutFor(key("Escape"), true), "close");
});

test("shortcut labels use Command symbols on macOS", () => {
  assert.equal(formatShortcut(["Mod", "Shift", "S"], false), "Ctrl + Shift + S");
  assert.equal(formatShortcut(["Mod", "Shift", "S"], true), "⌘⇧S");
  assert.equal(shortcutLabel("render", true), "⌘↩");
  assert.equal(shortcutLabel("zoomIn", false), "+");
  assert.equal(isMacPlatform("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"), true);
  assert.equal(isMacPlatform("Mozilla/5.0 (Windows NT 10.0; Win64; x64)"), false);
  assert.deepEqual(shortcuts.map((item) => item.id), ["render", "export", "import", "format", "zoomIn", "zoomOut", "resetView", "close"]);
});
