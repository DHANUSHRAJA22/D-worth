"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { useDashboard } from "@/components/dashboard/DashboardContext";
import { TiltSurface } from "@/components/ui/TiltSurface";
import { API_BASE, readCsrfCookie } from "@/lib/api";
import { formatCompactInr, formatInr as rawFormatInr, humanize } from "@/lib/format";

type TabId =
  | "liquidity"
  | "twin"
  | "truth"
  | "journal"
  | "exposure"
  | "timemachine"
  | "immune"
  | "documents"
  | "assistant"
  | "passport";

const TABS: { id: TabId; label: string }[] = [
  { id: "liquidity", label: "Liquidity" },
  { id: "twin", label: "Digital Twin" },
  { id: "truth", label: "Truth & Recon" },
  { id: "journal", label: "Journal" },
  { id: "exposure", label: "Exposure" },
  { id: "timemachine", label: "Time Machine" },
  { id: "immune", label: "Immune System" },
  { id: "documents", label: "Offer Docs" },
  { id: "assistant", label: "AI Assistant" },
  { id: "passport", label: "Passport & Tiers" },
];

async function reqJson<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {};
  if (!(init?.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  const csrf = readCsrfCookie();
  if (csrf) headers["X-CSRF-Token"] = csrf;
  const res = await fetch(`${API_BASE}/decisions${path}`, {
    ...init,
    credentials: "include",
    headers: { ...headers, ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      msg = body?.error?.message ?? msg;
    } catch {
      // ignore non-json
    }
    throw new Error(msg);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export default function DecisionLabPage() {
  const { amountsHidden } = useDashboard();
  const formatInr = (value: string) => (amountsHidden ? "••••" : rawFormatInr(value));
  const [tab, setTab] = useState<TabId>("liquidity");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // M2 Liquidity
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [liq, setLiq] = useState<any>(null);
  const [liqForm, setLiqForm] = useState({ cash_today: "0", emergency_reserve: "0", reserved_for_goals: "0", monthly_essential_expenses: "30000", payday_of_month: "1" });

  // M3 Scenarios
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [scenarios, setScenarios] = useState<any[]>([]);
  const [scName, setScName] = useState("Car + Career Break");
  const [scCash, setScCash] = useState("1500000");
  const [scInc, setScInc] = useState("120000");
  const [scEss, setScEss] = useState("40000");
  const [scCar, setScCar] = useState("1200000");

  // M1 Reconciliation
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [recon, setRecon] = useState<any>(null);
  const [reconKind, setReconKind] = useState("bank_statement");

  // M4 Journal & Rehearsal
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [journal, setJournal] = useState<any[]>([]);
  const [jTitle, setJTitle] = useState("");
  const [jReason, setJReason] = useState("");
  const [rehearsalCost, setRehearsalCost] = useState("15000");
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [rehearsalOut, setRehearsalOut] = useState<any>(null);

  // M5 Exposure
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [exposure, setExposure] = useState<any>(null);
  const [employerName, setEmployerName] = useState("");
  const [employerSector, setEmployerSector] = useState("");

  // M6 Time Machine
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [tmOut, setTmOut] = useState<any>(null);

  // M7 Immune
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [immune, setImmune] = useState<any>(null);

  // M8 Documents
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [docs, setDocs] = useState<any[]>([]);
  const [docType, setDocType] = useState("loan_offer");

  // M9-10 Assistant
  const [question, setQuestion] = useState("Can I buy a 12 lakh car in June and take a career break in September?");
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [assistantOut, setAssistantOut] = useState<any>(null);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [aiCfg, setAiCfg] = useState<any>(null);

  // M11-12 Passport & Entitlements
  const [redactExport, setRedactExport] = useState(true);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [passportOut, setPassportOut] = useState<any>(null);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [entitlements, setEntitlements] = useState<any>(null);

  const loadTab = useCallback(async (target: TabId) => {
    setErrorMsg(null);
    try {
      if (target === "liquidity") {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const d = await reqJson<any>("/liquidity");
        setLiq(d);
        setLiqForm({
          cash_today: d.assumptions.cash_today,
          emergency_reserve: d.assumptions.emergency_reserve,
          reserved_for_goals: d.assumptions.reserved_for_goals,
          monthly_essential_expenses: d.assumptions.monthly_essential_expenses,
          payday_of_month: String(d.assumptions.payday_of_month),
        });
      } else if (target === "twin") {
        setScenarios(await reqJson("/scenarios"));
      } else if (target === "truth") {
        setRecon(await reqJson("/reconciliation"));
      } else if (target === "journal") {
        setJournal(await reqJson("/journal"));
      } else if (target === "exposure") {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const e = await reqJson<any>("/exposure");
        setExposure(e);
        setEmployerName(e.employment_exposure.employer_name ?? "");
        setEmployerSector(e.employment_exposure.employer_sector ?? "");
      } else if (target === "immune") {
        setImmune(await reqJson("/immune"));
      } else if (target === "documents") {
        setDocs(await reqJson("/documents"));
      } else if (target === "assistant") {
        setAiCfg(await reqJson("/assistant/config"));
      } else if (target === "passport") {
        setEntitlements(await reqJson("/entitlements"));
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load data.");
    }
  }, []);

  useEffect(() => {
    void loadTab(tab);
  }, [tab, loadTab]);

  async function saveLiquidity(e: FormEvent) {
    e.preventDefault();
    setStatusMsg(null);
    try {
      const updated = await reqJson("/liquidity/assumptions", {
        method: "PUT",
        body: JSON.stringify({ ...liqForm, payday_of_month: Number(liqForm.payday_of_month) }),
      });
      setLiq(updated);
      setStatusMsg("Liquidity assumptions updated.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not save assumptions.");
    }
  }

  async function runScenario(e: FormEvent) {
    e.preventDefault();
    setStatusMsg(null);
    try {
      await reqJson("/scenarios", {
        method: "POST",
        body: JSON.stringify({
          name: scName,
          horizon_months: 12,
          assumptions: {
            starting_cash: scCash,
            starting_investments: "500000",
            starting_debt: "0",
            monthly_income: scInc,
            monthly_essential: scEss,
            monthly_lifestyle: "15000",
            monthly_sip: "20000",
            monthly_emi: "0",
            reserve_rule_months: 6,
          },
          events: [
            { type: "car_purchase", month: 6, amount: scCar },
            { type: "job_loss", month: 9, duration_months: 3 },
          ],
        }),
      });
      setStatusMsg("Isolated scenario saved without touching real records.");
      await loadTab("twin");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Scenario failed.");
    }
  }

  async function handleCsvUpload(file: File) {
    setStatusMsg(null);
    const fd = new FormData();
    fd.append("source_kind", reconKind);
    fd.append("file", file);
    try {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const res = await reqJson<any>("/reconciliation/upload", { method: "POST", body: fd });
      setStatusMsg(res.message);
      await loadTab("truth");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Upload failed.");
    }
  }

  async function handleDocUpload(file: File) {
    setStatusMsg(null);
    const fd = new FormData();
    fd.append("doc_type", docType);
    fd.append("file", file);
    try {
      await reqJson("/documents/analyze", { method: "POST", body: fd });
      setStatusMsg("Document analyzed. Review extracted claims before confirming.");
      await loadTab("documents");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Analysis failed.");
    }
  }

  async function handleAsk(e: FormEvent) {
    e.preventDefault();
    try {
      const res = await reqJson("/assistant/ask", {
        method: "POST",
        body: JSON.stringify({ question }),
      });
      setAssistantOut(res);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Assistant query failed.");
    }
  }

  async function handleExportPassport(fmt: "json" | "csv") {
    try {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const res = await reqJson<any>(`/passport/export?format=${fmt}&redact=${redactExport}`);
      setPassportOut(res);
      setStatusMsg(`Exported ${res.record_count} record(s) (SHA-256: ${res.sha256.slice(0, 12)}…).`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Export failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="dw-display text-3xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">
          Decision Lab
        </h1>
        <p className="mt-1 text-sm text-[var(--dw-muted)]">
          Evidence reconciliation, liquidity survival, digital-twin scenarios, offer analysis, read-only assistant, and portable data passport.
        </p>
      </div>

      <nav className="flex gap-1 overflow-x-auto rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-1">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => {
              setStatusMsg(null);
              setTab(t.id);
            }}
            className={`shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
              tab === t.id
                ? "bg-[var(--dw-accent-soft)] text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
                : "text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)] hover:text-[var(--dw-ink)]"
            }`}
          >
            {t.label}
          </button>
        ))}
      </nav>

      {statusMsg ? (
        <div className="rounded-lg border border-[var(--dw-accent)]/40 bg-[var(--dw-accent-soft)] px-4 py-2 text-xs font-medium text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]">
          {statusMsg}
        </div>
      ) : null}
      {errorMsg ? (
        <div className="rounded-lg border border-red-300 bg-red-50 px-4 py-2 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300">
          {errorMsg}
        </div>
      ) : null}

      {/* M2 — LIQUIDITY */}
      {tab === "liquidity" && liq ? (
        <div className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { label: "Available today", val: liq.buckets.today },
              { label: "Within 7 days", val: liq.buckets.within_7d },
              { label: "Within 30 days", val: liq.buckets.within_30d },
              { label: "Safe-to-spend", val: liq.safe_to_spend, sub: `Until ${liq.next_payday} (${liq.days_to_payday}d)` },
            ].map((b) => (
              <TiltSurface key={b.label} intensity={4} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
                <p className="text-xs text-[var(--dw-muted)]">{b.label}</p>
                <p className="dw-money mt-1 dw-display text-2xl font-semibold tabular-nums text-slate-900 dark:text-slate-50">
                  {formatInr(b.val)}
                </p>
                {b.sub ? <p className="mt-1 text-[11px] text-[var(--dw-muted)]">{b.sub}</p> : null}
              </TiltSurface>
            ))}
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <section className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
              <h2 className="dw-display text-lg font-semibold">Deductions & matched commitments</h2>
              <div className="mt-3 space-y-1.5 text-xs">
                {liq.deductions.map((d: { label: string; amount: string }) => (
                  <div key={d.label} className="flex justify-between border-b border-[var(--dw-border-color)] py-1.5">
                    <span className="text-[var(--dw-muted)]">{d.label}</span>
                    <span className="dw-money font-medium tabular-nums">{formatInr(d.amount)}</span>
                  </div>
                ))}
              </div>
              <h3 className="mt-4 text-xs font-semibold text-[var(--dw-ink)]">Smart Commitment matching</h3>
              <div className="mt-2 space-y-1.5 text-xs">
                {liq.commitments.length === 0 ? (
                  <p className="text-[var(--dw-muted)]">No active EMIs or card dues detected.</p>
                ) : (
                  liq.commitments.map((c: { title: string; amount: string; status: string }, i: number) => (
                    <div key={i} className="flex items-center justify-between">
                      <span>{c.title}</span>
                      <span className="dw-money tabular-nums">
                        {formatInr(c.amount)}{" "}
                        <span className="ml-1 rounded bg-[var(--dw-surface-subtle)] px-1.5 py-0.5 text-[10px]">
                          {c.status === "paid_matched" ? "Paid (excluded)" : "Upcoming"}
                        </span>
                      </span>
                    </div>
                  ))
                )}
              </div>
            </section>

            <form onSubmit={saveLiquidity} className="space-y-3 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
              <h2 className="dw-display text-lg font-semibold">Review assumptions</h2>
              <div className="grid gap-3 sm:grid-cols-2 text-xs">
                {[
                  { key: "cash_today", label: "Cash available today (₹)" },
                  { key: "emergency_reserve", label: "Emergency reserve (₹)" },
                  { key: "reserved_for_goals", label: "Reserved for goals (₹)" },
                  { key: "monthly_essential_expenses", label: "Monthly essentials (₹)" },
                  { key: "payday_of_month", label: "Payday (1–31)" },
                ].map((f) => (
                  <label key={f.key} className="block">
                    <span className="text-[var(--dw-muted)]">{f.label}</span>
                    <input
                      type="number"
                      value={liqForm[f.key as keyof typeof liqForm]}
                      onChange={(e) => setLiqForm((prev) => ({ ...prev, [f.key]: e.target.value }))}
                      className="mt-1 w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-1.5 tabular-nums"
                    />
                  </label>
                ))}
              </div>
              <button type="submit" className="rounded-lg bg-[var(--dw-accent)] px-4 py-2 text-xs font-semibold text-white">
                Save liquidity assumptions
              </button>
            </form>
          </div>
        </div>
      ) : null}

      {/* M3 — DIGITAL TWIN */}
      {tab === "twin" ? (
        <div className="space-y-5">
          <form onSubmit={runScenario} className="grid gap-3 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 sm:grid-cols-5">
            <input value={scName} onChange={(e) => setScName(e.target.value)} placeholder="Scenario name" className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs sm:col-span-2" />
            <input type="number" value={scCash} onChange={(e) => setScCash(e.target.value)} placeholder="Starting cash" className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs tabular-nums" />
            <input type="number" value={scCar} onChange={(e) => setScCar(e.target.value)} placeholder="Car cost (₹)" className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs tabular-nums" />
            <button type="submit" className="rounded-lg bg-[var(--dw-accent)] px-4 py-2 text-xs font-semibold text-white">Run & save</button>
            <input type="number" value={scInc} onChange={(e) => setScInc(e.target.value)} placeholder="Monthly income" className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs tabular-nums" />
            <input type="number" value={scEss} onChange={(e) => setScEss(e.target.value)} placeholder="Monthly essentials" className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs tabular-nums" />
          </form>

          {scenarios.map((s) => (
            <section key={s.id} className="min-w-0 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="dw-display text-lg font-semibold">{s.name}</h2>
                  <p className="text-xs text-[var(--dw-muted)]">
                    Version {s.calc_version} · Lowest cash:{" "}
                    <span className="dw-money">{formatInr(s.results.lowest_cash_balance)}</span> ·{" "}
                    {s.results.first_breach_month
                      ? `Reserve breached in month ${s.results.first_breach_month}`
                      : "Reserve maintained"}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => void reqJson(`/scenarios/${s.id}`, { method: "DELETE" }).then(() => loadTab("twin"))}
                  className="text-xs text-red-600 hover:underline dark:text-red-400"
                >
                  Delete
                </button>
              </div>
              <div className="mt-4 h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={s.results.months.map((m: { month: number; cash_balance: string; net_worth: string }) => ({ month: `M${m.month}`, cash: Number(m.cash_balance), netWorth: Number(m.net_worth) }))}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--dw-border-color)" vertical={false} />
                    <XAxis dataKey="month" tick={{ fontSize: 10, fill: "var(--dw-muted)" }} />
                    <YAxis tickFormatter={(v) => formatCompactInr(String(v))} tick={{ fontSize: 10, fill: "var(--dw-muted)" }} width={56} />
                    <Tooltip formatter={(val: unknown) => formatInr(String(Number(val ?? 0).toFixed(2)))} contentStyle={{ backgroundColor: "var(--dw-surface)", border: "1px solid var(--dw-border-color)", borderRadius: "8px", fontSize: "12px" }} />
                    <Area type="monotone" dataKey="cash" name="Cash balance" stroke="#D4AC54" fill="rgba(212,172,84,0.18)" />
                    <Area type="monotone" dataKey="netWorth" name="Net worth" stroke="#16805F" fill="rgba(22,128,95,0.18)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </section>
          ))}
        </div>
      ) : null}

      {/* M1 — TRUTH & RECON */}
      {tab === "truth" ? (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
            <select value={reconKind} onChange={(e) => setReconKind(e.target.value)} className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-1.5 text-xs">
              <option value="bank_statement">Bank statement CSV</option>
              <option value="broker_csv">Broker CSV</option>
              <option value="cas">CAS extract CSV</option>
            </select>
            <input type="file" accept=".csv,text/csv" onChange={(e) => { const f = e.target.files?.[0]; if (f) void handleCsvUpload(f); }} className="text-xs text-[var(--dw-muted)]" />
          </div>
          {recon ? (
            <section className="overflow-x-auto rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
              <h2 className="dw-display text-lg font-semibold">Evidence history ({recon.batches.length} batches)</h2>
              <div className="mt-3 space-y-2 text-xs">
                {recon.items.length === 0 ? (
                  <p className="text-[var(--dw-muted)]">Upload a CSV statement to reconcile against your recorded ledger without silent overwrites.</p>
                ) : (
                  recon.items.slice(0, 25).map((i: { id: string; symbol_or_merchant: string; tx_date: string; amount: string; match_status: string; resolution: string; difference_note: string }) => (
                    <div key={i.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--dw-border-color)] pb-2">
                      <div>
                        <span className="font-medium">{i.symbol_or_merchant || "Entry"}</span> · {i.tx_date} ·{" "}
                        <span className="dw-money">{i.amount ? formatInr(i.amount) : "—"}</span>
                        <span className="ml-2 rounded bg-[var(--dw-surface-subtle)] px-1.5 py-0.5 text-[10px]">{humanize(i.match_status)}</span>
                        {i.difference_note ? <p className="text-[11px] text-[var(--dw-muted)]">{i.difference_note}</p> : null}
                      </div>
                      <div className="flex gap-1.5">
                        <button type="button" onClick={() => void reqJson(`/reconciliation/items/${i.id}`, { method: "PATCH", body: JSON.stringify({ resolution: "confirmed" }) }).then(() => loadTab("truth"))} className="rounded border border-[var(--dw-border-color)] px-2 py-0.5 text-[11px]">Confirm</button>
                        <button type="button" onClick={() => void reqJson(`/reconciliation/items/${i.id}`, { method: "PATCH", body: JSON.stringify({ resolution: "dismissed" }) }).then(() => loadTab("truth"))} className="rounded border border-[var(--dw-border-color)] px-2 py-0.5 text-[11px]">Dismiss</button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </section>
          ) : null}
        </div>
      ) : null}

      {/* M4 — JOURNAL & REHEARSAL */}
      {tab === "journal" ? (
        <div className="grid gap-5 lg:grid-cols-2">
          <form onSubmit={(e) => { e.preventDefault(); void reqJson("/journal", { method: "POST", body: JSON.stringify({ title: jTitle, reason: jReason }) }).then(() => { setJTitle(""); setJReason(""); return loadTab("journal"); }); }} className="space-y-3 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
            <h2 className="dw-display text-lg font-semibold">Record decision</h2>
            <input required value={jTitle} onChange={(e) => setJTitle(e.target.value)} placeholder="Decision title" className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs" />
            <textarea required rows={2} value={jReason} onChange={(e) => setJReason(e.target.value)} placeholder="Reason, alternatives, assumptions…" className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs" />
            <button type="submit" className="rounded-lg bg-[var(--dw-accent)] px-4 py-2 text-xs font-semibold text-white">Save decision</button>
            <div className="space-y-2 pt-3 border-t border-[var(--dw-border-color)]">
              {journal.map((d) => (
                <div key={d.id} className="text-xs">
                  <p className="font-semibold">{d.title} <span className="font-normal text-[var(--dw-muted)]">({d.status})</span></p>
                  <p className="text-[var(--dw-muted)]">{d.reason}</p>
                </div>
              ))}
            </div>
          </form>

          <div className="space-y-3 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
            <h2 className="dw-display text-lg font-semibold">Rehearse proposed EMI / cost</h2>
            <div className="flex gap-2">
              <input type="number" value={rehearsalCost} onChange={(e) => setRehearsalCost(e.target.value)} className="flex-1 rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs tabular-nums" />
              <button type="button" onClick={() => void reqJson("/rehearsal", { method: "POST", body: JSON.stringify({ proposed_monthly_cost: rehearsalCost }) }).then(setRehearsalOut)} className="rounded-lg bg-[var(--dw-accent)] px-4 py-2 text-xs font-semibold text-white">Rehearse</button>
            </div>
            {rehearsalOut ? (
              <div className="dw-money rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] p-3 text-xs space-y-1">
                <p>{amountsHidden ? "Rehearsal amounts hidden while privacy mode is enabled." : rehearsalOut.explanation}</p>
                <p className="font-semibold">Feasible from surplus: {rehearsalOut.feasible_from_surplus ? "Yes" : "No"}</p>
              </div>
            ) : null}
          </div>
        </div>
      ) : null}

      {/* M5 — EXPOSURE */}
      {tab === "exposure" && exposure ? (
        <div className="space-y-5">
          <div className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
            <div className="flex flex-wrap justify-between gap-3">
              <div>
                <h2 className="dw-display text-lg font-semibold">Wealth exposure graph</h2>
                <p className="text-xs text-[var(--dw-muted)]">{exposure.unknown_exposure_note}</p>
              </div>
              <p className="dw-money dw-display text-2xl font-semibold tabular-nums">{formatInr(exposure.total_mapped_inr)}</p>
            </div>
            <div className="mt-4 flex flex-wrap gap-2 text-xs">
              <input value={employerName} onChange={(e) => setEmployerName(e.target.value)} placeholder="Employer name" className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-1.5" />
              <input value={employerSector} onChange={(e) => setEmployerSector(e.target.value)} placeholder="Employer sector" className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-1.5" />
              <button type="button" onClick={() => void reqJson("/exposure/profile", { method: "PUT", body: JSON.stringify({ employer_name: employerName, employer_sector: employerSector }) }).then(setExposure)} className="rounded-lg bg-[var(--dw-accent)] px-3 py-1.5 font-semibold text-white">Save employment exposure</button>
            </div>
            {exposure.concentration_alerts.length > 0 ? (
              <ul className="mt-3 space-y-1 text-xs text-amber-700 dark:text-amber-400">
                {exposure.concentration_alerts.map((a: string, i: number) => <li key={i}>• {a}</li>)}
              </ul>
            ) : null}
            <div className="mt-4 grid gap-4 sm:grid-cols-3 text-xs">
              {[
                { title: "Asset classes", rows: exposure.asset_classes },
                { title: "Currencies", rows: exposure.currencies },
                { title: "Sectors", rows: exposure.sectors },
              ].map((col) => (
                <div key={col.title} className="rounded-lg border border-[var(--dw-border-color)] p-3">
                  <p className="font-semibold">{col.title}</p>
                  {col.rows.length === 0 ? <p className="mt-1 text-[var(--dw-muted)]">No mapped positions yet.</p> : col.rows.map((r: { label: string; amount: string; pct: string }) => (
                    <div key={r.label} className="mt-1 flex justify-between">
                      <span className="truncate pr-2 text-[var(--dw-muted)]">{humanize(r.label)}</span>
                      <span className="dw-money tabular-nums">{r.pct}%</span>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : null}

      {/* M6 — TIME MACHINE */}
      {tab === "timemachine" ? (
        <div className="space-y-4 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
          <h2 className="dw-display text-lg font-semibold">Money Time Machine</h2>
          <p className="text-xs text-[var(--dw-muted)]">Run an exact dated cash-flow replay against a benchmark price series. Missing historical prices are never fabricated.</p>
          <button
            type="button"
            onClick={() =>
              void reqJson("/time-machine", {
                method: "POST",
                body: JSON.stringify({
                  cashflows: [
                    { date: "2026-10-01", amount: "10000" },
                    { date: "2026-11-01", amount: "10000" },
                  ],
                  benchmark_series: [
                    { date: "2026-10-01", price: "100" },
                    { date: "2026-11-01", price: "105" },
                    { date: "2026-12-31", price: "112" },
                  ],
                }),
              }).then(setTmOut)
            }
            className="rounded-lg bg-[var(--dw-accent)] px-4 py-2 text-xs font-semibold text-white"
          >
            Run verified sample replay
          </button>
          {tmOut ? (
            <div className="dw-money rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] p-4 text-xs space-y-1">
              <p>Status: <strong>{tmOut.status}</strong> · Coverage: <strong>{tmOut.coverage_pct}%</strong></p>
              <p>Total invested: {formatInr(tmOut.total_invested)} → Replay value: {formatInr(tmOut.replay_value)} (Gain: {formatInr(tmOut.replay_gain)})</p>
            </div>
          ) : null}
        </div>
      ) : null}

      {/* M7 — IMMUNE SYSTEM */}
      {tab === "immune" ? (
        <div className="space-y-4 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="dw-display text-lg font-semibold">Financial Immune System</h2>
              {immune ? (
                <p className="dw-money text-xs text-[var(--dw-muted)]">
                  Estimated savings: {formatInr(immune.estimated_savings_total)} · Confirmed savings: {formatInr(immune.confirmed_savings_total)}
                </p>
              ) : null}
            </div>
            <button type="button" onClick={() => void reqJson("/immune/scan", { method: "POST" }).then(setImmune)} className="rounded-lg bg-[var(--dw-accent)] px-4 py-2 text-xs font-semibold text-white">
              Scan now
            </button>
          </div>
          {immune?.findings?.length ? (
            <div className="space-y-2 text-xs">
              {immune.findings.map((f: { id: string; title: string; detail: string; status: string; estimated_savings: string }) => (
                <div key={f.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--dw-border-color)] p-3">
                  <div>
                    <p className="font-semibold">{f.title} <span className="font-normal text-[var(--dw-muted)]">({f.status})</span></p>
                    <p className="text-[var(--dw-muted)]">{f.detail}</p>
                  </div>
                  <div className="flex gap-1.5">
                    <button type="button" onClick={() => void reqJson(`/immune/${f.id}`, { method: "PATCH", body: JSON.stringify({ status: "resolved", confirmed_savings: f.estimated_savings }) }).then(() => loadTab("immune"))} className="rounded border border-[var(--dw-border-color)] px-2 py-1 text-[11px]">Resolve</button>
                    <button type="button" onClick={() => void reqJson(`/immune/${f.id}`, { method: "PATCH", body: JSON.stringify({ status: "dismissed" }) }).then(() => loadTab("immune"))} className="rounded border border-[var(--dw-border-color)] px-2 py-1 text-[11px]">Dismiss</button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-[var(--dw-muted)]">No open findings. Click Scan now to check recent records.</p>
          )}
        </div>
      ) : null}

      {/* M8 — DOCUMENTS */}
      {tab === "documents" ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
            <select value={docType} onChange={(e) => setDocType(e.target.value)} className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-1.5 text-xs">
              <option value="loan_offer">Loan offer</option>
              <option value="insurance_policy">Insurance policy</option>
            </select>
            <input type="file" accept=".pdf,.txt,application/pdf,text/plain" onChange={(e) => { const f = e.target.files?.[0]; if (f) void handleDocUpload(f); }} className="text-xs text-[var(--dw-muted)]" />
          </div>
          {docs.map((d) => (
            <div key={d.id} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 text-xs space-y-2">
              <div className="flex justify-between">
                <p className="font-semibold text-sm">{d.filename} <span className="font-normal text-[var(--dw-muted)]">({d.parser_used})</span></p>
                <button type="button" onClick={() => void reqJson(`/documents/${d.id}`, { method: "DELETE" }).then(() => loadTab("documents"))} className="text-red-600 dark:text-red-400">Delete</button>
              </div>
              {d.injection_flagged ? (
                <p className="rounded bg-amber-100 px-2.5 py-1.5 text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                  {d.injection_notes}
                </p>
              ) : null}
              {d.claims.map((c: { id: string; claim_key: string; extracted_value: string; source_page: number; source_excerpt: string; confirmation_status: string }) => (
                <div key={c.id} className="flex flex-wrap justify-between gap-2 border-t border-[var(--dw-border-color)] pt-2">
                  <div>
                    <span className="font-medium">{humanize(c.claim_key)}:</span> {c.extracted_value} <span className="text-[var(--dw-muted)]">(p.{c.source_page}, {c.confirmation_status})</span>
                    <p className="text-[11px] text-[var(--dw-muted)]">“{c.source_excerpt}”</p>
                  </div>
                  <button type="button" onClick={() => void reqJson(`/documents/claims/${c.id}`, { method: "PATCH", body: JSON.stringify({ confirmation_status: "confirmed" }) }).then(() => loadTab("documents"))} className="rounded border border-[var(--dw-border-color)] px-2 py-0.5 text-[11px] h-fit">Confirm</button>
                </div>
              ))}
            </div>
          ))}
        </div>
      ) : null}

      {/* M9–M10 — READ-ONLY AI ASSISTANT */}
      {tab === "assistant" ? (
        <div className="space-y-5 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
          <div className="flex flex-wrap justify-between gap-2">
            <div>
              <h2 className="dw-display text-lg font-semibold">Read-only Financial Assistant</h2>
              <p className="text-xs text-[var(--dw-muted)]">
                Mode: <strong>{aiCfg?.provider ?? "deterministic"}</strong> · Key policy: session-only (never stored in DB or localStorage).
              </p>
            </div>
          </div>
          <form onSubmit={handleAsk} className="flex gap-2">
            <input value={question} onChange={(e) => setQuestion(e.target.value)} className="flex-1 rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs" />
            <button type="submit" className="rounded-lg bg-[var(--dw-accent)] px-4 py-2 text-xs font-semibold text-white">Ask</button>
          </form>
          {assistantOut ? (
            <div className="space-y-2 rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] p-4 text-xs">
              <p className="dw-money text-sm leading-relaxed text-[var(--dw-ink)]">
                {amountsHidden ? "Answer hidden while privacy mode is enabled." : assistantOut.answer}
              </p>
              <p className="text-[var(--dw-muted)]">As of: {assistantOut.as_of} · Mode: {assistantOut.provider_mode}</p>
              <p className="text-[var(--dw-muted)]">Uncertainty: {assistantOut.uncertainty}</p>
              {assistantOut.missing_inputs?.length ? (
                <p className="text-amber-700 dark:text-amber-400">Missing inputs: {assistantOut.missing_inputs.join(", ")}</p>
              ) : null}
              <p className="text-[11px] text-[var(--dw-muted)]">Evidence tools: {assistantOut.evidence_refs.map((r: { tool: string }) => r.tool).join(", ")}</p>
            </div>
          ) : null}
        </div>
      ) : null}

      {/* M11–M12 — PASSPORT & ENTITLEMENTS */}
      {tab === "passport" ? (
        <div className="grid gap-5 lg:grid-cols-2">
          <section className="space-y-3 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 text-xs">
            <h2 className="dw-display text-lg font-semibold">Financial Passport (Free Tier)</h2>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={redactExport} onChange={(e) => setRedactExport(e.target.checked)} />
              Redact notes, PAN-like strings, and long account numbers
            </label>
            <div className="flex gap-2">
              <button type="button" onClick={() => void handleExportPassport("json")} className="rounded-lg bg-[var(--dw-accent)] px-4 py-2 font-semibold text-white">Export JSON</button>
              <button type="button" onClick={() => void handleExportPassport("csv")} className="rounded-lg border border-[var(--dw-border-color)] px-4 py-2 font-medium">Export CSV</button>
            </div>
            {passportOut ? (
              <p className="break-all rounded bg-[var(--dw-surface-subtle)] p-2 font-mono text-[11px]">
                {passportOut.schema_version} · sha256:{passportOut.sha256}
              </p>
            ) : null}
          </section>

          <section className="space-y-3 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 text-xs">
            <h2 className="dw-display text-lg font-semibold">Tier Entitlements (Backend Enforced)</h2>
            {entitlements ? (
              <>
                <p>Active tier: <strong className="uppercase">{entitlements.tier}</strong> (test entitlement · payments disabled)</p>
                <div className="flex gap-2">
                  {(["free", "pro", "household"] as const).map((tier) => (
                    <button
                      key={tier}
                      type="button"
                      onClick={() => void reqJson("/entitlements/test-tier", { method: "PUT", body: JSON.stringify({ tier }) }).then(setEntitlements)}
                      className={`rounded-lg border px-3 py-1 font-medium capitalize ${entitlements.tier === tier ? "border-[var(--dw-accent)] bg-[var(--dw-accent-soft)] text-[var(--dw-accent)]" : "border-[var(--dw-border-color)]"}`}
                    >
                      {tier}
                    </button>
                  ))}
                </div>
                <p className="text-[var(--dw-muted)]">Unlocked: {entitlements.features.map(humanize).join(", ")}</p>
              </>
            ) : null}
          </section>
        </div>
      ) : null}
    </div>
  );
}
