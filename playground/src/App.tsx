import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode, type WheelEvent } from "react";
import Editor, { loader, type OnMount } from "@monaco-editor/react";
import { KeyCode, KeyMod } from "monaco-editor";
import * as monaco from "monaco-editor";
import BomPanel from "./BomPanel";
import { canDownload, downloads, downloadPayload, importNetlist, parseNetlist, previewAppearanceFor, downloadFilename, type DownloadFormat } from "./exportPayload";
import { formatShortcut, isMacPlatform, shortcutFor, shortcutLabel, shortcuts, type ShortcutId } from "./shortcuts";

loader.config({ monaco });

type Example = { id: string; name: string };
type Settings = {
  background: "theme" | "transparent" | "white" | "black" | "custom";
  customBackground: string;
  color: string;
  componentColor: string;
  wireColor: string;
  textColor: string;
  showIds: boolean;
  showValues: boolean;
  optimize: boolean;
};
type RenderPayload = {
  netlist: unknown;
  settings: {
    background: string;
    color: string;
    component_color: string | null;
    wire_color: string | null;
    text_color: string | null;
    show_component_ids: boolean;
    show_component_values: boolean;
    optimize: boolean;
  };
};
type RenderResult = { bom_available?: boolean; netlist_exports?: boolean; svg: string; electrical: { summary?: { errors?: number; warnings?: number; info?: number }; issues?: unknown[] } | null; engine_version: string; duration_ms: number };
type ApiError = { code: string; message: string; diagnostics?: { message: string; line?: number; column?: number; path?: string }[] };
type IconName = "github" | "moon" | "sun" | "examples" | "upload" | "sliders" | "format" | "play" | "copy" | "download" | "zoomIn" | "zoomOut" | "hand" | "reset" | "file" | "close" | "chevron" | "keyboard" | "panelClose" | "panelOpen";

const examples: Example[] = [
  { id: "led", name: "LED Indicator" },
  { id: "voltage_divider", name: "Voltage Divider" },
  { id: "rc_low_pass", name: "RC Low-Pass Filter" },
  { id: "bridge_rectifier", name: "Full-Wave Bridge Rectifier" },
  { id: "transistor_switch", name: "Transistor Switch" },
  { id: "wheatstone", name: "Wheatstone Bridge" },
  { id: "noninverting_opamp", name: "Non-Inverting Amplifier" },
  { id: "ne555", name: "NE555 Astable Oscillator" },
  { id: "controller", name: "Arduino Uno Controller" },
  { id: "erc_issues", name: "Electrical Rule Checks" },
];

const initialSettings: Settings = {
  background: "theme", customBackground: "#ffffff", color: "",
  componentColor: "", wireColor: "", textColor: "", showIds: true, showValues: true, optimize: false,
};

const settingsStorageKey = "circuitgen-playground-settings-v1";
const workspaceStorageKey = "circuitgen-playground-workspace-v1";

function loadWorkspace() {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(workspaceStorageKey) ?? "null");
    if (!value || typeof value !== "object") return null;
    const saved = value as { source?: unknown; activeExample?: unknown; split?: unknown };
    return {
      source: typeof saved.source === "string" ? saved.source : null,
      activeExample: typeof saved.activeExample === "string" && examples.some((item) => item.id === saved.activeExample) ? saved.activeExample : "led",
      split: typeof saved.split === "number" && saved.split >= 25 && saved.split <= 75 ? saved.split : 50,
    };
  } catch { return null; }
}

function errorFromResponse(value: unknown, fallback: string): ApiError {
  if (value && typeof value === "object" && "error" in value) {
    const error = (value as { error?: unknown }).error;
    if (error && typeof error === "object" && "message" in error) {
      const item = error as ApiError;
      if (typeof item.message === "string") return {
        code: typeof item.code === "string" ? item.code : "request_failed",
        message: item.message,
        diagnostics: Array.isArray(item.diagnostics) ? item.diagnostics.filter((entry) => entry && typeof entry.message === "string") : [],
      };
    }
  }
  return { code: "request_failed", message: fallback };
}

function loadSettings(): Settings {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(settingsStorageKey) ?? localStorage.getItem("circuitgen-playground-settings") ?? "null");
    if (!stored || typeof stored !== "object") return initialSettings;
    const values = stored as Partial<Settings>;
    const hex = (value: unknown): value is string => typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value);
    return {
      ...initialSettings,
      ...values,
      background: ["theme", "transparent", "white", "black", "custom"].includes(values.background ?? "") ? values.background! : "theme",
      customBackground: hex(values.customBackground) ? values.customBackground : initialSettings.customBackground,
      color: values.color === "" || hex(values.color) ? values.color : "",
      componentColor: values.componentColor === "" || hex(values.componentColor) ? values.componentColor : "",
      wireColor: values.wireColor === "" || hex(values.wireColor) ? values.wireColor : "",
      textColor: values.textColor === "" || hex(values.textColor) ? values.textColor : "",
      showIds: typeof values.showIds === "boolean" ? values.showIds : initialSettings.showIds,
      showValues: typeof values.showValues === "boolean" ? values.showValues : initialSettings.showValues,
      optimize: typeof values.optimize === "boolean" ? values.optimize : initialSettings.optimize,
    };
  } catch {
    return initialSettings;
  }
}

