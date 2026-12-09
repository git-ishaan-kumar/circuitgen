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
