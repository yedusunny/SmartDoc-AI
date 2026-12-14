import { useCallback, useEffect, useRef, useState } from "react";

const API = window.SMARTDOC_API_URL || "";

async function api(path, opts = {}) {
  const res = await fetch(API + "/api" + path, opts);
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}

const pct = (v) => (v == null ? "n/a" : Math.round(v * 100) + "%");
const fmtVal = (v) => {
  if (v == null) return null;
  if (Array.isArray(v)) return v.join("  ·  ");
  if (typeof v === "boolean") return v ? "Yes" : "No";
  return String(v);
};
const FIELD_ORDER = ["title", "parties", "agreement_date", "effective_date", "expiration_date", "renewal_term_months", "governing_law", "notice_period_days", "liability_cap_usd", "non_compete", "exclusivity"];
const LABELS = { title: "Document title", parties: "Parties", agreement_date: "Agreement date", effective_date: "Effective date", expiration_date: "Expiration date", renewal_term_months: "Renewal term (months)", governing_law: "Governing law", notice_period_days: "Notice to terminate (days)", liability_cap_usd: "Cap on liability (USD)", non_compete: "Non-compete", exclusivity: "Exclusivity" };

function useHash() {
  const [h, setH] = useState(location.hash || "#/");
  useEffect(() => {
    const f = () => setH(location.hash || "#/");
    addEventListener("hashchange", f);
    return () => removeEventListener("hashchange", f);
  }, []);
  return h;
}

function StatusPill({ s }) {
  const c = { completed: "ok", failed: "bad", processing: "warn" }[s] || "mute";
  return <span className={`pill ${c}`}>{s}</span>;
}

/* ---------- charts (hand-rolled SVG) ---------- */
function BarChart({ data, height = 160 }) {
  if (!data.length) return <div className="empty">No uploads yet</div>;
  const max = Math.max(...data.map((d) => d.count), 1), w = 520, bw = Math.min(46, w / data.length - 10);
  return (
    <svg viewBox={`0 0 ${w} ${height + 28}`} width="100%" role="img" aria-label="Documents processed per day">
      <defs><linearGradient id="bg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#60a5fa" /><stop offset="1" stopColor="#2563eb" /></linearGradient></defs>
      {data.map((d, i) => {
        const h = (d.count / max) * height, x = (i + 0.5) * (w / data.length) - bw / 2;
        return (
          <g key={d.date}>
            <rect x={x} y={height - h} width={bw} height={h} rx="6" fill="url(#bg)"><title>{d.date}: {d.count}</title></rect>
            <text x={x + bw / 2} y={height - h - 6} textAnchor="middle" fontSize="11" fill="#cfe0ff">{d.count}</text>
            <text x={x + bw / 2} y={height + 18} textAnchor="middle" fontSize="10" fill="#8fa3d6">{d.date.slice(5)}</text>
          </g>
        );
      })}
    </svg>
  );
}

function Donut({ parts }) {
  const total = parts.reduce((a, p) => a + p.value, 0);
  if (!total) return <div className="empty">No data</div>;
  let acc = 0; const r = 52, c = 2 * Math.PI * r;
  return (
    <div className="row" style={{ gap: 24 }}>
      <svg viewBox="0 0 140 140" width="140" height="140" role="img" aria-label="Extraction methods">
        <circle cx="70" cy="70" r={r} fill="none" stroke="#ffffff10" strokeWidth="18" />
        {parts.map((p) => {
          const len = (p.value / total) * c, el = <circle key={p.label} cx="70" cy="70" r={r} fill="none" stroke={p.color} strokeWidth="18" strokeDasharray={`${len} ${c - len}`} strokeDashoffset={-acc} transform="rotate(-90 70 70)"><title>{p.label}: {p.value}</title></circle>;
          acc += len; return el;
        })}
        <text x="70" y="76" textAnchor="middle" fontSize="22" fontWeight="800" fill="#fff">{total}</text>
      </svg>
      <div>{parts.map((p) => <div key={p.label} style={{ marginBottom: 8, fontSize: 13 }}><b style={{ display: "inline-block", width: 10, height: 10, borderRadius: 3, background: p.color, marginRight: 8 }} />{p.label} <span className="sub">({p.value})</span></div>)}</div>
    </div>
  );
}