function contrastRatio(first: string, second: string) {
  const luminance = (color: string) => {
    const channels = color.slice(1).match(/.{2}/g)?.map((channel) => parseInt(channel, 16) / 255) ?? [0, 0, 0];
    const linear = channels.map((channel) => channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4);
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
  };
  const a = luminance(first), b = luminance(second);
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

monaco.editor.defineTheme("github-light", {
  base: "vs", inherit: true,
  rules: [
    { token: "comment", foreground: "6E7781" },
    { token: "string.key.json", foreground: "0550AE" },
    { token: "string.value.json", foreground: "0A3069" },
    { token: "number", foreground: "0550AE" },
    { token: "keyword.json", foreground: "CF222E" },
    { token: "delimiter.bracket", foreground: "57606A" },
  ],
  colors: {
    "editor.background": "#FFFFFF", "editor.foreground": "#1F2328",
    "editorLineNumber.foreground": "#8C959F", "editorLineNumber.activeForeground": "#1F2328",
    "editor.selectionBackground": "#B6E3FF", "editor.inactiveSelectionBackground": "#DDF4FF",
    "editor.lineHighlightBackground": "#F6F8FA", "editorIndentGuide.background1": "#D8DEE4",
    "editorIndentGuide.activeBackground1": "#8C959F", "editorWhitespace.foreground": "#D8DEE4",
    "editorCursor.foreground": "#0969DA", "editorOverviewRuler.border": "#FFFFFF",
    "scrollbarSlider.background": "#8C959F33", "scrollbarSlider.hoverBackground": "#8C959F66",
  },
});
monaco.editor.defineTheme("github-dark", {
  base: "vs-dark", inherit: true,
  rules: [
    { token: "comment", foreground: "8B949E" },
    { token: "string.key.json", foreground: "7EE787" },
    { token: "string.value.json", foreground: "A5D6FF" },
    { token: "number", foreground: "79C0FF" },
    { token: "keyword.json", foreground: "FF7B72" },
    { token: "delimiter.bracket", foreground: "E6EDF3" },
  ],
  colors: {
    "editor.background": "#0D1117", "editor.foreground": "#E6EDF3",
    "editorLineNumber.foreground": "#6E7681", "editorLineNumber.activeForeground": "#E6EDF3",
    "editor.selectionBackground": "#264F78", "editor.inactiveSelectionBackground": "#1F3A5F",
    "editor.lineHighlightBackground": "#161B22", "editorIndentGuide.background1": "#30363D",
    "editorIndentGuide.activeBackground1": "#6E7681", "editorWhitespace.foreground": "#30363D",
    "editorCursor.foreground": "#58A6FF", "editorOverviewRuler.border": "#0D1117",
    "scrollbarSlider.background": "#6E768133", "scrollbarSlider.hoverBackground": "#6E768166",
  },
});

function Icon({ name, size = 16 }: { name: IconName; size?: number }) {
  const common = { fill: "none", stroke: "currentColor", strokeWidth: 1.7, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  const paths: Record<IconName, ReactNode> = {
    panelClose: <><rect {...common} x="3" y="3" width="18" height="18" rx="2" /><path {...common} d="M9 3v18m7-12-3 3 3 3" /></>,
    panelOpen: <><rect {...common} x="3" y="3" width="18" height="18" rx="2" /><path {...common} d="M9 3v18m4-12 3 3-3 3" /></>,
    github: <path fill="currentColor" stroke="none" d="M12 .8a11.2 11.2 0 0 0-3.54 21.83c.56.1.77-.24.77-.54v-2.1c-3.14.68-3.8-1.33-3.8-1.33-.5-1.3-1.22-1.65-1.22-1.65-1.03-.7.08-.69.08-.69 1.13.08 1.72 1.16 1.72 1.16 1.01 1.72 2.65 1.23 3.3.94.1-.73.4-1.23.72-1.51-2.5-.29-5.13-1.25-5.13-5.57 0-1.23.44-2.23 1.16-3.02-.12-.29-.5-1.43.11-2.98 0 0 .95-.3 3.08 1.15a10.7 10.7 0 0 1 5.61 0c2.14-1.45 3.08-1.15 3.08-1.15.62 1.55.23 2.69.12 2.98.72.79 1.15 1.79 1.15 3.02 0 4.33-2.64 5.28-5.16 5.56.4.34.76 1.02.76 2.06v3.05c0 .3.2.65.78.54A11.2 11.2 0 0 0 12 .8Z" />,
    moon: <path {...common} d="M20.5 14.2A8.8 8.8 0 0 1 9.8 3.5 8.9 8.9 0 1 0 20.5 14.2Z" />,
    sun: <><circle {...common} cx="12" cy="12" r="4" /><path {...common} d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m13.3 13.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m13.3-13.3 1.42-1.42" /></>,
    examples: <><rect {...common} x="3" y="4" width="8" height="7" rx="1" /><rect {...common} x="13" y="4" width="8" height="7" rx="1" /><rect {...common} x="3" y="13" width="8" height="7" rx="1" /><rect {...common} x="13" y="13" width="8" height="7" rx="1" /></>,
    upload: <><path {...common} d="M12 16V4m-4 4 4-4 4 4" /><path {...common} d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4" /></>,
    format: <><path {...common} d="m8 7-4 5 4 5m8-10 4 5-4 5m-2-13-4 16" /></>,
    sliders: <><line {...common} x1="21" y1="4" x2="14" y2="4"/><line {...common} x1="10" y1="4" x2="3" y2="4"/><line {...common} x1="21" y1="12" x2="12" y2="12"/><line {...common} x1="8" y1="12" x2="3" y2="12"/><line {...common} x1="21" y1="20" x2="16" y2="20"/><line {...common} x1="12" y1="20" x2="3" y2="20"/><circle {...common} cx="12" cy="4" r="2"/><circle {...common} cx="10" cy="12" r="2"/><circle {...common} cx="14" cy="20" r="2"/></>,
    play: <path fill="currentColor" stroke="none" d="M7 4.8a1 1 0 0 1 1.5-.86l10.2 7.2a1 1 0 0 1 0 1.72l-10.2 7.2A1 1 0 0 1 7 19.2Z" />,
    copy: <><rect {...common} x="8" y="8" width="12" height="12" rx="2" /><path {...common} d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3" /></>,
    download: <><path {...common} d="M12 4v12m-4-4 4 4 4-4" /><path {...common} d="M4 18v2h16v-2" /></>,
    zoomIn: <><circle {...common} cx="10.8" cy="10.8" r="6.8" /><path {...common} d="m16 16 4.5 4.5M10.8 7.8v6m-3-3h6" /></>,
    zoomOut: <><circle {...common} cx="10.8" cy="10.8" r="6.8" /><path {...common} d="m16 16 4.5 4.5m-12.7-5.7h6" /></>,
    reset: <><path {...common} d="M3 12a9 9 0 1 0 2.6-6.4L3 8"/><path {...common} d="M3 3v5h5"/></>,
    hand: <><path {...common} d="M8 12V5a1.5 1.5 0 0 1 3 0v6-8a1.5 1.5 0 0 1 3 0v8-6a1.5 1.5 0 0 1 3 0v7-4a1.5 1.5 0 0 1 3 0v6c0 5-2.5 8-7 8h-1c-2 0-3.3-.8-4.4-2.2L4.3 15a1.7 1.7 0 0 1 2.5-2.3L8 14" /></>,
    file: <><path {...common} d="M6 3h8l4 4v14H6zM14 3v5h5"/><path {...common} d="M9 13h6m-6 3h6"/></>,
    close: <path {...common} d="m6 6 12 12M18 6 6 18" />,
    chevron: <path {...common} d="m6 9 6 6 6-6" />,
    keyboard: <><rect {...common} x="2.5" y="5.5" width="19" height="13" rx="2" /><path {...common} d="M6 9h.01M10 9h.01M14 9h.01M18 9h.01M6 12.5h.01M18 12.5h.01M8 16h8" /></>,
  };
  return <svg className="icon" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">{paths[name]}</svg>;
}

export default function App() {
  const [theme, setTheme] = useState<"light" | "dark">(() => document.documentElement.dataset.theme === "light" ? "light" : "dark");
  const [savedWorkspace] = useState(loadWorkspace);
  const [activeExample, setActiveExample] = useState(savedWorkspace?.activeExample ?? "led");
  const [source, setSource] = useState(savedWorkspace?.source ?? "");
  const [original, setOriginal] = useState("");
  const [settings, setSettings] = useState<Settings>(loadSettings);
  const [settingsDraft, setSettingsDraft] = useState<Settings>(loadSettings);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [electricalOpen, setElectricalOpen] = useState(false);
  const [examplesOpen, setExamplesOpen] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [bomSelection, setBomSelection] = useState<{ snapshot: RenderResult; format: "csv" | "json" } | null>(null);
  const [importing, setImporting] = useState(false);
  const [exportNotice, setExportNotice] = useState("");
  const [spiceOpen, setSpiceOpen] = useState(false);
  const [reference, setReference] = useState("");
  const [phases, setPhases] = useState<Record<string, string>>({});
  const [downloadsOpen, setDownloadsOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const mac = isMacPlatform();
  const [editorHidden, setEditorHidden] = useState(false);
  const [mobileTab, setMobileTab] = useState<"editor" | "preview">("editor");
  const [split, setSplit] = useState(savedWorkspace?.split ?? 50);
  const [zoom, setZoom] = useState(100);
  const [fitScale, setFitScale] = useState(1);
  const [panEnabled, setPanEnabled] = useState(true);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [message, setMessage] = useState("");
  const [parseError, setParseError] = useState("");
  const [renderError, setRenderError] = useState<ApiError | null>(null);
  const [rendered, setRendered] = useState<RenderResult | null>(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [renderedSnapshot, setRenderedSnapshot] = useState("");
  const [rendering, setRendering] = useState(false);
  const [initialized, setInitialized] = useState(false);
  const editorRef = useRef<Parameters<OnMount>[0] | null>(null);
  const dragRef = useRef(false);
  const panDragRef = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);
  const spiceDialog = useRef<HTMLDialogElement>(null);
  const exportController = useRef<AbortController | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const canvasRef = useRef<HTMLDivElement>(null);
  const imageRef = useRef<HTMLImageElement>(null);
  const fittedExampleRef = useRef("");
  const messageTimer = useRef<number | undefined>(undefined);
  const sourceRef = useRef(source);
  const settingsRef = useRef(settings);
  const themeRef = useRef(theme);
  const requestIdRef = useRef(0);
  const requestControllerRef = useRef<AbortController | null>(null);
  const successfulPayloadRef = useRef<RenderPayload | null>(null);
  const successfulSnapshotRef = useRef("");
  const fitNextResultRef = useRef(true);
  const shortcutActionsRef = useRef<Partial<Record<ShortcutId, () => void>>>({});
  const selected = examples.find((example) => example.id === activeExample) ?? examples[0];
  const dirty = source !== original;

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("circuitgen-playground-theme", theme); } catch { /* storage may be disabled */ }
  }, [theme]);

  useEffect(() => {
    try { localStorage.setItem(settingsStorageKey, JSON.stringify(settings)); } catch { /* storage may be disabled */ }
  }, [settings]);

  useEffect(() => {
    try { localStorage.setItem(workspaceStorageKey, JSON.stringify({ source, activeExample, split })); } catch { /* storage may be disabled */ }
  }, [source, activeExample, split]);

  useEffect(() => {
    if (!rendered?.svg) { setPreviewUrl(""); return; }
    const url = URL.createObjectURL(new Blob([rendered.svg], { type: "image/svg+xml" }));
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [rendered?.svg]);

  const notify = (text: string) => {
    setMessage(text);
    window.clearTimeout(messageTimer.current);
    messageTimer.current = window.setTimeout(() => setMessage(""), 2200);
  };

  const fitPreview = () => {
    const canvas = canvasRef.current;
    const image = imageRef.current;
    if (!canvas || !image) return;
    const bounds = canvas.getBoundingClientRect();
    const naturalWidth = image.naturalWidth;
    const naturalHeight = image.naturalHeight;
    if (!naturalWidth || !naturalHeight) return;
    setFitScale(Math.max(0.01, Math.min((bounds.width - 40) / naturalWidth, (bounds.height - 40) / naturalHeight, 1)));
    setZoom(100); setPan({ x: 0, y: 0 });
  };

  const onPreviewImageLoad = () => {
    if (!fitNextResultRef.current || fittedExampleRef.current === renderedSnapshot) return;
    fitNextResultRef.current = false;
    fittedExampleRef.current = renderedSnapshot;
    fitPreview();
  };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const observer = new ResizeObserver(() => { if (imageRef.current?.naturalWidth) fitPreview(); });
    observer.observe(canvas);
    return () => observer.disconnect();
  }, []);

  const payloadFor = (text: string, appearance: Settings, selectedTheme: "light" | "dark"): RenderPayload => {
    const netlist = parseNetlist(text);
    return { netlist, settings: {
      ...previewAppearanceFor(appearance, selectedTheme),
      show_component_ids: appearance.showIds,
      show_component_values: appearance.showValues,
      optimize: appearance.optimize,
    } };
  };

  const snapshotKey = (payload: RenderPayload) => JSON.stringify(payload);
  const currentSnapshot = useMemo(() => {
    try { return snapshotKey(payloadFor(source, settings, theme)); }
    catch { return ""; }
  }, [source, settings, theme]);

  useEffect(() => {
    const dialog = spiceDialog.current;
    if (spiceOpen) dialog?.showModal();
    return () => dialog?.close();
  }, [spiceOpen]);

  const renderNetlist = async (text = sourceRef.current, appearance = settingsRef.current, selectedTheme = themeRef.current) => {
    let payload: RenderPayload;
    try { payload = payloadFor(text, appearance, selectedTheme); }
    catch (error) {
      const messageText = error instanceof Error ? error.message : "Invalid JSON";
      setParseError(messageText); setRenderError({ code: "invalid_json", message: messageText });
      return;
    }
    exportController.current?.abort();
    setParseError(""); setRenderError(null); setExportNotice(""); setRendering(true);
    requestControllerRef.current?.abort();
    const controller = new AbortController();
    requestControllerRef.current = controller;
    const requestId = ++requestIdRef.current;
    const submittedSnapshot = snapshotKey(payload);
    const timeout = window.setTimeout(() => controller.abort(), 32_000);
    try {
      const response = await fetch("/api/render", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload), signal: controller.signal,
      });
      const body: unknown = await response.json().catch(() => null);
      if (!response.ok) throw errorFromResponse(body, `Render failed (${response.status}).`);
      if (!body || typeof body !== "object" || typeof (body as RenderResult).svg !== "string") throw new Error("The render service returned an invalid response.");
      if (requestId !== requestIdRef.current || submittedSnapshot !== snapshotKey(payloadFor(sourceRef.current, settingsRef.current, themeRef.current))) return;
      const result = body as RenderResult;
      setRendered(result); setRenderedSnapshot(submittedSnapshot); setRenderError(null);
      successfulPayloadRef.current = payload; successfulSnapshotRef.current = submittedSnapshot;
      const warnings = result.electrical?.summary?.warnings ?? 0;
      notify(warnings ? `Rendered with ${warnings} ${warnings === 1 ? "warning" : "warnings"}` : `Rendered in ${result.duration_ms} ms`);
    } catch (error) {
      if (requestId !== requestIdRef.current) return;
      if (controller.signal.aborted) {
        setRenderError({ code: "render_timeout", message: "The render request timed out. Try a smaller circuit or render again." });
        return;
      }
      const failure = error && typeof error === "object" && "code" in error
        ? error as ApiError
        : { code: "network_error", message: "Could not reach the render service. Check that the playground API is running, then retry." };
      setRenderError(failure);
    } finally {
      window.clearTimeout(timeout);
      if (requestId === requestIdRef.current) setRendering(false);
    }
  };

  useEffect(() => {
    let cancelled = false;
    const initialize = async () => {
      try {
        let text = savedWorkspace?.source;
        if (text === null || text === undefined) {
          const response = await fetch(`${import.meta.env.BASE_URL}examples/${activeExample}.json`);
          if (!response.ok) throw new Error("Could not load example");
          text = JSON.stringify(await response.json(), null, 2);
        }
        if (cancelled) return;
        sourceRef.current = text; setSource(text); setOriginal(text); setInitialized(true);
        try { parseNetlist(text); setParseError(""); } catch (error) { setParseError(error instanceof Error ? error.message : "Invalid JSON"); }
      } catch {
        if (!cancelled) { setInitialized(true); setRenderError({ code: "example_unavailable", message: "Could not load the starter netlist. Use Import or paste valid JSON to continue." }); }
      }
    };
    void initialize();
    return () => { cancelled = true; exportController.current?.abort(); requestIdRef.current += 1; requestControllerRef.current?.abort(); };
  // Startup is intentionally a one-time restore/load operation.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (initialized && source && !parseError) void renderNetlist(source, settings, theme);
  // Initial render only; edits require an explicit Render action.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialized]);

  useEffect(() => {
    const onMove = (event: PointerEvent) => {
      if (panDragRef.current) {
        const start = panDragRef.current;
        setPan({ x: start.panX + event.clientX - start.x, y: start.panY + event.clientY - start.y });
        return;
      }
      if (!dragRef.current) return;
      const workspace = document.querySelector<HTMLElement>(".workspace");
      if (!workspace) return;
      const bounds = workspace.getBoundingClientRect();
      setSplit(Math.min(75, Math.max(25, ((event.clientX - bounds.left) / bounds.width) * 100)));
    };
    const onUp = () => { dragRef.current = false; panDragRef.current = null; document.body.classList.remove("dragging", "panning"); };
    const onOutside = (event: PointerEvent) => {
      const target = event.target as Element;
      if (!target.closest(".examples-control")) setExamplesOpen(false);
      if (!target.closest(".download-anchor, .spice-modal")) setDownloadsOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as Element | null;
      const inMonaco = Boolean(target?.closest?.(".monaco-editor"));
      const editable = Boolean(target?.closest?.("input, textarea, select, [contenteditable='true']"));
      const id = shortcutFor(event, editable);
      if (!id) return;
      if (id === "close") {
        if (document.querySelector("dialog[open]")) return;
        if (!document.querySelector(".modal-backdrop, .examples-popover, .download-menu, .electrical-details")) return;
        event.preventDefault();
        shortcutActionsRef.current.close?.();
        return;
      }
      if (inMonaco && (id === "render" || id === "format" || id === "export" || id === "import")) return;
      event.preventDefault();
      shortcutActionsRef.current[id]?.();
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    document.addEventListener("pointerdown", onOutside);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("pointermove", onMove); window.removeEventListener("pointerup", onUp);
      document.removeEventListener("pointerdown", onOutside); window.removeEventListener("keydown", onKey);
    };
  }, []);

  const setText = (value: string | undefined) => {
    exportController.current?.abort();
    setSpiceOpen(false); setReference(""); setPhases({}); setExportNotice("");
    const next = value ?? "";
    requestIdRef.current += 1;
    requestControllerRef.current?.abort();
    setRendering(false);
    sourceRef.current = next;
    setSource(next);
    setRenderError(null);
    try { parseNetlist(next); setParseError(""); }
    catch (error) { setParseError(error instanceof Error ? error.message : "Invalid JSON"); }
  };

  const chooseExample = (id: string) => {
    if (id === activeExample) { setExamplesOpen(false); return; }
    if (dirty && !window.confirm("Discard your edits and open this example?")) return;
    if (importing) return;
    const revision = ++requestIdRef.current;
    requestControllerRef.current?.abort();
    setRendering(false); setImporting(true);
    setExamplesOpen(false); setMobileTab("editor");
    void fetch(`${import.meta.env.BASE_URL}examples/${id}.json`).then(async (response) => {
      if (!response.ok) throw new Error("Could not load example");
      const text = JSON.stringify(await response.json(), null, 2);
      if (revision !== requestIdRef.current) return;
      setActiveExample(id); setText(text); setOriginal(text); setRenderError(null); setParseError("");
      setElectricalOpen(false);
      fitNextResultRef.current = true;
      void renderNetlist(text, settingsRef.current, themeRef.current);
    }).catch(() => notify("Example unavailable")).finally(() => setImporting(false));
  };

  const formatJson = () => {
    try { const formatted = JSON.stringify(parseNetlist(sourceRef.current), null, 2); editorRef.current?.setValue(formatted); setText(formatted); }
    catch { notify("Fix JSON syntax before formatting"); }
  };

  const copyJson = async () => {
    try { await navigator.clipboard.writeText(source); notify("JSON copied"); }
    catch { notify("Clipboard access is unavailable"); }
  };

  const importJson = async (file?: File) => {
    if (!file) return;
    if (dirty && !window.confirm("Replace the current netlist with this file?")) {
      if (fileRef.current) fileRef.current.value = "";
      return;
    }
    const revision = ++requestIdRef.current;
    requestControllerRef.current?.abort();
    setRendering(false); setImporting(true);
    try {
      const text = await importNetlist(file);
      if (revision !== requestIdRef.current) return;
      setText(text); setOriginal(""); notify("JSON imported"); setMobileTab("editor");
    } catch (error) {
      notify(error instanceof Error ? error.message : "Choose a UTF-8 JSON file.");
    } finally {
      setImporting(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const download = async (format: DownloadFormat) => {
    const renderedPayload = successfulPayloadRef.current;
    if (!renderedPayload || !schematicAvailable || exportController.current) return;
    const revision = requestIdRef.current;
    const current = () => revision === requestIdRef.current && successfulSnapshotRef.current === currentSnapshot;
    const controller = new AbortController();
    exportController.current = controller;
    const timeout = window.setTimeout(() => controller.abort(), 32000);
    setExporting(true); setExportNotice("");
    try {
      const payload = downloadPayload(format, renderedPayload, settingsRef.current, reference, phases);
      // Keep the existing JSON download working during the hosted package transition.
      const response = format === "json" && !rendered?.netlist_exports
        ? new Response(source, { headers: { "Content-Type": "application/json" } })
        : await fetch("/api/export", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload), signal: controller.signal,
        });
      if (!response.ok) {
        const error = errorFromResponse(await response.json().catch(() => null), "Export failed.");
        throw new Error([error.message, ...(error.diagnostics ?? []).map(item => item.message)].join(" "));
      }
      const blob = await response.blob();
      if (!current()) return;
      const [label] = downloads[format];
      const warnings = response.headers.get("X-CircuitGen-Warnings");
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url; link.download = downloadFilename(format); link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      notify(label + " downloaded");
      setSpiceOpen(false);
      if (warnings) setExportNotice(JSON.parse(warnings).join(" "));
      else setDownloadsOpen(false);
    } catch (error) {
      if (current()) setExportNotice(controller.signal.aborted ? "Export timed out. Try a smaller circuit."
        : error instanceof Error ? error.message : "Export failed.");
    } finally {
      window.clearTimeout(timeout);
      exportController.current = null;
      setExporting(false);
    }
  };

  const copyRenderError = async () => {
    const activeError = renderError ?? (parseError ? { code: "invalid_json", message: parseError } : null);
    if (!activeError) return;
    const text = [activeError.message, ...(activeError.diagnostics ?? []).map((item) => item.message)].join("\n");
    try { await navigator.clipboard.writeText(text); notify("Error copied"); }
    catch { notify("Clipboard access is unavailable"); }
  };

  const zoomAt = (nextZoom: number, clientX?: number, clientY?: number) => {
    const bounded = Math.max(10, Math.min(500, nextZoom));
    const rect = canvasRef.current?.getBoundingClientRect();
    if (!rect) { setZoom(bounded); return; }
    const px = (clientX ?? rect.left + rect.width / 2) - rect.left - rect.width / 2;
    const py = (clientY ?? rect.top + rect.height / 2) - rect.top - rect.height / 2;
    const ratio = bounded / zoom;
    setPan({ x: px - (px - pan.x) * ratio, y: py - (py - pan.y) * ratio });
    setZoom(bounded);
  };

  const onWheel = (event: WheelEvent<HTMLDivElement>) => {
    event.preventDefault();
    const delta = Math.abs(event.deltaX) > Math.abs(event.deltaY) ? event.deltaX : event.deltaY;
    zoomAt(zoom * Math.exp(-delta * 0.002), event.clientX, event.clientY);
  };

  const onEditorMount: OnMount = (editor) => {
    editorRef.current = editor;
    editor.addCommand(KeyMod.CtrlCmd | KeyMod.Shift | KeyCode.KeyF, () => shortcutActionsRef.current.format?.());
    editor.addCommand(KeyMod.CtrlCmd | KeyCode.Enter, () => shortcutActionsRef.current.render?.());
    editor.addCommand(KeyMod.CtrlCmd | KeyMod.Shift | KeyCode.KeyS, () => shortcutActionsRef.current.export?.());
    editor.addCommand(KeyMod.CtrlCmd | KeyCode.KeyO, () => shortcutActionsRef.current.import?.());
  };

  const updateDraft = <K extends keyof Settings>(key: K, value: Settings[K]) => setSettingsDraft((previous) => ({ ...previous, [key]: value }));
  const applySettings = () => {
    settingsRef.current = settingsDraft;
    setSettings(settingsDraft); setSettingsOpen(false);
    void renderNetlist(sourceRef.current, settingsDraft, themeRef.current);
  };
  const isHex = (value: string) => /^#[0-9a-f]{6}$/i.test(value);
  const settingsValid = (!settingsDraft.color || isHex(settingsDraft.color))
    && [settingsDraft.componentColor, settingsDraft.wireColor, settingsDraft.textColor].every((color) => !color || isHex(color))
    && (settingsDraft.background !== "custom" || isHex(settingsDraft.customBackground));

  shortcutActionsRef.current = {
    render: () => { if (!rendering && !importing && initialized) void renderNetlist(); },
    export: () => setDownloadsOpen(true),
    import: () => { if (!importing) fileRef.current?.click(); },
    format: formatJson,
    zoomIn: () => zoomAt(zoom + Math.max(5, zoom * .12)),
    zoomOut: () => zoomAt(zoom - Math.max(5, zoom * .12)),
    resetView: fitPreview,
    close: () => {
      setSettingsOpen(false); setExamplesOpen(false); setDownloadsOpen(false);
      setShortcutsOpen(false); setElectricalOpen(false); setBomSelection(null);
    },
  };

  const editorClass = `editor-panel ${mobileTab === "preview" ? "mobile-hidden" : ""}`;
  const previewClass = `preview-panel ${mobileTab === "editor" ? "mobile-hidden" : ""}`;
  const automaticInk = theme === "dark" ? "#ffffff" : "#000000";
  const schematicAvailable = canDownload(renderedSnapshot, currentSnapshot,
    rendering || exporting || importing, Boolean(renderError || parseError));
  const circuit = successfulPayloadRef.current?.netlist as {
    components: { id: string; type: string }[]; nets: { name: string }[];
  } | undefined;
  const downloadItem = (format: DownloadFormat) => {
    const [label, suffix] = downloads[format];
    return <button key={format} role="menuitem" disabled={!schematicAvailable} onClick={() => {
      if (format === "spice") {
        setExportNotice("");
        setPhases(Object.fromEntries((circuit?.components ?? []).filter(c => c.type === "ac_source").map(c => [c.id, ""])));
        setSpiceOpen(true);
      } else void download(format);
    }}><Icon name="file" size={14} />{label}<span>{suffix}</span></button>;
  };
  const outputStale = Boolean(rendered && renderedSnapshot !== currentSnapshot);
  const errors = rendered?.electrical?.summary?.errors ?? 0;
  const warnings = rendered?.electrical?.summary?.warnings ?? 0;
  const canvasBackground = settings.background === "custom" ? settings.customBackground
    : settings.background === "white" ? "#ffffff"
      : settings.background === "black" ? "#000000"
        : theme === "dark" ? "#111111" : "#ffffff";
  const warningBackground = settingsDraft.background === "custom" ? settingsDraft.customBackground
    : settingsDraft.background === "white" ? "#ffffff"
      : settingsDraft.background === "black" ? "#000000"
        : theme === "dark" ? "#111111" : "#ffffff";
  const warningBase = settingsDraft.color || automaticInk;
  const contrastWarning = [settingsDraft.componentColor || warningBase, settingsDraft.wireColor || warningBase, settingsDraft.textColor || warningBase]
    .some((foreground) => isHex(foreground) && isHex(warningBackground) && contrastRatio(foreground, warningBackground) < 4.5);

  return (
    <main className={`app ${theme}`}>
      <header className="navbar">
        <div className="brand">
          <img className="brand-mark" src={`${import.meta.env.BASE_URL}circuitgen-mark-${theme}.svg`} alt="" />
          <span>CircuitGen Playground</span>
        </div>
        <nav className="nav-links" aria-label="Main navigation">
          <a className="download-app-link" href="https://ishaan-kumar0.github.io/circuitgen/download">
            <Icon name="download" size={15} />
            <span>Download CircuitGen</span>
          </a>
          <a href="https://ishaan-kumar0.github.io/circuitgen/">Docs</a>
          <a className="github-link" href="https://github.com/ishaan-kumar0/circuitgen" aria-label="CircuitGen on GitHub" title="GitHub"><Icon name="github" size={23} /></a>
          <button className="icon-button" title="Keyboard shortcuts" aria-label="Keyboard shortcuts" onClick={() => setShortcutsOpen(true)}><Icon name="keyboard" size={20} /></button>
          <button className="icon-button" title={`Switch to ${theme === "light" ? "dark" : "light"} theme`} aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`} onClick={() => { const next = theme === "light" ? "dark" : "light"; themeRef.current = next; setTheme(next); if (sourceRef.current) void renderNetlist(sourceRef.current, settingsRef.current, next); }}>
            <Icon name={theme === "light" ? "moon" : "sun"} size={22} />
          </button>
        </nav>
      </header>

      <div className="toolbar">
        <div className="toolbar-left-actions">
        <div className="examples-control">
          <button className={`toolbar-button examples-button ${examplesOpen ? "active" : ""}`} aria-haspopup="dialog" aria-expanded={examplesOpen} onClick={() => setExamplesOpen(!examplesOpen)}>
            <Icon name="examples" /><span>Examples</span><Icon name="chevron" size={13} />
          </button>
          {examplesOpen && <div className="examples-popover" role="dialog" aria-label="Examples">
            <div className="example-grid">
              {examples.map((example) => <button key={example.id} className={`example-option ${activeExample === example.id ? "selected" : ""}`} onClick={() => chooseExample(example.id)}>
                <span className="example-thumbnail"><img src={`${import.meta.env.BASE_URL}schematics/${example.id}.svg`} alt="" /></span>
                <span>{example.name}</span>
              </button>)}
            </div>
          </div>}
        </div>
          <button className="toolbar-button" disabled={importing} title={`Import JSON file (${shortcutLabel("import", mac)})`} aria-label="Import JSON file" onClick={() => fileRef.current?.click()}><Icon name="upload" /><span>Import</span></button>
          <input ref={fileRef} type="file" accept="application/json,.json" hidden onChange={(event) => void importJson(event.target.files?.[0])} />
        </div>
        <div className="toolbar-actions">
          <button className="toolbar-button customization-button" title="Customization" onClick={() => { setSettingsDraft(settings); setSettingsOpen(true); }}><Icon name="sliders" /><span>Customization</span></button>
          <div className="download-anchor">
            <button className="download-button" title={`Export (${shortcutLabel("export", mac)})`} aria-haspopup="menu" aria-expanded={downloadsOpen} onClick={() => setDownloadsOpen(!downloadsOpen)}><Icon name="download" size={15} /><span>Download</span><Icon name="chevron" size={12} /></button>
            {downloadsOpen && <div className="download-menu" role="menu">
              <span className="download-menu-label">Schematic</span>
              {downloadItem("svg")}{downloadItem("png")}{downloadItem("pdf")}
              {rendered?.netlist_exports && downloadItem("kicad")}
              <div className="menu-divider" />
              <span className="download-menu-label">Netlist</span>
              {downloadItem("json")}
              {rendered?.netlist_exports && downloadItem("spice")}
              {rendered?.bom_available && <>
                <div className="menu-divider" />
                <span className="download-menu-label">Bill of materials (BOM)</span>
                {(["csv", "json"] as const).map(format => <button key={format} role="menuitem"
                  disabled={!schematicAvailable} onClick={() => {
                    setDownloadsOpen(false);
                    setBomSelection({ snapshot: rendered, format });
                  }}><Icon name="file" size={14} />{format.toUpperCase()}<span>.{format}</span></button>)}
              </>}
              {exporting ? <p role="status">Preparing download...</p>
                : !schematicAvailable ? <p>Render a valid netlist to enable downloads.</p>
                : exportNotice && !spiceOpen && <p role="alert">{exportNotice}</p>}
            </div>}
          </div>
          <button className="render-button" title={`Render circuit (${shortcutLabel("render", mac)})`} onClick={() => void renderNetlist()} disabled={rendering || importing || !initialized}><Icon name="play" size={13} /><span>{rendering ? "Rendering…" : "Render"}</span></button>
        </div>
      </div>

      <div className="mobile-tabs" hidden={editorHidden} role="tablist" aria-label="Workspace panels">
        <button role="tab" aria-selected={mobileTab === "editor"} onClick={() => setMobileTab("editor")}>JSON Editor</button>
        <button role="tab" aria-selected={mobileTab === "preview"} onClick={() => setMobileTab("preview")}>Schematic Preview</button>
      </div>

      <section className={`workspace${editorHidden ? " editor-hidden" : ""}`} style={{ "--split": `${split}%` } as CSSProperties}>
        <section className={editorClass} id="netlist-editor-panel" aria-label="JSON editor panel">
          <header className="panel-header">
            <div className="panel-title"><span>Netlist</span>{(dirty || outputStale) && <span className="dirty-indicator" title="Unrendered changes" />}</div>
            <div className="editor-header-actions">
              <button className="panel-action" title={`Format JSON (${shortcutLabel("format", mac)})`} onClick={formatJson}><Icon name="format" /><span>Format</span></button>
              <button className="panel-action" onClick={() => void copyJson()}><Icon name="copy" /><span>Copy</span></button>
            </div>
          </header>
          <div className="editor-container">
            {!initialized ? <div className="editor-loading">Loading netlist…</div> : <Editor
              height="100%" language="json" theme={`github-${theme}`} value={source} onChange={setText} onMount={onEditorMount}
              options={{
                automaticLayout: true, minimap: { enabled: false }, fontSize: 13,
                fontFamily: "ui-monospace, SFMono-Regular, Consolas, 'Liberation Mono', monospace",
                lineNumbers: "on", scrollBeyondLastLine: false, tabSize: 2, wordWrap: "on",
                padding: { top: 12, bottom: 12 }, renderLineHighlight: "line",
                bracketPairColorization: { enabled: true }, guides: { indentation: true, bracketPairs: true },
                scrollbar: { verticalScrollbarSize: 10, horizontalScrollbarSize: 10, alwaysConsumeMouseWheel: false },
                ariaLabel: "JSON netlist editor", suggestOnTriggerCharacters: true,
              }}
            />}
          </div>
        </section>

        <div className="splitter" role="separator" aria-label="Resize editor and preview panels" aria-orientation="vertical" aria-valuemin={25} aria-valuemax={75} aria-valuenow={Math.round(split)} tabIndex={0}
          onPointerDown={(event) => { dragRef.current = true; event.currentTarget.setPointerCapture(event.pointerId); document.body.classList.add("dragging"); }}
          onKeyDown={(event) => { if (event.key === "ArrowLeft") setSplit(Math.max(25, split - 3)); if (event.key === "ArrowRight") setSplit(Math.min(75, split + 3)); }}>
          <span />
        </div>

        <section className={previewClass} aria-label="Schematic preview panel">
          <header className="panel-header preview-header">
            <div className="panel-title">
              <span>Preview</span>
              {outputStale && <span className="preview-stale">Unrendered changes</span>}
              {(errors > 0 || warnings > 0) && (
                <button className="erc-indicator" aria-expanded={electricalOpen} onClick={() => setElectricalOpen(!electricalOpen)} title="Show electrical findings">
                  {errors} {errors === 1 ? "error" : "errors"} · {warnings} {warnings === 1 ? "warning" : "warnings"}
                </button>
              )}
            </div>
            <div className="preview-controls">
              <button className="icon-button" title={editorHidden ? "Restore editor" : "Hide editor"}
                aria-label={editorHidden ? "Restore editor" : "Hide editor"} aria-controls="netlist-editor-panel"
                aria-expanded={!editorHidden}
                onClick={() => { setEditorHidden(!editorHidden); setMobileTab(editorHidden ? "editor" : "preview"); }}>
                <Icon name={editorHidden ? "panelOpen" : "panelClose"} />
              </button>
              <button className={`icon-button ${panEnabled ? "selected" : ""}`} title="Toggle pan" aria-label="Toggle pan" aria-pressed={panEnabled} onClick={() => setPanEnabled(!panEnabled)}><Icon name="hand" /></button>
              <button className="icon-button" title={`Zoom out (${shortcutLabel("zoomOut", mac)})`} aria-label="Zoom out" onClick={() => zoomAt(zoom - Math.max(5, zoom * .12))}><Icon name="zoomOut" /></button>
              <button className="zoom-level" title="Fit schematic to view" onClick={fitPreview}>{Math.round(zoom)}%</button>
              <button className="icon-button" title={`Zoom in (${shortcutLabel("zoomIn", mac)})`} aria-label="Zoom in" onClick={() => zoomAt(zoom + Math.max(5, zoom * .12))}><Icon name="zoomIn" /></button>
              <button className="icon-button" title={`Reset View (${shortcutLabel("resetView", mac)})`} aria-label="Reset View" onClick={fitPreview}><Icon name="reset" /></button>
            </div>
          </header>
          <div ref={canvasRef} className={`preview-canvas ${panEnabled ? "pan-enabled" : ""}`} style={{ background: canvasBackground }} onWheel={onWheel}>
            {rendered && previewUrl && <div className="schematic-stage" style={{ left: `calc(50% + ${pan.x}px)`, top: `calc(50% + ${pan.y}px)`, transform: `translate(-50%, -50%) scale(${fitScale * zoom / 100})` }} onPointerDown={(event) => { if (!panEnabled || event.button !== 0) return; panDragRef.current = { x: event.clientX, y: event.clientY, panX: pan.x, panY: pan.y }; event.currentTarget.setPointerCapture(event.pointerId); document.body.classList.add("panning"); }}>
                <img ref={imageRef} onLoad={onPreviewImageLoad} src={previewUrl} alt={`Rendered schematic for ${selected.name}`} />
              </div>}
            {rendering && <div className="preview-progress" role="status">Rendering schematic…</div>}
            {electricalOpen && rendered?.electrical?.issues && <div className="electrical-details" role="region" aria-label="Electrical findings">{rendered.electrical.issues.map((rawIssue, index) => { const issue = rawIssue as { severity?: string; message?: string; suggestion?: string }; return <div className="electrical-issue" key={`${issue.severity ?? "info"}-${index}`}><strong>{issue.severity ?? "info"}</strong><span>{issue.message ?? "Electrical finding"}</span>{issue.suggestion && <small>{issue.suggestion}</small>}</div>; })}</div>}
            {(renderError || parseError) && <div className="preview-error" role="alert"><button className="error-close" aria-label="Dismiss error" onClick={() => { setRenderError(null); setParseError(""); }}><Icon name="close" size={15} /></button><strong>{renderError?.code === "invalid_json" || parseError ? "Invalid JSON" : (renderError?.code ?? "render_failed").replaceAll("_", " ")}</strong><span>{renderError?.message ?? parseError}</span>{renderError?.diagnostics?.map((diagnostic, index) => <div className="error-diagnostic" key={`${index}-${diagnostic.message}`}><span>{diagnostic.message}</span>{diagnostic.line && <button onClick={() => { editorRef.current?.revealLineInCenter(diagnostic.line!); editorRef.current?.setPosition({ lineNumber: diagnostic.line!, column: diagnostic.column ?? 1 }); editorRef.current?.focus(); setMobileTab("editor"); }}>Go to line {diagnostic.line}</button>}</div>)}<button onClick={() => void copyRenderError()}>Copy error</button></div>}
            {!rendered && !rendering && !renderError && <div className="preview-empty">Edit the netlist, then select Render.</div>}
          </div>
        </section>
      </section>

      {message && <div className="toast" role="status" aria-live="polite">{message}</div>}

      {bomSelection && bomSelection.snapshot === rendered && schematicAvailable && successfulPayloadRef.current &&
        <BomPanel netlist={successfulPayloadRef.current.netlist} format={bomSelection.format}
          close={() => setBomSelection(null)} />}
      {spiceOpen && <dialog ref={spiceDialog} className="settings-modal spice-modal" aria-labelledby="spice-title"
        onCancel={event => { event.preventDefault(); if (!exporting) setSpiceOpen(false); }}>
        <form
          onSubmit={event => { event.preventDefault(); void download("spice"); }}>
          <div className="modal-header"><h2 id="spice-title">SPICE netlist</h2>
            <button type="button" className="icon-button" aria-label="Close" disabled={exporting} onClick={() => setSpiceOpen(false)}><Icon name="close" /></button>
          </div>
          <p className="settings-help">Select the reference for node 0. AC sources use small-signal phases in degrees. This exports a circuit only, without simulation commands.</p>
          <label className="setting-row">Reference net
            <select autoFocus value={reference} disabled={exporting} onChange={event => setReference(event.target.value)}>
              <option value="">{circuit?.components.some(c => c.type === "ground") ? "Use ground symbol" : "Select a net"}</option>
              {circuit?.nets.map(net => <option key={net.name} value={net.name}>{net.name}</option>)}
            </select>
          </label>
          {Object.entries(phases).map(([id, value]) => <label className="setting-row" key={id}>{id} phase (degrees)
            <input type="number" step="any" required disabled={exporting} value={value}
              onChange={event => setPhases({ ...phases, [id]: event.target.value })} />
          </label>)}
          {exportNotice && <p className="validation-note" role="alert">{exportNotice}</p>}
          <div className="modal-actions">
            <button type="button" className="text-button" disabled={exporting} onClick={() => setSpiceOpen(false)}>Cancel</button>
            <button type="submit" className="primary-button" disabled={!schematicAvailable}>{exporting ? "Preparing..." : "Download .cir"}</button>
          </div>
        </form>
      </dialog>}
      {shortcutsOpen && <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setShortcutsOpen(false); }}>
        <section className="settings-modal" role="dialog" aria-modal="true" aria-labelledby="shortcuts-title">
          <div className="modal-header"><h2 id="shortcuts-title">Keyboard shortcuts</h2><button className="icon-button" aria-label="Close keyboard shortcuts" onClick={() => setShortcutsOpen(false)}><Icon name="close" /></button></div>
          <dl className="shortcut-list">
            {shortcuts.map((shortcut) => <div className="shortcut-row" key={shortcut.id}>
              <dt>{shortcut.label}</dt>
              <dd><kbd>{formatShortcut(shortcut.keys, mac)}</kbd></dd>
            </div>)}
          </dl>
        </section>
      </div>}
      {settingsOpen && <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setSettingsOpen(false); }}>
        <section className="settings-modal" role="dialog" aria-modal="true" aria-labelledby="settings-title">
          <div className="modal-header"><h2 id="settings-title">Customization</h2><button className="icon-button" aria-label="Close customization" onClick={() => setSettingsOpen(false)}><Icon name="close" /></button></div>
          <p className="settings-help">Automatic theme colors are for preview. Image exports use CircuitGen's default colors unless you choose explicit colors.</p>
          <div className="setting-row"><label htmlFor="background-setting">Background</label><select id="background-setting" value={settingsDraft.background} onChange={(event) => updateDraft("background", event.target.value as Settings["background"])}><option value="theme">Same as Theme</option><option value="transparent">Transparent</option><option value="white">White</option><option value="black">Black</option><option value="custom">Custom</option></select></div>
          {settingsDraft.background === "custom" && <ColorSetting label="Custom background" value={settingsDraft.customBackground} onChange={(value) => updateDraft("customBackground", value)} />}
          <ColorSetting label="Base foreground" value={settingsDraft.color} optional onChange={(value) => updateDraft("color", value)} />
          <ColorSetting label="Component color" value={settingsDraft.componentColor} optional onChange={(value) => updateDraft("componentColor", value)} />
          <ColorSetting label="Wire color" value={settingsDraft.wireColor} optional onChange={(value) => updateDraft("wireColor", value)} />
          <ColorSetting label="Text color" value={settingsDraft.textColor} optional onChange={(value) => updateDraft("textColor", value)} />
          <div className="setting-toggles">
            <label><span>Component IDs</span><input type="checkbox" checked={settingsDraft.showIds} onChange={(event) => updateDraft("showIds", event.target.checked)} /></label>
            <label><span>Component values</span><input type="checkbox" checked={settingsDraft.showValues} onChange={(event) => updateDraft("showValues", event.target.checked)} /></label>
            <label><span>Optimize layout</span><input type="checkbox" checked={settingsDraft.optimize} onChange={(event) => updateDraft("optimize", event.target.checked)} /></label>
          </div>
          {!settingsValid && <p className="validation-note" role="alert">Enter a valid six-digit hex color.</p>}
          {contrastWarning && <p className="contrast-warning" role="status">These colors may be difficult to read together.</p>}
          <div className="modal-actions"><button className="text-button" onClick={() => { settingsRef.current = initialSettings; setSettings(initialSettings); setSettingsDraft(initialSettings); setSettingsOpen(false); void renderNetlist(sourceRef.current, initialSettings, themeRef.current); notify("Settings reset"); }}>Reset Settings</button><div><button className="text-button" onClick={() => setSettingsOpen(false)}>Cancel</button><button className="primary-button" disabled={!settingsValid} onClick={applySettings}>Apply &amp; Render</button></div></div>
        </section>
      </div>}
    </main>
  );
}

function ColorSetting({ label, value, optional = false, onChange }: { label: string; value: string; optional?: boolean; onChange: (value: string) => void }) {
  const valid = /^#[0-9a-f]{6}$/i.test(value);
  return <div className="setting-row color-row"><label>{label}</label><div className="color-control"><input type="color" aria-label={`${label} picker`} value={valid ? value : "#000000"} onChange={(event) => onChange(event.target.value)} /><input aria-label={`${label} hex value`} className={!value || valid ? "hex-input" : "hex-input invalid"} value={value} placeholder={optional ? "Default" : "#000000"} onChange={(event) => onChange(event.target.value)} /></div></div>;
}
