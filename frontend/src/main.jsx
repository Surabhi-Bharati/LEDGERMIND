
import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  AreaChart, Area, BarChart, Bar, XAxis, YAxis,
  Tooltip, ResponsiveContainer, CartesianGrid
} from "recharts";
import {
  Activity, ArrowRight, ArrowUpRight, BarChart3, Bell,
  CheckCircle2, ChevronDown, ChevronLeft, ChevronRight,
  CloudUpload, Database, FileSpreadsheet, Filter,
  Fingerprint, LayoutDashboard, Menu, RefreshCw, Search,
  Shield, ShieldAlert, ShieldCheck, Sparkles, Upload,
  Users, Wallet, X
} from "lucide-react";
import "./style.css";

const API = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

const money = (n) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0
  }).format(Number(n) || 0);

const shortMoney = (n) => {
  n = Number(n) || 0;
  return n >= 100000
    ? `₹${(n / 100000).toFixed(1)}L`
    : n >= 1000
    ? `₹${(n / 1000).toFixed(0)}K`
    : money(n);
};

function App() {
  const [page, setPage] = useState("landing");
  const [nav, setNav] = useState("Overview");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState(null);
  const [investigationDetail, setInvestigationDetail] = useState(null);
  const [noteDraft, setNoteDraft] = useState("");
  const [noteBusy, setNoteBusy] = useState(false);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("All");
  const [statusFilter, setStatusFilter] = useState("All");
  const [fileName, setFileName] = useState("Sample financial records");
  const [mobile, setMobile] = useState(false);
  const fileRef = useRef(null);

  useEffect(() => {
    if (!selected?.id) {
      setInvestigationDetail(null);
      setNoteDraft("");
      return;
    }

    const controller = new AbortController();

    async function loadInvestigationDetail() {
      try {
        const response = await fetch(
          `${API}/api/findings/${encodeURIComponent(selected.id)}`,
          { signal: controller.signal }
        );
        if (!response.ok) throw new Error("Could not load investigation details.");
        const detail = await response.json();
        setInvestigationDetail(detail);
      } catch (err) {
        if (err.name !== "AbortError") {
          setError(err.message || "Could not load investigation details.");
        }
      }
    }

    loadInvestigationDetail();
    return () => controller.abort();
  }, [selected?.id]);

  async function loadDemo() {
    setLoading(true);
    setError("");

    try {
      const response = await fetch(`${API}/api/demo`);
      if (!response.ok) throw new Error("Backend did not respond");

      setData(await response.json());
      setFileName("Sample financial records");
    } catch {
      setError(
        "Could not connect to LEDGERMIND backend. Check that FastAPI is running."
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (page === "app" && !data) loadDemo();
  }, [page]);

  async function upload(file) {
    if (!file) return;

    setBusy(true);
    setError("");

    try {
      const form = new FormData();
      form.append("file", file);

      const response = await fetch(`${API}/api/analyse`, {
        method: "POST",
        body: form
      });

      const body = await response.json();

      if (!response.ok) {
        throw new Error(body.detail || "Upload failed");
      }

      setData(body);
      setFileName(file.name);
      setNav("Overview");
      setPage("app");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function updateStatus(finding, status) {
    try {
      const response = await fetch(
        `${API}/api/findings/${encodeURIComponent(finding.id)}/status`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ status })
        }
      );

      if (!response.ok) throw new Error();

      setData((old) => ({
        ...old,
        findings: old.findings.map((item) =>
          item.id === finding.id ? { ...item, status } : item
        )
      }));

      setSelected({ ...finding, status });
      setInvestigationDetail((old) => old ? ({ ...old, finding: { ...old.finding, status } }) : old);
    } catch {
      setError("Could not update review status.");
    }
  }


  async function saveInvestigationNote() {
    if (!selected?.id || !noteDraft.trim()) return;

    setNoteBusy(true);
    try {
      const response = await fetch(
        `${API}/api/findings/${encodeURIComponent(selected.id)}/notes`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ note: noteDraft })
        }
      );
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Could not save note.");

      setInvestigationDetail((old) => ({
        ...(old || {}),
        history: body.history || []
      }));
      setNoteDraft("");
    } catch (err) {
      setError(err.message || "Could not save investigation note.");
    } finally {
      setNoteBusy(false);
    }
  }

  const findings = data?.findings || [];
  const rows = data?.data_preview || [];

  const filtered = useMemo(
    () =>
      findings
        .filter(
          (f) =>
            (filter === "All" || (f.risk_level || f.severity) === filter) &&
            (statusFilter === "All" || (f.status || "Open") === statusFilter) &&
            `${f.title} ${f.vendor_id} ${f.type}`
              .toLowerCase()
              .includes(query.toLowerCase())
        )
        .sort((a, b) => (b.risk_score ?? 0) - (a.risk_score ?? 0)),
    [findings, filter, statusFilter, query]
  );

  const vendors = (data?.vendors || []).map((v) => ({
    name: v.vendor_id,
    amount: v.total_amount ?? v.amount ?? 0,
    riskScore: v.risk_score ?? 0,
    riskLevel: v.risk_level ?? "Low",
    findingCount: v.finding_count ?? 0,
    transactionCount: v.transaction_count ?? 0
  }));

  const uploadButton = () => fileRef.current?.click();

  if (page === "landing") {
    return (
      <Landing
        onLaunch={() => setPage("app")}
        onUpload={uploadButton}
        fileRef={fileRef}
        upload={upload}
        busy={busy}
        error={error}
      />
    );
  }

  return (
    <div className="shell">
      <aside className={`sidebar ${mobile ? "show" : ""}`}>
        <button className="brand" onClick={() => setPage("landing")}>
          <span className="brand-symbol">
            <Fingerprint size={23} />
          </span>
          <span>
            <b>LEDGERMIND</b>
            <small>FINANCIAL INTELLIGENCE</small>
          </span>
        </button>

        <div className="workspace-switch">
          <div className="workspace-avatar">A</div>
          <span>
            <b>ArchVoid Workspace</b>
            <small>Demo environment</small>
          </span>
          <ChevronDown size={15} />
        </div>

        <div className="side-label">WORKSPACE</div>

        {[
          ["Overview", LayoutDashboard],
          ["Data explorer", Database],
          ["Investigations", ShieldAlert],
          ["Vendors", Users]
        ].map(([name, Icon]) => (
          <button
            key={name}
            className={`nav-link ${nav === name ? "active" : ""}`}
            onClick={() => {
              setNav(name);
              setMobile(false);
            }}
          >
            <Icon size={17} />
            {name}
            {name === "Investigations" && (
              <span className="nav-bubble">{findings.length}</span>
            )}
          </button>
        ))}

        <div className="side-label second">DATA MANAGEMENT</div>

        <button className="nav-link" onClick={uploadButton}>
          <CloudUpload size={17} />
          Import records
        </button>

        <div className="sidebar-bottom">
          <span className="online-dot" />
          All systems operational
          <small>Human review enabled</small>
        </div>
      </aside>

      <main className="main-area">
        <header className="appbar">
          <button
            className="mobile-menu"
            onClick={() => setMobile(!mobile)}
          >
            <Menu />
          </button>

          <div className="breadcrumb">
            Workspace <span>/</span> {nav}
          </div>

          <div className="appbar-right">
            <span className="env-chip">
              <span /> SYNTHETIC DEMO
            </span>
            <button className="round-icon">
              <Bell size={17} />
            </button>
            <div className="user-avatar">AV</div>
          </div>
        </header>

        <div className="page-wrap">
          {error && (
            <div className="error-banner">
              <ShieldAlert size={17} />
              {error}
              <button onClick={() => setError("")}>
                <X size={16} />
              </button>
            </div>
          )}

          {loading ? (
            <div className="loading-state">
              <span className="spinner" />
              Preparing financial workspace…
            </div>
          ) : !data ? (
            <div className="empty-state">
              <Database size={28} />
              <h2>No financial dataset loaded</h2>
              <p>Import a CSV or Excel file to begin your analysis.</p>
              <button className="primary-btn" onClick={uploadButton}>
                <Upload size={16} /> Import records
              </button>
            </div>
          ) : (
            <>
              {nav === "Overview" && (
                <Overview
                  data={data}
                  vendors={vendors}
                  findings={findings}
                  onUpload={uploadButton}
                  onNavigate={setNav}
                  onReview={setSelected}
                  onReset={loadDemo}
                  fileName={fileName}
                />
              )}

              {nav === "Data explorer" && (
                <DataExplorer
                  rows={rows}
                  columns={data.columns || []}
                  fileName={fileName}
                  onUpload={uploadButton}
                  onReset={loadDemo}
                />
              )}

              {nav === "Investigations" && (
                <Investigations
                  findings={filtered}
                  allCount={findings.length}
                  query={query}
                  setQuery={setQuery}
                  filter={filter}
                  setFilter={setFilter}
                  statusFilter={statusFilter}
                  setStatusFilter={setStatusFilter}
                  onReview={setSelected}
                />
              )}

              {nav === "Vendors" && (
                <Vendors vendors={vendors} findings={findings} />
              )}
            </>
          )}
        </div>
      </main>

      <input
        ref={fileRef}
        type="file"
        accept=".csv,.xlsx,.xls"
        hidden
        onChange={(e) => upload(e.target.files?.[0])}
      />

      {busy && (
        <div className="busy-toast">
          <span className="spinner" />
          Analysing financial records…
        </div>
      )}

      {selected && (
        <div
          className="modal-backdrop"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setSelected(null);
          }}
        >
          <section className="detail-drawer">
            <div className="drawer-top">
              <div>
                <div className="kicker">INVESTIGATION DETAIL</div>
                <h2>Finding review</h2>
              </div>
              <button
                className="round-icon"
                onClick={() => setSelected(null)}
              >
                <X size={18} />
              </button>
            </div>

            <span className={`priority ${(selected.risk_level || selected.severity || "Low").toLowerCase()}`}>
              {selected.risk_level || selected.severity || "Unrated"} risk
            </span>

            <div className="drawer-risk-card" style={{ margin: "18px 0", padding: 16, border: "1px solid #2c3b51", borderRadius: 12, background: "#111d2d" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                <div>
                  <small style={{ color: "#91a0b5" }}>RISK SCORE</small>
                  <div style={{ fontSize: 30, fontWeight: 750 }}>{selected.risk_score ?? "—"}<small style={{ fontSize: 13, color: "#91a0b5" }}>/100</small></div>
                </div>
                <div style={{ textAlign: "right" }}>
                  <small style={{ color: "#91a0b5" }}>INVESTIGATION PRIORITY</small>
                  <div style={{ fontSize: 22, fontWeight: 700 }}>#{selected.priority_rank ?? "—"}</div>
                </div>
              </div>
              {typeof selected.risk_score === "number" && <div style={{ height: 7, background: "#26364b", borderRadius: 20, marginTop: 12, overflow: "hidden" }}><div style={{ width: `${Math.max(0, Math.min(100, selected.risk_score))}%`, height: "100%", background: selected.risk_score >= 85 ? "#e87979" : selected.risk_score >= 65 ? "#e9a35b" : selected.risk_score >= 40 ? "#d7c06b" : "#65b99a" }} /></div>}
            </div>

            <h3>{selected.title}</h3>
            <p className="drawer-description">{selected.description}</p>

            <div className="drawer-metrics">
              <div>
                <small>VENDOR ID</small>
                <b>{selected.vendor_id}</b>
              </div>
              <div>
                <small>AMOUNT AT RISK</small>
                <b>{money(selected.amount_at_risk)}</b>
              </div>
            </div>

            {selected.score_explanation?.length > 0 && (
              <>
                <h4>Why this score?</h4>
                <ul className="evidence-list">
                  {selected.score_explanation.map((item, index) => (
                    <li key={`score-${index}`}><Activity size={16} />{item}</li>
                  ))}
                </ul>
              </>
            )}

            <h4>Evidence trail</h4>
            <ul className="evidence-list">
              {(selected.evidence || []).map((item, index) => (
                <li key={index}>
                  <CheckCircle2 size={16} />
                  {item}
                </li>
              ))}
            </ul>

            <div className="recommend-box">
              <b>Suggested verification</b>
              <p>{selected.recommendation}</p>
            </div>

            <h4>Related transactions</h4>
            <div className="related-records">
              {(investigationDetail?.related_transactions || []).length ? (
                investigationDetail.related_transactions.slice(0, 8).map((record, index) => (
                  <div key={record.payment_id || index} className="related-record">
                    <div>
                      <b>{record.payment_id || "Transaction"}</b>
                      <small>{record.invoice_number || "No invoice reference"} · {record.payment_date ? String(record.payment_date).slice(0, 10) : "Date unavailable"}</small>
                    </div>
                    <strong>{money(record.payment_amount)}</strong>
                  </div>
                ))
              ) : (
                <p className="drawer-description">No related transaction records are available.</p>
              )}
            </div>

            <h4>Other signals for this vendor</h4>
            <div className="related-records">
              {(investigationDetail?.related_findings || []).length ? (
                investigationDetail.related_findings.map((item) => (
                  <div key={item.id} className="related-record">
                    <div>
                      <b>{item.title}</b>
                      <small>{item.type?.replaceAll("_", " ")} · {item.status || "Open"}</small>
                    </div>
                    <strong>{item.risk_score ?? "—"}/100</strong>
                  </div>
                ))
              ) : (
                <p className="drawer-description">No other findings for this vendor.</p>
              )}
            </div>

            <h4>Analyst notes & activity</h4>
            <textarea
              className="investigation-note-input"
              rows={3}
              maxLength={2000}
              placeholder="Record what you checked, what you found, or what needs follow-up…"
              value={noteDraft}
              onChange={(e) => setNoteDraft(e.target.value)}
            />
            <button
              className="primary-btn"
              type="button"
              disabled={!noteDraft.trim() || noteBusy}
              onClick={saveInvestigationNote}
              style={{ marginTop: 8 }}
            >
              {noteBusy ? "Saving note…" : "Add investigation note"}
            </button>

            <div className="investigation-history">
              {(investigationDetail?.history || []).length ? (
                [...investigationDetail.history].reverse().map((event, index) => (
                  <div className="history-item" key={`${event.timestamp}-${index}`}>
                    <b>{event.event_type}</b>
                    <p>{event.detail}</p>
                    <small>{event.timestamp ? new Date(event.timestamp).toLocaleString("en-IN") : ""}</small>
                  </div>
                ))
              ) : (
                <p className="drawer-description">No notes or status changes recorded yet.</p>
              )}
            </div>

            <label className="status-label">Investigation status</label>
            <select
              value={selected.status}
              onChange={(e) => updateStatus(selected, e.target.value)}
            >
              <option>Open</option>
              <option>Under Review</option>
              <option>Escalated</option>
              <option>Resolved</option>
              <option>False Positive</option>
            </select>

            <div className="human-reminder">
              <ShieldCheck size={17} />
              Findings are screening signals, not proof of fraud. Verify
              original records before taking action.
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

function Landing({ onLaunch, onUpload, fileRef, upload, busy, error }) {
  return (
    <div className="landing">
      <nav className="landing-nav">
        <button className="brand landing-brand" onClick={onLaunch}>
          <span className="brand-symbol">
            <Fingerprint size={23} />
          </span>
          <span>
            <b>LEDGERMIND</b>
            <small>FINANCIAL INTELLIGENCE</small>
          </span>
        </button>

        <div className="landing-links">
          <a href="#platform">Platform</a>
          <a href="#workflow">How it works</a>
          <a href="#trust">Trust & control</a>
        </div>

        <button className="nav-cta" onClick={onLaunch}>
          Open workspace <ArrowUpRight size={16} />
        </button>
      </nav>

      <section className="hero">
        <div className="hero-copy">
          <div className="hero-pill">
            <span /> FINANCIAL OVERSIGHT, WITH CLARITY
          </div>

          <h1>
            See the signals
            <br />
            behind every <em>rupee.</em>
          </h1>

          <p>
            Bring your financial records into one place. Detect unusual
            payment activity, trace the evidence and focus your team on
            what deserves a closer look.
          </p>

          <div className="hero-actions">
            <button className="hero-primary" onClick={onLaunch}>
              Explore workspace <ArrowRight size={17} />
            </button>
            <button
              className="hero-secondary"
              onClick={() =>
                document
                  .getElementById("workflow")
                  ?.scrollIntoView({ behavior: "smooth" })
              }
            >
              See how it works
            </button>
          </div>

          <div className="hero-proof">
            <span>
              <ShieldCheck size={16} /> Evidence-led analysis
            </span>
            <span>
              <Fingerprint size={16} /> Human-reviewed decisions
            </span>
          </div>
        </div>

        <div className="hero-visual">
          <div className="visual-glow" />

          <div className="mock-window">
            <div className="mock-top">
              <div className="mock-dots">
                <i />
                <i />
                <i />
              </div>
              <span>LEDGERMIND / OVERVIEW</span>
              <span className="mock-live">LIVE PREVIEW</span>
            </div>

            <div className="mock-body">
              <div className="mock-head">
                <div>
                  <small>FINANCIAL SNAPSHOT</small>
                  <b>Risk overview</b>
                </div>
                <span>DEC 2026</span>
              </div>

              <div className="mock-stats">
                <div>
                  <small>PAYMENTS REVIEWED</small>
                  <b>1,284</b>
                  <em>Across 42 vendors</em>
                </div>
                <div>
                  <small>NEEDS ATTENTION</small>
                  <b className="warm">08</b>
                  <em>Potential findings</em>
                </div>
              </div>

              <div className="mock-chart-head">
                <b>Payment activity</b>
                <small>LAST 7 PERIODS</small>
              </div>

              <div className="mock-chart">
                <div className="chart-grid" />
                <svg viewBox="0 0 420 125" preserveAspectRatio="none">
                  <defs>
                    <linearGradient id="fill" x1="0" x2="0" y1="0" y2="1">
                      <stop offset="0" stopColor="#8da6ff" stopOpacity=".28" />
                      <stop offset="1" stopColor="#8da6ff" stopOpacity="0" />
                    </linearGradient>
                  </defs>
                  <path
                    d="M0 92 C30 78 42 87 65 70 S102 74 125 55 S165 74 190 51 S230 55 250 40 S290 61 315 32 S360 48 390 20 L420 25 L420 125 L0 125Z"
                    fill="url(#fill)"
                  />
                  <path
                    d="M0 92 C30 78 42 87 65 70 S102 74 125 55 S165 74 190 51 S230 55 250 40 S290 61 315 32 S360 48 390 20 L420 25"
                    fill="none"
                    stroke="#9badff"
                    strokeWidth="2.5"
                  />
                </svg>
              </div>

              <div className="mock-alert">
                <ShieldAlert size={17} />
                <span>
                  <b>Potential duplicate payment</b>
                  <small>Vendor V-018 · ₹24,500 requires review</small>
                </span>
                <ArrowUpRight size={16} />
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="landing-strip" id="platform">
        <span>BUILT FOR FINANCIAL CLARITY</span>
        <b>Payments</b>
        <b>Invoices</b>
        <b>Purchase orders</b>
        <b>Vendor activity</b>
      </section>

      <section className="feature-section">
        <div className="section-heading">
          <div className="kicker">THE PLATFORM</div>
          <h2>From scattered records to clearer decisions.</h2>
          <p>
            A structured workspace to identify unusual financial activity
            and investigate it with evidence.
          </p>
        </div>

        <div className="feature-grid">
          <Feature
            icon={FileSpreadsheet}
            n="01"
            title="Bring records together"
            desc="Import financial spreadsheets and inspect the underlying transaction data."
          />
          <Feature
            icon={Activity}
            n="02"
            title="Identify unusual activity"
            desc="Screen payments and vendor patterns for potential discrepancies."
          />
          <Feature
            icon={Search}
            n="03"
            title="Trace the evidence"
            desc="Understand which records contributed to each investigation signal."
          />
          <Feature
            icon={ShieldCheck}
            n="04"
            title="Keep humans in control"
            desc="Review findings and verify source documents before making decisions."
          />
        </div>
      </section>

      <section className="workflow-section" id="workflow">
        <div className="section-heading">
          <div className="kicker">HOW IT WORKS</div>
          <h2>A clearer path through financial data.</h2>
        </div>

        <div className="steps-grid">
          <Step n="01" title="Upload" desc="Import your CSV or Excel records." />
          <Step n="02" title="Analyse" desc="Screen the data for unusual patterns." />
          <Step n="03" title="Investigate" desc="Review evidence and potential exposure." />
          <Step n="04" title="Verify" desc="Make decisions with human oversight." />
        </div>
      </section>

      <section className="trust-section" id="trust">
        <div>
          <div className="kicker">RESPONSIBLE FINANCIAL INTELLIGENCE</div>
          <h2>A signal is a starting point. Not a verdict.</h2>
          <p>
            LEDGERMIND helps teams prioritise financial records for review.
            It does not independently declare fraud or authorise payments.
          </p>
        </div>
        <div className="trust-icon">
          <ShieldCheck size={46} />
        </div>
      </section>

      <footer className="landing-footer">
        <span>LEDGERMIND · ARCHVOID</span>
        <small>© 2026 ArchVoid · Prototype</small>
      </footer>

      <input
        ref={fileRef}
        type="file"
        accept=".csv,.xlsx,.xls"
        hidden
        onChange={(e) => upload(e.target.files?.[0])}
      />

      {error && <div className="landing-error">{error}</div>}

      {busy && (
        <div className="busy-toast">
          <span className="spinner" /> Analysing financial records…
        </div>
      )}
    </div>
  );
}

function Feature({ icon: Icon, n, title, desc }) {
  return (
    <article className="feature-card">
      <div className="feature-top">
        <span><Icon size={20} /></span>
        <small>{n}</small>
      </div>
      <h3>{title}</h3>
      <p>{desc}</p>
    </article>
  );
}

function Step({ n, title, desc }) {
  return (
    <div className="step">
      <span>{n}</span>
      <div>
        <b>{title}</b>
        <p>{desc}</p>
      </div>
    </div>
  );
}

function PageHeader({ eyebrow, title, desc, actions }) {
  return (
    <div className="page-heading">
      <div>
        <div className="kicker">{eyebrow}</div>
        <h1>{title}</h1>
        <p>{desc}</p>
      </div>
      {actions && <div className="heading-actions">{actions}</div>}
    </div>
  );
}

function Overview({
  data, vendors, findings, onUpload, onNavigate,
  onReview, onReset, fileName
}) {
  const summary = data.summary || {};
  const paymentCount = summary.total_transactions ?? summary.payments ?? 0;
  const paymentVolume = summary.total_amount ?? summary.total_processed ?? 0;
  const vendorCount = summary.total_vendors ?? summary.vendors ?? vendors.length;
  const findingCount = summary.total_findings ?? summary.findings ?? findings.length;
  const highCount = summary.high_risk_findings ?? summary.high_risk ?? 0;
  const riskBreakdown = data.risk_breakdown || {};
  const criticalCount = riskBreakdown.Critical ?? findings.filter((f) => f.risk_level === "Critical").length;
  const highOnlyCount = riskBreakdown.High ?? findings.filter((f) => f.risk_level === "High").length;
  const mediumCount = riskBreakdown.Medium ?? summary.medium_risk ?? findings.filter((f) => f.risk_level === "Medium").length;
  const lowCount = riskBreakdown.Low ?? findings.filter((f) => f.risk_level === "Low").length;

  return (
    <>
      <PageHeader
        eyebrow="FINANCIAL RISK MONITORING"
        title="Financial overview"
        desc="A clear view of payment activity, potential exposure and investigations."
        actions={
          <>
            <button className="secondary-btn" onClick={onReset}>
              <RefreshCw size={15} /> Reset demo
            </button>
            <button className="primary-btn" onClick={onUpload}>
              <Upload size={15} /> Import records
            </button>
          </>
        }
      />

      <div className="source-line">
        <span className="source-dot" />
        Analysing <b>{fileName}</b>
        <span>·</span>
        {Number(paymentCount).toLocaleString("en-IN")} payment records
      </div>

      <div className="metric-grid">
        <Metric icon={Wallet} label="Total payment volume" value={money(paymentVolume)} note="Across uploaded records" />
        <Metric icon={FileSpreadsheet} label="Payments analysed" value={Number(paymentCount).toLocaleString("en-IN")} note={`${vendorCount} unique vendors`} />
        <Metric icon={ShieldAlert} label="Potential findings" value={findingCount} note={`${highCount} high / critical risk signals`} tone="amber" />
        <Metric icon={Activity} label="Potential exposure" value={money(summary.amount_at_risk)} note="Not confirmed financial loss" tone="red" />
      </div>

      <div className="overview-grid">
        <section className="surface-panel chart-panel">
          <div className="panel-heading">
            <div>
              <h2>Vendor payment distribution</h2>
              <p>Highest payment totals in the current dataset</p>
            </div>
            <span className="soft-tag">BY VENDOR</span>
          </div>

          <div className="large-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={vendors} margin={{ top: 12, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#202c3e" vertical={false} />
                <XAxis dataKey="name" tick={{ fill: "#8593a8", fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis tickFormatter={shortMoney} tick={{ fill: "#8593a8", fontSize: 10 }} axisLine={false} tickLine={false} width={48} />
                <Tooltip formatter={(value) => money(value)} contentStyle={{ background: "#111d2d", border: "1px solid #2c3b51", borderRadius: 10, color: "#f4f6fb" }} />
                <Bar dataKey="amount" fill="#8199f4" radius={[5, 5, 0, 0]} maxBarSize={42} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="surface-panel risk-panel">
          <div className="panel-heading">
            <div>
              <h2>Risk distribution</h2>
              <p>Findings grouped by calculated risk level</p>
            </div>
            <ShieldCheck size={19} />
          </div>

          <RiskLine label="Critical" count={criticalCount} total={Math.max(findings.length, 1)} color="#e87979" />
          <RiskLine label="High" count={highOnlyCount} total={Math.max(findings.length, 1)} color="#e9a35b" />
          <RiskLine label="Medium" count={mediumCount} total={Math.max(findings.length, 1)} color="#d7c06b" />
          <RiskLine label="Low" count={lowCount} total={Math.max(findings.length, 1)} color="#65b99a" />

          <div className="human-callout">
            <ShieldCheck size={19} />
            <div>
              <b>Human verification required</b>
              <small>An anomaly is a signal to investigate, not proof of fraud.</small>
            </div>
          </div>
        </section>
      </div>

      <section className="surface-panel recent-panel">
        <div className="panel-heading">
          <div>
            <h2>Recent investigation signals</h2>
            <p>Start with the findings that need attention</p>
          </div>
          <button className="text-action" onClick={() => onNavigate("Investigations")}>
            View all findings <ArrowRight size={15} />
          </button>
        </div>

        {findings.slice(0, 4).map((finding) => (
          <FindingRow key={finding.id} f={finding} onReview={onReview} />
        ))}

        {!findings.length && <div className="no-findings">No potential findings in this dataset.</div>}
      </section>

      <div className="disclaimer">
        <Shield size={16} />
        LEDGERMIND provides screening signals. Verify source documents and bank records before concluding that a discrepancy or fraud occurred.
      </div>
    </>
  );
}

function Metric({ icon: Icon, label, value, note, tone }) {
  return (
    <div className="metric-card">
      <div className="metric-top">
        <span>{label}</span>
        <span className={`metric-icon ${tone || ""}`}>
          <Icon size={18} />
        </span>
      </div>
      <strong>{value}</strong>
      <small>{note}</small>
    </div>
  );
}

function RiskLine({ label, count, total, color }) {
  return (
    <div className="risk-line">
      <div><span>{label}</span><b>{count}</b></div>
      <div className="risk-track">
        <i style={{ width: `${(count / total) * 100}%`, background: color }} />
      </div>
    </div>
  );
}

function FindingRow({ f, onReview }) {
  return (
    <div className="finding-row">
      <div className="finding-mark"><ShieldAlert size={17} /></div>
      <div className="finding-main">
        <b>{f.title}</b>
        <small>{f.vendor_id} · {f.type.replaceAll("_", " ")} · Priority #{f.priority_rank ?? "—"}</small>
      </div>
      <span className={`priority ${(f.risk_level || f.severity || "Low").toLowerCase()}`}>{f.risk_level || f.severity || "Unrated"}</span>
      <span className="finding-score" style={{ minWidth: 76, textAlign: "center", fontWeight: 700, color: f.risk_score >= 85 ? "#e87979" : f.risk_score >= 65 ? "#e9a35b" : f.risk_score >= 40 ? "#d7c06b" : "#65b99a" }}>{f.risk_score ?? "—"}<small style={{ color: "#8593a8", fontWeight: 500 }}>/100</small></span>
      <strong className="finding-amount">{money(f.amount_at_risk)}</strong>
      <button className="row-action" onClick={() => onReview(f)}>
        Review <ArrowUpRight size={14} />
      </button>
    </div>
  );
}


function DataExplorer({ rows, columns, fileName, onUpload, onReset }) {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [records, setRecords] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const pageSize = 8;

  useEffect(() => {
    const controller = new AbortController();

    async function fetchRecords() {
      setLoading(true);
      setError("");

      try {
        const params = new URLSearchParams({
          offset: String(page * pageSize),
          limit: String(pageSize),
          search: search.trim()
        });

        const response = await fetch(
          `${API}/api/records?${params.toString()}`,
          { signal: controller.signal }
        );

        if (!response.ok) {
          throw new Error("Unable to load payment records.");
        }

        const result = await response.json();

        setRecords(result.records || []);
        setTotal(result.total || 0);
      } catch (err) {
        if (err.name !== "AbortError") {
          setError(err.message || "Something went wrong.");
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    fetchRecords();

    return () => controller.abort();
  }, [search, page, rows]);

  const pages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <>
      <PageHeader
        eyebrow="DATA MANAGEMENT"
        title="Data explorer"
        desc="Inspect and search the complete financial dataset powering your investigation."
        actions={
          <>
            <button
              className="secondary-btn"
              onClick={() => {
                setSearch("");
                setPage(0);
                onReset();
              }}
            >
              <RefreshCw size={15} /> Load sample
            </button>

            <button className="primary-btn" onClick={onUpload}>
              <Upload size={15} /> Import file
            </button>
          </>
        }
      />

      <div className="data-file-card">
        <div className="file-icon">
          <FileSpreadsheet size={21} />
        </div>

        <div>
          <b>{fileName || "Financial dataset"}</b>
          <small>
            {total} records · {columns.length} columns · CSV / Excel
          </small>
        </div>

        <span className="validated">
          <CheckCircle2 size={14} /> Loaded
        </span>
      </div>

      <section className="surface-panel data-panel">
        <div className="data-toolbar">
          <div>
            <h2>Payment records</h2>
            <p>
              Search and inspect records from the complete uploaded dataset.
            </p>
          </div>

          <div className="table-search">
            <Search size={15} />
            <input
              placeholder="Search records…"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(0);
              }}
            />
          </div>
        </div>

        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                {columns.map((column) => (
                  <th key={column}>
                    {column.replaceAll("_", " ")}
                  </th>
                ))}
              </tr>
            </thead>

            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={Math.max(columns.length, 1)} className="empty-cell">
                    Loading financial records...
                  </td>
                </tr>
              ) : error ? (
                <tr>
                  <td colSpan={Math.max(columns.length, 1)} className="empty-cell">
                    {error}
                  </td>
                </tr>
              ) : records.length ? (
                records.map((row, index) => (
                  <tr key={row.payment_id || index}>
                    {columns.map((column) => (
                      <td key={column}>
                        {row[column] == null || row[column] === ""
                          ? "—"
                          : column.includes("amount") || column === "po_amount"
                          ? money(row[column])
                          : String(row[column])}
                      </td>
                    ))}
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={Math.max(columns.length, 1)} className="empty-cell">
                    No matching records found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="table-pagination">
          <span>
            Showing {total === 0 ? 0 : page * pageSize + 1}
            {" – "}
            {Math.min((page + 1) * pageSize, total)}
            {" of "}
            {total} records
          </span>

          <div>
            <button
              disabled={page === 0 || loading}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
            >
              <ChevronLeft size={15} />
            </button>

            <span>{page + 1} / {pages}</span>

            <button
              disabled={page >= pages - 1 || loading}
              onClick={() => setPage((p) => p + 1)}
            >
              <ChevronRight size={15} />
            </button>
          </div>
        </div>
      </section>

      <div className="info-callout">
        <Sparkles size={17} />
        <span>
          <b>Investigation insight:</b> Use the investigation queue to inspect
          suspicious records, supporting evidence and recommended verification steps.
        </span>
      </div>
    </>
  );
}


function Investigations({
  findings, allCount, query, setQuery,
  filter, setFilter, statusFilter, setStatusFilter, onReview
}) {
  return (
    <>
      <PageHeader
        eyebrow="INVESTIGATION CENTRE"
        title="Investigation queue"
        desc="Review potential discrepancies, inspect supporting evidence and track outcomes."
        actions={<span className="result-count">{allCount} total signals</span>}
      />

      <section className="surface-panel investigation-panel">
        <div className="investigation-toolbar">
          <div className="table-search wide">
            <Search size={16} />
            <input
              placeholder="Search by finding, vendor or type…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>

          <div className="select-filter">
            <Filter size={15} />
            <select value={filter} onChange={(e) => setFilter(e.target.value)}>
              <option>All</option>
              <option>Critical</option>
              <option>High</option>
              <option>Medium</option>
              <option>Low</option>
            </select>
          </div>

          <div className="select-filter">
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option>All</option>
              <option>Open</option>
              <option>Under Review</option>
              <option>Escalated</option>
              <option>Resolved</option>
              <option>False Positive</option>
            </select>
          </div>
        </div>

        <div className="investigation-list">
          {findings.map((finding) => (
            <FindingRow key={finding.id} f={finding} onReview={onReview} />
          ))}
          {!findings.length && <div className="no-findings">No findings match your filters.</div>}
        </div>
      </section>

      <div className="disclaimer">
        <Shield size={16} />
        A finding is a screening signal. It is not a determination of fraud or confirmed loss.
      </div>
    </>
  );
}

function Vendors({ vendors, findings }) {
  return (
    <>
      <PageHeader
        eyebrow="THIRD-PARTY OVERSIGHT"
        title="Vendor analysis"
        desc="Compare payment volume across vendors and identify where review signals are concentrated."
      />

      <div className="vendor-grid">
        {vendors.map((vendor) => {
          const vendorFindings = findings.filter(
            (finding) => finding.vendor_id === vendor.name
          );

          return (
            <div className="vendor-card" key={vendor.name}>
              <div className="vendor-avatar">{vendor.name.slice(-2)}</div>
              <div className="vendor-name">
                <b>{vendor.name}</b>
                <small>Vendor record</small>
              </div>
              <strong>{money(vendor.amount)}</strong>
              <div className="vendor-foot">
                <span>{vendor.transactionCount} payments · {vendorFindings.length} signals</span>
                <span className={vendorFindings.length ? "vendor-flag" : "vendor-clear"}>
                  {vendor.riskLevel} risk · {vendor.riskScore}/100
                </span>
              </div>
            </div>
          );
        })}
      </div>

      {!vendors.length && <div className="empty-state">No vendor records available.</div>}
    </>
  );
}

createRoot(document.getElementById("root")).render(<App />);