/* ---------- pages ---------- */
function Dashboard({ notify }) {
  const [a, setA] = useState(null);
  const load = useCallback(() => api("/analytics").then(setA).catch((e) => notify(e.message, true)), []);
  useEffect(() => { load(); }, [load]);
  if (!a) return <div className="empty">Loading…</div>;
  const t = a.totals, ev = a.evaluation;
  const colors = { anthropic: "#60a5fa", openai: "#22d3ee", heuristic: "#fbbf24" };
  return (
    <>
      <Header title="Dashboard" sub="Overview of your document intelligence pipeline" />
      {t.documents === 0 && <div className="card empty" style={{ marginBottom: 16 }}>No documents yet. <a href="#/documents">Upload contracts</a> or load the labelled demo set from the Documents page.</div>}
      <div className="grid g4">
        <Kpi l="Documents" v={t.documents} s={`${t.pages} pages parsed`} />
        <Kpi l="Completed" v={t.completed} s={`${t.failed} failed`} />
        <Kpi l="Scanned (OCR)" v={t.ocr_documents} s="needed OCR fallback" />
        <Kpi l="Avg. processing" v={(t.avg_processing_ms / 1000).toFixed(1) + "s"} s={`${t.validation_issues} validation issues`} />
      </div>
      <div className="grid g4" style={{ marginTop: 16 }}>
        <Kpi l="Precision" v={pct(ev.precision)} s={`${ev.labelled_documents} labelled docs`} />
        <Kpi l="Recall" v={pct(ev.recall)} s="all fields" />
        <Kpi l="F1" v={pct(ev.f1)} s="micro-averaged" />
        <Kpi l="Correct abstention" v={pct(ev.abstention)} s="null when not stated" />
      </div>
      <div className="grid g2" style={{ marginTop: 16 }}>
        <div className="card"><h3>Documents per day</h3><BarChart data={a.per_day} /></div>
        <div className="card"><h3>Extraction method</h3><Donut parts={Object.entries(a.methods).map(([k, v]) => ({ label: k, value: v, color: colors[k] || "#8fa3d6" }))} /></div>
      </div>
      <div className="card" style={{ marginTop: 16 }}>
        <h3>Field coverage (share of documents where the field was found)</h3>
        {a.coverage.map((c) => (
          <div key={c.field} style={{ display: "grid", gridTemplateColumns: "210px 1fr 60px", gap: 12, alignItems: "center", marginBottom: 10 }}>
            <span style={{ fontSize: 13 }}>{c.label}</span>
            <div className="bar"><i style={{ width: pct(c.rate || 0) }} /></div>
            <span className="sub" style={{ textAlign: "right" }}>{c.found}/{c.total}</span>
          </div>
        ))}
      </div>
    </>
  );
}
const Kpi = ({ l, v, s }) => <div className="card kpi"><div className="l">{l}</div><div className="v">{v}</div><div className="s">{s}</div></div>;
const Header = ({ title, sub, children }) => <div className="top"><div><h1>{title}</h1><div className="sub">{sub}</div></div><div className="row">{children}</div></div>;

function Documents({ notify }) {
  const [docs, setDocs] = useState(null), [busy, setBusy] = useState(""), [over, setOver] = useState(false);
  const input = useRef();
  const load = useCallback(() => api("/documents").then(setDocs).catch((e) => notify(e.message, true)), []);
  useEffect(() => { load(); }, [load]);

  const upload = async (files) => {
    if (!files.length) return;
    setBusy(`Processing ${files.length} file(s): parsing, OCR if needed, extracting…`);
    const fd = new FormData();
    [...files].forEach((f) => fd.append("files", f));
    try { const r = await api("/documents", { method: "POST", body: fd }); notify(`Processed ${r.length} document(s)`); }
    catch (e) { notify(e.message, true); }
    setBusy(""); load();
  };
  const demo = async () => {
    setBusy("Generating 5 labelled sample contracts (one scanned) and processing them…");
    try { await api("/demo", { method: "POST" }); notify("Demo set loaded with ground-truth labels"); } catch (e) { notify(e.message, true); }
    setBusy(""); load();
  };
  const del = async (id, e) => { e.stopPropagation(); if (!confirm("Delete this document?")) return; await api(`/documents/${id}`, { method: "DELETE" }); load(); };

  return (
    <>
      <Header title="Documents" sub="Upload contracts as PDF or scanned images">
        <button className="btn ghost" onClick={demo} disabled={!!busy}>Load demo data</button>
        <a className="btn ghost" href={API + "/api/export.xlsx"} style={{ padding: "10px 16px" }}>Export Excel</a>
        <a className="btn ghost" href={API + "/api/export.json"} style={{ padding: "10px 16px" }}>Export JSON</a>
      </Header>
      <div className={`drop ${over ? "over" : ""}`} onClick={() => input.current.click()}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files); }}>
        <input ref={input} type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff" hidden onChange={(e) => { upload(e.target.files); e.target.value = ""; }} />
        {busy ? <b><span className="spin" />{busy}</b> : <><b>Drop contracts here or click to browse</b><p>PDF, PNG, JPG, TIFF · up to 25 MB each · scanned pages are OCR'd automatically</p></>}
      </div>
      <div className="card" style={{ marginTop: 18, padding: 0, overflow: "auto" }}>
        {!docs ? <div className="empty">Loading…</div> : docs.length === 0 ? <div className="empty">No documents yet.</div> : (
          <table>
            <thead><tr><th>File</th><th>Status</th><th>Pages</th><th>Source</th><th>Method</th><th>Fields found</th><th>Labelled</th><th /></tr></thead>
            <tbody>{docs.map((d) => {
              const found = d.extraction ? Object.values(d.extraction).filter((v) => v != null).length : 0;
              return (
                <tr key={d.id} className="click" onClick={() => (location.hash = `#/documents/${d.id}`)}>
                  <td><b>{d.filename}</b></td><td><StatusPill s={d.status} /></td><td>{d.page_count}</td>
                  <td>{d.used_ocr ? <span className="pill info">OCR</span> : <span className="pill mute">Native text</span>}</td>
                  <td>{d.method || "-"}</td><td>{d.status === "completed" ? `${found}/11` : "-"}</td>
                  <td>{d.ground_truth ? <span className="pill ok">yes</span> : <span className="pill mute">no</span>}</td>
                  <td><button className="btn danger sm" onClick={(e) => del(d.id, e)}>Delete</button></td>
                </tr>);
            })}</tbody>
          </table>
        )}
      </div>
    </>
  );
}

