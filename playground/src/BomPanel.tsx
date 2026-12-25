import { useEffect, useRef, useState } from "react";

type Row = {
  kind: string;
  quantity: number;
  components: { reference: string; value: string }[];
  unit: string | null;
  reason: string | null;
  suggestion: { value: string; deviation_percent: string } | null;
};
const categories = ["items", "unknown", "excluded"] as const;
const labels = { items: "Parts", unknown: "Unknown physical status", excluded: "Excluded" };
type Report = { bom: Record<typeof categories[number], Row[]>; csv: string };

export default function BomPanel({ netlist, format, close }: {
  netlist: unknown;
  format: "csv" | "json";
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [series, setSeries] = useState("");
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { dialog.current?.showModal(); }, []);
  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      controller.abort();
      setError("The bill of materials request timed out.");
    }, 32000);
    void (async () => {
      try {
        const response = await fetch("/api/bom", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ netlist, series: series || null }), signal: controller.signal,
        });
        const body = await response.json();
        if (!response.ok) throw new Error(body.message ?? body.error?.message ?? "Could not build the bill of materials.");
        if (!controller.signal.aborted) setReport(body);
      } catch (failure) {
        if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Could not build the bill of materials.");
      } finally {
        window.clearTimeout(timer);
      }
    })();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [netlist, series]);

  function download(format: "csv" | "json") {
    if (!report) return;
    const content = format === "csv" ? report.csv : JSON.stringify(report.bom, null, 2) + "\n";
    const url = URL.createObjectURL(new Blob([content], { type: format === "csv" ? "text/csv;charset=utf-8" : "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `netlist-bom.${format}`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <dialog ref={dialog} className="settings-modal bom-modal" aria-labelledby="bom-title"
    onCancel={event => { event.preventDefault(); close(); }}>
    <h2 id="bom-title">Bill of materials</h2>
    <label className="setting-row">Preferred values
      <select value={series} onChange={event => { setReport(null); setError(""); setSeries(event.target.value); }}>
        <option value="">None</option>
        {["E6", "E12", "E24", "E96"].map(value => <option key={value}>{value}</option>)}
      </select>
    </label>
    {series && <p className="settings-help">Suggestions leave the circuit unchanged. Check suitability separately.</p>}
    {error ? <p role="alert">{error}</p> : !report && <p role="status">Building bill of materials…</p>}
    {report && categories.map(category => <section key={category}>
      <h3>{labels[category]} ({report.bom[category].reduce((sum, row) => sum + row.quantity, 0)})</h3>
      {report.bom[category].length > 0 && <div className="bom-table" tabIndex={0} role="region" aria-label={labels[category]}>
        <table><thead><tr><th scope="col">References</th><th scope="col">Type</th><th scope="col">Qty</th><th scope="col">Values</th><th scope="col">Details</th></tr></thead>
          <tbody>{report.bom[category].map(row => <tr key={row.components[0].reference}>
            <td>{row.components.map(part => part.reference).join(", ")}</td><td>{row.kind}</td><td>{row.quantity}</td>
            <td>{row.components.map(part => part.value).join(", ")}</td>
            <td>{row.suggestion ? `${row.suggestion.value} ${row.unit} (${row.suggestion.deviation_percent}%)` : row.reason?.replaceAll("_", " ") ?? "—"}</td>
          </tr>)}</tbody></table>
      </div>}
    </section>)}
    <div className="modal-actions">
      <button className="text-button" onClick={close}>Close</button>
      <button className="primary-button" disabled={!report} onClick={() => download(format)}>
        Download {format.toUpperCase()}
      </button>
    </div>
  </dialog>;
}
