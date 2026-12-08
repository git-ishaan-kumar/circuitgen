import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode, type WheelEvent } from "react";
import Editor, { loader, type OnMount } from "@monaco-editor/react";
import { KeyCode, KeyMod } from "monaco-editor";
import * as monaco from "monaco-editor";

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
type IconName = "github" | "moon" | "sun" | "examples" | "upload" | "sliders" | "format" | "play" | "copy" | "download" | "zoomIn" | "zoomOut" | "hand" | "reset" | "file" | "close" | "chevron";

const examples: Example[] = [
  { id: "led", name: "LED Indicator" },
  { id: "rc_low_pass", name: "RC Low-Pass Filter" },
  { id: "bridge_rectifier", name: "Full-Wave Bridge Rectifier" },
  { id: "transistor_switch", name: "Transistor switch" },
  { id: "wheatstone", name: "Wheatstone Bridge" },
  { id: "noninverting_opamp", name: "Non-Inverting Amplifier" },
  { id: "ne555", name: "NE555 Astable Oscillator" },
  { id: "controller", name: "Arduino Uno Controller" },
];

const initialSettings: Settings = {
  background: "theme", customBackground: "#ffffff", color: "",
  componentColor: "", wireColor: "", textColor: "", showIds: true, showValues: true, optimize: false,
};

const settingsStorageKey = "circuitgen-playground-settings";

function loadSettings(): Settings {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(settingsStorageKey) ?? "null");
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

function recolorSampleSvg(svg: string, colors: { component: string; wire: string; text: string }) {
  const safe = (value: string) => /^#[0-9a-f]{6}$/i.test(value) ? value : "#000000";
  const overrides = `<style>.symbol,.fill{stroke:${safe(colors.component)}}.fill{fill:${safe(colors.component)}}.wire{stroke:${safe(colors.wire)}}.junction{fill:${safe(colors.wire)}}.name,.label,.value,.pin,.mark{fill:${safe(colors.text)}}</style>`;
  return svg.replace(/<\/svg\s*>/i, `${overrides}</svg>`);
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
  };
  return <svg className="icon" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">{paths[name]}</svg>;
}