function DocDetail({ id, notify }) {
  const [d, setD] = useState(null), [tab, setTab] = useState("fields"), [gt, setGt] = useState(""), [busy, setBusy] = useState(false);
  const load = useCallback(() => api(`/documents/${id}`).then((x) => { setD(x); setGt(JSON.stringify(x.ground_truth || x.extraction || {}, null, 2)); }).catch((e) => notify(e.message, true)), [id]);
  useEffect(() => { load(); }, [load]);
  if (!d) return <div className="empty">Loading…</div>;

  const reextract = async () => { setBusy(true); try { setD(await api(`/documents/${id}/reextract`, { method: "POST" })); notify("Re-extracted"); } catch (e) { notify(e.message, true); } setBusy(false); };
  const saveGt = async () => {
    let body; try { body = JSON.parse(gt); } catch { return notify("Ground truth is not valid JSON", true); }
    try { await api(`/documents/${id}/ground-truth`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); notify("Ground truth saved"); load(); }
    catch (e) { notify(e.message, true); }
  };
  const clearGt = async () => { await api(`/documents/${id}/ground-truth`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: "null" }); notify("Ground truth cleared"); load(); };
  const ex = d.extraction || {}, gtv = d.ground_truth;

  return (
    <>
      <Header title={d.filename} sub={`${d.page_count} page(s) · ${d.used_ocr ? "OCR used" : "native text"} · ${d.method || "n/a"} · ${(d.processing_ms / 1000).toFixed(1)}s`}>
        <a className="btn ghost" href="#/documents" style={{ padding: "10px 16px" }}>← Back</a>
        <a className="btn ghost" href={`${API}/api/documents/${id}/file`} style={{ padding: "10px 16px" }}>Original file</a>
        <button className="btn" onClick={reextract} disabled={busy}>{busy && <span className="spin" />}Re-extract</button>
      </Header>
      {d.error && <div className="card" style={{ borderColor: d.status === "failed" ? "var(--red)" : "var(--amber)", marginBottom: 14 }}>{d.error}</div>}
      {d.validation_errors?.length > 0 && <div className="card" style={{ borderColor: "var(--amber)", marginBottom: 14 }}><h3>Pydantic validation issues (fields set to null)</h3>{d.validation_errors.map((e, i) => <div key={i} style={{ fontSize: 13 }}><b>{e.field}</b>: {e.message} <span className="sub">(got "{e.value}")</span></div>)}</div>}
      <div className="tabs">{["fields", "json", "text", "ground truth"].map((t) => <button key={t} className={tab === t ? "on" : ""} onClick={() => setTab(t)}>{t === "json" ? "Structured JSON" : t === "text" ? "Raw text" : t[0].toUpperCase() + t.slice(1)}</button>)}</div>
      <div className="card">
        {tab === "fields" && FIELD_ORDER.map((f) => {
          const v = fmtVal(ex[f]); const g = gtv ? fmtVal(gtv[f]) : undefined;
          const status = gtv ? (fmtVal(gtv[f]) === v ? "ok" : "bad") : null;
          return (
            <div className="fld" key={f}>
              <div className="k">{LABELS[f]}</div>
              <div>
                <div className="val">{v ?? <span className="null">not stated (abstained)</span>} {status && <span className={`pill ${status}`} style={{ marginLeft: 8 }}>{status === "ok" ? "matches label" : `label: ${g ?? "none"}`}</span>}</div>
                {d.evidence?.[f] && <div className="ev">“{d.evidence[f]}”</div>}
              </div>
            </div>);
        })}
        {tab === "json" && <pre>{JSON.stringify(ex, null, 2)}</pre>}
        {tab === "text" && <pre>{d.text || "(no text)"}</pre>}
        {tab === "ground truth" && <>
          <p className="sub" style={{ marginTop: 0 }}>Enter the correct values (use <code>null</code> for fields the contract does not state). Evaluation compares extractions to these labels.</p>
          <textarea value={gt} onChange={(e) => setGt(e.target.value)} spellCheck={false} />
          <div className="row" style={{ marginTop: 12 }}><button className="btn" onClick={saveGt}>Save labels</button>{gtv && <button className="btn danger" onClick={clearGt}>Clear labels</button>}</div>
        </>}
      </div>
    </>
  );
}

