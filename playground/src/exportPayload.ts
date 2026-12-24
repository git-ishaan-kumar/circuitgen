export type AppearancePreferences = {
  background: "theme" | "transparent" | "white" | "black" | "custom";
  customBackground: string;
  color: string;
  componentColor: string;
  wireColor: string;
  textColor: string;
};

export function previewAppearanceFor(
  appearance: AppearancePreferences,
  theme: "light" | "dark",
) {
  const background = appearance.background === "theme"
    ? (theme === "dark" ? "#111111" : "#ffffff")
    : appearance.background === "custom" ? appearance.customBackground
      : appearance.background === "white" ? "#ffffff"
        : appearance.background === "black" ? "#000000" : "transparent";
  return {
    background,
    color: appearance.color || (theme === "dark" ? "#ffffff" : "#000000"),
    component_color: appearance.componentColor || null,
    wire_color: appearance.wireColor || null,
    text_color: appearance.textColor || null,
  };
}

export function exportBackgroundFor(appearance: AppearancePreferences): string {
  switch (appearance.background) {
    case "theme":
    case "transparent":
      return "transparent";
    case "white":
      return "#ffffff";
    case "black":
      return "#000000";
    case "custom":
      return appearance.customBackground;
  }
}

export function exportPayloadFor<TSettings extends Record<string, unknown>, T extends { settings: TSettings }>(
  payload: T,
  appearance: AppearancePreferences,
) {
  return {
    ...payload,
    settings: {
      ...payload.settings,
      background: exportBackgroundFor(appearance),
      // The site theme is a preview preference. An empty saved base color means
      // use CircuitGen's CLI default for files, independent of that theme.
      color: appearance.color || "#000000",
      component_color: appearance.componentColor || null,
      wire_color: appearance.wireColor || null,
      text_color: appearance.textColor || null,
    },
  };
}


export const downloads = {
  svg: ["SVG", ".svg"], png: ["PNG", ".png"], pdf: ["PDF", ".pdf"],
  json: ["JSON", ".json"], kicad: ["KiCad", ".kicad_sch"], spice: ["SPICE", ".cir"],
} as const;
export type DownloadFormat = keyof typeof downloads;

export function downloadFilename(format: DownloadFormat) {
  return "netlist" + downloads[format][1];
}

export function parseNetlist(text: string): unknown {
  if (text.length > 65536 || new TextEncoder().encode(text).length > 65536)
    throw new Error("Netlist exceeds the 64 KiB limit.");
  const data: unknown = JSON.parse(text);
  if (!data || typeof data !== "object" || Array.isArray(data))
    throw new Error("Expected a JSON netlist object.");

  // JSON.parse validates syntax but silently discards earlier duplicate fields.
  // Walk just the delimiters and quoted tokens, including escaped key names.
  const levels: Set<string>[] = [];
  for (const [token] of text.matchAll(/"(?:[^"\\]|\\.)*"\s*:?|[{}\[\]]/g)) {
    if (token === "{" || token === "[") {
      if (levels.length >= 15) throw new Error("Netlist is nested too deeply.");
      levels.push(new Set());
    } else if (token === "}" || token === "]") levels.pop();
    else if (token.endsWith(":")) {
      const key = JSON.parse(token.slice(0, -1));
      const keys = levels[levels.length - 1];
      if (keys.has(key)) throw new Error("Duplicate JSON field: " + key.slice(0, 60));
      keys.add(key);
    }
  }
  return data;
}

export function downloadPayload(
  format: DownloadFormat, payload: { netlist: unknown; settings: Record<string, unknown> },
  appearance: AppearancePreferences, reference = "", phases: Record<string, string> = {},
) {
  const netlist = payload.netlist;
  if (format === "json" || format === "kicad") return { netlist, format };
  if (format !== "spice") return { ...exportPayloadFor(payload, appearance), format };
  const entries = Object.entries(phases).map(([id, value]) => {
    if (!value.trim() || !Number.isFinite(Number(value))) throw new Error("Enter a phase in degrees for " + id);
    return [id, Number(value)];
  });
  return { netlist, format, spice: { reference_net: reference || null, ac_phase_degrees: Object.fromEntries(entries) } };
}

export function canDownload(renderedSnapshot: string, currentSnapshot: string, pending: boolean, invalid: boolean) {
  return Boolean(renderedSnapshot && renderedSnapshot === currentSnapshot && !pending && !invalid);
}

export async function importNetlist(file: File) {
  if (!/\.json$/i.test(file.name)) throw new Error("Choose a .json netlist file.");
  if (file.size > 65536) throw new Error("The JSON file exceeds 64 KiB.");
  const raw = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
  const pretty = JSON.stringify(parseNetlist(raw), null, 2);
  return new TextEncoder().encode(pretty).length <= 65536 ? pretty : raw;
}