export default function App() {
  const [theme, setTheme] = useState<"light" | "dark">(() => document.documentElement.dataset.theme === "light" ? "light" : "dark");
  const [activeExample, setActiveExample] = useState("led");
  const [source, setSource] = useState("");
  const [original, setOriginal] = useState("");
  const [sampleSource, setSampleSource] = useState("");
  const [settings, setSettings] = useState<Settings>(loadSettings);
  const [settingsDraft, setSettingsDraft] = useState<Settings>(loadSettings);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [examplesOpen, setExamplesOpen] = useState(false);
  const [downloadsOpen, setDownloadsOpen] = useState(false);
  const [mobileTab, setMobileTab] = useState<"editor" | "preview">("editor");
  const [split, setSplit] = useState(50);
  const [zoom, setZoom] = useState(100);
  const [fitScale, setFitScale] = useState(1);
  const [panEnabled, setPanEnabled] = useState(true);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [message, setMessage] = useState("");
  const [parseError, setParseError] = useState("");
  const [busy, setBusy] = useState(true);
  const editorRef = useRef<Parameters<OnMount>[0] | null>(null);
  const dragRef = useRef(false);
  const panDragRef = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const canvasRef = useRef<HTMLDivElement>(null);
  const imageRef = useRef<HTMLImageElement>(null);
  const fittedExampleRef = useRef("");
  const messageTimer = useRef<number | undefined>(undefined);
  const selected = examples.find((example) => example.id === activeExample) ?? examples[0];
  const dirty = source !== original;

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("circuitgen-playground-theme", theme); } catch { /* storage may be disabled */ }
  }, [theme]);

  useEffect(() => {
    try { localStorage.setItem(settingsStorageKey, JSON.stringify(settings)); } catch { /* storage may be disabled */ }
  }, [settings]);

  const notify = (text: string) => {
    setMessage(text);
    window.clearTimeout(messageTimer.current);
    messageTimer.current = window.setTimeout(() => setMessage(""), 2200);
  };

  const fitPreview = () => {
    const canvas = canvasRef.current;
    const image = imageRef.current;
    if (!canvas || !image?.naturalWidth || !image.naturalHeight) return;
    const bounds = canvas.getBoundingClientRect();
    setFitScale(Math.max(0.01, Math.min((bounds.width - 40) / image.naturalWidth, (bounds.height - 40) / image.naturalHeight, 1)));
    setZoom(100); setPan({ x: 0, y: 0 });
  };

  const onPreviewImageLoad = () => {
    if (fittedExampleRef.current === activeExample) return;
    fittedExampleRef.current = activeExample;
    fitPreview();
  };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const observer = new ResizeObserver(() => fitPreview());
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [activeExample]);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      fetch(`${import.meta.env.BASE_URL}examples/${activeExample}.json`),
      fetch(`${import.meta.env.BASE_URL}schematics/${activeExample}.svg`),
    ]).then(async ([jsonResponse, svgResponse]) => {
      if (!jsonResponse.ok || !svgResponse.ok) throw new Error("Could not load example");
      const [text, svg] = await Promise.all([jsonResponse.text(), svgResponse.text()]);
      if (!cancelled) {
        const formatted = JSON.stringify(JSON.parse(text), null, 2);
        setSource(formatted); setOriginal(formatted); setParseError(""); setSampleSource(svg); setBusy(false);
      }
    }).catch(() => {
      if (!cancelled) { setBusy(false); notify("Example unavailable"); }
    });
    return () => { cancelled = true; };
  }, [activeExample]);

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
      if (!target.closest(".download-anchor")) setDownloadsOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") { setSettingsOpen(false); setExamplesOpen(false); setDownloadsOpen(false); }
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
    const next = value ?? "";
    setSource(next);
    try { JSON.parse(next); setParseError(""); }
    catch (error) { setParseError(error instanceof Error ? error.message : "Invalid JSON"); }
  };

  const chooseExample = (id: string) => {
    if (id === activeExample) { setExamplesOpen(false); return; }
    if (dirty && !window.confirm("Discard your edits and open this example?")) return;
    setBusy(true); setExamplesOpen(false); setActiveExample(id); setMobileTab("editor");
  };

  const formatJson = () => {
    try { const formatted = JSON.stringify(JSON.parse(source), null, 2); editorRef.current?.setValue(formatted); setText(formatted); }
    catch { notify("Fix JSON syntax before formatting"); }
  };

  const saveJson = () => {
    const url = URL.createObjectURL(new Blob([source], { type: "application/json" }));
    const link = document.createElement("a"); link.href = url; link.download = `${activeExample}.json`; link.click(); URL.revokeObjectURL(url);
  };

  const copyJson = async () => {
    try { await navigator.clipboard.writeText(source); notify("JSON copied"); }
    catch { notify("Clipboard access is unavailable"); }
  };

  const importJson = async (file?: File) => {
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      const text = JSON.stringify(data, null, 2);
      setSource(text); setOriginal(""); setParseError(""); notify("JSON imported"); setMobileTab("editor");
    } catch { notify("The selected file is not valid JSON"); }
    if (fileRef.current) fileRef.current.value = "";
  };

  const renderNotice = () => {
    try { JSON.parse(source); setParseError(""); notify("This is a sample preview; live rendering is not connected yet."); }
    catch (error) { setParseError(error instanceof Error ? error.message : "Invalid JSON"); }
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
    editor.addCommand(KeyMod.CtrlCmd | KeyMod.Shift | KeyCode.KeyF, formatJson);
    editor.addCommand(KeyMod.CtrlCmd | KeyCode.Enter, renderNotice);
  };

  const updateDraft = <K extends keyof Settings>(key: K, value: Settings[K]) => setSettingsDraft((previous) => ({ ...previous, [key]: value }));
  const isHex = (value: string) => /^#[0-9a-f]{6}$/i.test(value);
  const settingsValid = (!settingsDraft.color || isHex(settingsDraft.color))
    && [settingsDraft.componentColor, settingsDraft.wireColor, settingsDraft.textColor].every((color) => !color || isHex(color))
    && (settingsDraft.background !== "custom" || isHex(settingsDraft.customBackground));

  const editorClass = `editor-panel ${mobileTab === "preview" ? "mobile-hidden" : ""}`;
  const previewClass = `preview-panel ${mobileTab === "editor" ? "mobile-hidden" : ""}`;
  const automaticInk = theme === "dark" ? "#ffffff" : "#000000";
  const colors = {
    component: settings.componentColor || settings.color || automaticInk,
    wire: settings.wireColor || settings.color || automaticInk,
    text: settings.textColor || settings.color || automaticInk,
  };
  const previewSvg = useMemo(() => recolorSampleSvg(sampleSource, colors), [sampleSource, colors.component, colors.wire, colors.text]);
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
          <img className="brand-mark" src={`${import.meta.env.BASE_URL}circuitgen-mark.svg`} alt="" />
          <span>CircuitGen Playground</span>
        </div>
        <nav className="nav-links" aria-label="Main navigation">
          <a href="https://git-ishaan-kumar.github.io/circuitgen/">Docs</a>
          <a className="github-link" href="https://github.com/git-ishaan-kumar/circuitgen" aria-label="CircuitGen on GitHub" title="GitHub"><Icon name="github" size={23} /></a>
          <button className="icon-button" title={`Switch to ${theme === "light" ? "dark" : "light"} theme`} aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`} onClick={() => setTheme(theme === "light" ? "dark" : "light")}>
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
          <button className="toolbar-button" title="Import JSON file" aria-label="Import JSON file" onClick={() => fileRef.current?.click()}><Icon name="upload" /><span>Import</span></button>
          <input ref={fileRef} type="file" accept="application/json,.json" hidden onChange={(event) => void importJson(event.target.files?.[0])} />
        </div>
        <div className="toolbar-actions">
          <button className="toolbar-button customization-button" title="Customization" onClick={() => { setSettingsDraft(settings); setSettingsOpen(true); }}><Icon name="sliders" /><span>Customization</span></button>
          <div className="download-anchor">
            <button className="download-button" aria-haspopup="menu" aria-expanded={downloadsOpen} onClick={() => setDownloadsOpen(!downloadsOpen)}><Icon name="download" size={15} /><span>Download</span><Icon name="chevron" size={12} /></button>
            {downloadsOpen && <div className="download-menu" role="menu">
              <span className="download-menu-label">Schematic</span>
              {(["SVG", "PNG", "PDF"] as const).map((format) => <button key={format} role="menuitem" disabled title="Available after live rendering is connected"><Icon name="file" size={14} />{format}<span>.{format.toLowerCase()}</span></button>)}
              <div className="menu-divider" />
              <span className="download-menu-label">Netlist</span>
              <button role="menuitem" onClick={() => { saveJson(); setDownloadsOpen(false); }}><Icon name="file" size={14} />JSON<span>.json</span></button>
            </div>}
          </div>
          <button className="render-button" title="Render circuit (Ctrl/Cmd + Enter)" onClick={renderNotice} disabled={busy}><Icon name="play" size={13} /><span>Render</span></button>
        </div>
      </div>

      <div className="mobile-tabs" role="tablist" aria-label="Workspace panels">
        <button role="tab" aria-selected={mobileTab === "editor"} onClick={() => setMobileTab("editor")}>JSON Editor</button>
        <button role="tab" aria-selected={mobileTab === "preview"} onClick={() => setMobileTab("preview")}>Schematic Preview</button>
      </div>

      <section className="workspace" style={{ "--split": `${split}%` } as CSSProperties}>
        <section className={editorClass} aria-label="JSON editor panel">
          <header className="panel-header">
            <div className="panel-title"><span>Netlist</span>{dirty && <span className="dirty-indicator" title="Unrendered changes" />}</div>
            <div className="editor-header-actions">
              <button className="panel-action" title="Format JSON (Ctrl/Cmd + Shift + F)" onClick={formatJson}><Icon name="format" /><span>Format</span></button>
              <button className="panel-action" onClick={() => void copyJson()}><Icon name="copy" /><span>Copy</span></button>
            </div>
          </header>
          <div className="editor-container">
            {busy ? <div className="editor-loading">Loading…</div> : <Editor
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
          <header className="panel-header preview-header" title="Sample schematic preview; it is not rendered from the current netlist.">
            <div className="panel-title"><span>Preview</span></div>
            <div className="preview-controls">
              <button className={`icon-button ${panEnabled ? "selected" : ""}`} title="Toggle pan" aria-label="Toggle pan" aria-pressed={panEnabled} onClick={() => setPanEnabled(!panEnabled)}><Icon name="hand" /></button>
              <button className="icon-button" title="Zoom out" aria-label="Zoom out" onClick={() => zoomAt(zoom - Math.max(5, zoom * .12))}><Icon name="zoomOut" /></button>
              <button className="zoom-level" title="Fit schematic to view" onClick={fitPreview}>{Math.round(zoom)}%</button>
              <button className="icon-button" title="Zoom in" aria-label="Zoom in" onClick={() => zoomAt(zoom + Math.max(5, zoom * .12))}><Icon name="zoomIn" /></button>
              <button className="icon-button" title="Reset View" aria-label="Reset View" onClick={fitPreview}><Icon name="reset" /></button>
            </div>
          </header>
          <div ref={canvasRef} className={`preview-canvas ${panEnabled ? "pan-enabled" : ""}`} style={{ background: canvasBackground }} onWheel={onWheel}>
            {parseError ? <div className="preview-error"><strong>Invalid JSON</strong><span>{parseError}</span><button onClick={() => editorRef.current?.focus()}>Return to editor</button></div>
              : <div className="schematic-stage" style={{ left: `calc(50% + ${pan.x}px)`, top: `calc(50% + ${pan.y}px)`, transform: `translate(-50%, -50%) scale(${fitScale * zoom / 100})` }} onPointerDown={(event) => { if (!panEnabled || event.button !== 0) return; panDragRef.current = { x: event.clientX, y: event.clientY, panX: pan.x, panY: pan.y }; event.currentTarget.setPointerCapture(event.pointerId); document.body.classList.add("panning"); }}>
                <img ref={imageRef} onLoad={onPreviewImageLoad} src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(previewSvg)}`} alt={`Sample preview for ${selected.name}`} />
              </div>}
          </div>
        </section>
      </section>

      {message && <div className="toast" role="status" aria-live="polite">{message}</div>}

      {settingsOpen && <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setSettingsOpen(false); }}>
        <section className="settings-modal" role="dialog" aria-modal="true" aria-labelledby="settings-title">
          <div className="modal-header"><h2 id="settings-title">Customization</h2><button className="icon-button" aria-label="Close customization" onClick={() => setSettingsOpen(false)}><Icon name="close" /></button></div>
          <div className="setting-row"><label htmlFor="background-setting">Background</label><select id="background-setting" value={settingsDraft.background} onChange={(event) => updateDraft("background", event.target.value as Settings["background"])}><option value="theme">Automatic (theme)</option><option value="transparent">Transparent</option><option value="white">White</option><option value="black">Black</option><option value="custom">Custom</option></select></div>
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
          <div className="modal-actions"><button className="text-button" onClick={() => { setSettings(initialSettings); setSettingsDraft(initialSettings); notify("Settings reset"); }}>Reset Settings</button><div><button className="text-button" onClick={() => setSettingsOpen(false)}>Cancel</button><button className="primary-button" disabled={!settingsValid} onClick={() => { setSettings(settingsDraft); setSettingsOpen(false); notify("Settings applied"); }}>Apply</button></div></div>
        </section>
      </div>}
    </main>
  );
}

function ColorSetting({ label, value, optional = false, onChange }: { label: string; value: string; optional?: boolean; onChange: (value: string) => void }) {
  const valid = /^#[0-9a-f]{6}$/i.test(value);
  return <div className="setting-row color-row"><label>{label}</label><div className="color-control"><input type="color" aria-label={`${label} picker`} value={valid ? value : "#000000"} onChange={(event) => onChange(event.target.value)} /><input aria-label={`${label} hex value`} className={!value || valid ? "hex-input" : "hex-input invalid"} value={value} placeholder={optional ? "Default" : "#000000"} onChange={(event) => onChange(event.target.value)} /></div></div>;
}