function Evaluation({ notify }) {
  const [e, setE] = useState(null);
  useEffect(() => { api("/evaluation").then(setE).catch((x) => notify(x.message, true)); }, []);
  if (!e) return <div className="empty">Loading…</div>;
  const o = e.overall;
  return (
    <>
      <Header title="Evaluation" sub={`Precision, recall and abstention against ${e.labelled_documents} labelled document(s)`} />
      {e.labelled_documents === 0 ? <div className="card empty">No labelled documents. Add ground truth on a document page, or load the demo data.</div> : <>
        <div className="grid g4">
          <Kpi l="Precision" v={pct(o.precision)} s={`${o.tp} TP · ${o.fp} FP`} /><Kpi l="Recall" v={pct(o.recall)} s={`${o.fn} missed or wrong`} />
          <Kpi l="F1" v={pct(o.f1)} s="micro-averaged" /><Kpi l="Correct abstention" v={pct(o.abstention)} s="null when absent" />
        </div>
        <div className="card" style={{ marginTop: 16, padding: 0, overflow: "auto" }}>
          <table>
            <thead><tr><th>Field</th><th>Precision</th><th>Recall</th><th>Abstention</th><th>TP</th><th>FP</th><th>FN</th></tr></thead>
            <tbody>{e.fields.map((r) => <tr key={r.field}><td><b>{r.label}</b></td>
              {[r.precision, r.recall, r.abstention].map((v, i) => <td key={i} style={{ minWidth: 130 }}>{v == null ? <span className="null">n/a</span> : <div className="row" style={{ gap: 8, flexWrap: "nowrap" }}><div className="bar" style={{ flex: 1 }}><i style={{ width: pct(v), background: v < 0.8 ? "linear-gradient(90deg,#f59e0b,#fbbf24)" : undefined }} /></div><span style={{ width: 40 }}>{pct(v)}</span></div>}</td>)}
              <td>{r.tp}</td><td>{r.fp}</td><td>{r.fn}</td></tr>)}</tbody>
          </table>
        </div>
        <p className="sub">Wrong value = counted as both FP and FN. Hallucinating a value for a field the contract doesn't state = FP and failed abstention. n/a means the metric has no denominator for this data.</p>
      </>}
    </>
  );
}

export default function App() {
  const hash = useHash(), [toast, setToast] = useState(null), [health, setHealth] = useState(null);
  const notify = useCallback((msg, bad) => { setToast({ msg, bad }); setTimeout(() => setToast(null), 4500); }, []);
  useEffect(() => { api("/health").then(setHealth).catch(() => {}); }, []);
  const m = hash.match(/^#\/documents\/(\d+)/);
  const page = m ? "documents" : hash.startsWith("#/documents") ? "documents" : hash.startsWith("#/evaluation") ? "evaluation" : "dashboard";
  return (
    <div className="app">
      <aside className="side">
        <div className="brand"><div className="logo">◆</div>SmartDoc AI</div>
        <nav className="nav">
          <a href="#/" className={page === "dashboard" ? "on" : ""}>▦ Dashboard</a>
          <a href="#/documents" className={page === "documents" ? "on" : ""}>▤ Documents</a>
          <a href="#/evaluation" className={page === "evaluation" ? "on" : ""}>◎ Evaluation</a>
        </nav>
        <div className="foot">{health ? <>Extraction: <b style={{ color: "#fff" }}>{health.llm_provider === "heuristic" ? "rule-based (no API key)" : health.llm_provider}</b><br />DB: {health.database}</> : "Connecting…"}</div>
      </aside>
      <main className="main">
        {page === "dashboard" && <Dashboard notify={notify} />}
        {page === "documents" && (m ? <DocDetail key={m[1]} id={m[1]} notify={notify} /> : <Documents notify={notify} />)}
        {page === "evaluation" && <Evaluation notify={notify} />}
      </main>
      {toast && <div className={`toast ${toast.bad ? "bad" : ""}`}>{toast.msg}</div>}
    </div>
  );
}
