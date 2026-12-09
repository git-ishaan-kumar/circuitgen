export type ExportAppearance = {
  background: "theme" | "transparent" | "white" | "black" | "custom";
  customBackground: string;
};

export function exportBackgroundFor(appearance: ExportAppearance): string {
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

export function exportPayloadFor<TSettings extends { background: string }, T extends { settings: TSettings }>(
  payload: T,
  appearance: ExportAppearance,
) {
  return {
    ...payload,
    settings: { ...payload.settings, background: exportBackgroundFor(appearance) },
  };
}
