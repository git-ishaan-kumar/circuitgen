export type ShortcutId = "render" | "export" | "import" | "format" | "zoomIn" | "zoomOut" | "resetView" | "close";

export type ShortcutKeyEvent = {
  key: string;
  ctrlKey: boolean;
  metaKey: boolean;
  shiftKey: boolean;
  altKey: boolean;
};

export const shortcuts: { id: ShortcutId; label: string; keys: string[] }[] = [
  { id: "render", label: "Render netlist", keys: ["Mod", "Enter"] },
  { id: "export", label: "Open export menu", keys: ["Mod", "Shift", "S"] },
  { id: "import", label: "Import JSON netlist", keys: ["Mod", "O"] },
  { id: "format", label: "Format JSON netlist", keys: ["Mod", "Shift", "F"] },
  { id: "zoomIn", label: "Zoom in", keys: ["+"] },
  { id: "zoomOut", label: "Zoom out", keys: ["-"] },
  { id: "resetView", label: "Reset schematic view", keys: ["0"] },
  { id: "close", label: "Close menu or dialog", keys: ["Esc"] },
];

export function shortcutFor(event: ShortcutKeyEvent, editable: boolean): ShortcutId | null {
  if (event.altKey) return null;
  if (event.key === "Escape") return "close";
  const mod = event.ctrlKey || event.metaKey;
  const key = event.key.toLowerCase();
  if (mod) {
    if (key === "enter" && !event.shiftKey) return "render";
    if (event.shiftKey && key === "s") return "export";
    if (!event.shiftKey && key === "o") return "import";
    if (event.shiftKey && key === "f") return "format";
    return null;
  }
  if (editable) return null;
  if (event.key === "+" || event.key === "=") return "zoomIn";
  if (event.key === "-" || event.key === "_") return "zoomOut";
  if (event.key === "0") return "resetView";
  return null;
}

export function formatShortcut(keys: string[], mac: boolean): string {
  return keys.map((key) => {
    if (key === "Mod") return mac ? "⌘" : "Ctrl";
    if (key === "Shift") return mac ? "⇧" : "Shift";
    if (key === "Enter") return mac ? "↩" : "Enter";
    return key;
  }).join(mac ? "" : " + ");
}

export function shortcutLabel(id: ShortcutId, mac: boolean): string {
  const shortcut = shortcuts.find((item) => item.id === id);
  return shortcut ? formatShortcut(shortcut.keys, mac) : "";
}

export function isMacPlatform(userAgent = typeof navigator === "undefined" ? "" : navigator.userAgent): boolean {
  return /Mac|iPhone|iPad|iPod/i.test(userAgent);
}
