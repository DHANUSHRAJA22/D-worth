"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatInr } from "@/lib/format";
import type { PositionValuationOut } from "@/lib/types";

function compactInr(value: number): string {
  if (Math.abs(value) >= 1_00_00_000) return `₹${(value / 1_00_00_000).toFixed(1)}Cr`;
  if (Math.abs(value) >= 1_00_000) return `₹${(value / 1_00_000).toFixed(1)}L`;
  if (Math.abs(value) >= 1_000) return `₹${(value / 1_000).toFixed(0)}k`;
  return `₹${value.toFixed(0)}`;
}

/**
 * Interactive Recharts comparison of Invested Cost Basis vs Current Value (INR)
 * and Unrealized P&L (INR) per holding. Strictly formats backend-computed values.
 */
export function HoldingsPnlChart({ positions }: { positions: PositionValuationOut[] }) {
  const data = positions
    .filter((p) => p.status === "priced" && p.value_inr !== null)
    .map((p) => ({
      name: p.symbol ?? p.instrument_name ?? p.account_label,
      invested: Number(p.cost_basis_inr ?? "0"),
      current: Number(p.value_inr ?? "0"),
      pnl: Number(p.unrealized_pnl_inr ?? "0"),
      investedRaw: p.cost_basis_inr ?? "0",
      currentRaw: p.value_inr ?? "0",
      pnlRaw: p.unrealized_pnl_inr ?? "0",
      pnlPct: p.unrealized_pnl_pct ?? null,
    }))
    .sort((a, b) => b.current - a.current)
    .slice(0, 12);

  if (data.length === 0) return null;

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section
        aria-labelledby="invested-vs-current-heading"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <h3
          id="invested-vs-current-heading"
          className="text-sm font-semibold text-slate-900 dark:text-slate-100"
        >
          Invested vs current value (INR)
        </h3>
        <div className="mt-3 h-64 w-full" role="img" aria-label="Invested vs current value bar chart">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
              <YAxis tickFormatter={compactInr} tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} width={60} />
              <Tooltip
                contentStyle={{
                  backgroundColor: "rgba(15, 23, 42, 0.94)",
                  border: "1px solid #334155",
                  borderRadius: "8px",
                  color: "#f8fafc",
                  fontSize: "12px",
                }}
                formatter={(value, name) => [formatInr(String(value ?? 0)), name === "invested" ? "Invested" : "Current"]}
              />
              <Legend wrapperStyle={{ fontSize: "12px" }} />
              <Bar dataKey="invested" name="Invested" fill="#64748b" radius={[4, 4, 0, 0]} />
              <Bar dataKey="current" name="Current" fill="#2563eb" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section
        aria-labelledby="holding-pnl-heading"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <h3
          id="holding-pnl-heading"
          className="text-sm font-semibold text-slate-900 dark:text-slate-100"
        >
          Unrealized P&amp;L by holding (INR)
        </h3>
        <div className="mt-3 h-64 w-full" role="img" aria-label="Unrealized profit and loss bar chart">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
              <YAxis tickFormatter={compactInr} tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} width={60} />
              <ReferenceLine y={0} stroke="#64748b" />
              <Tooltip
                contentStyle={{
                  backgroundColor: "rgba(15, 23, 42, 0.94)",
                  border: "1px solid #334155",
                  borderRadius: "8px",
                  color: "#f8fafc",
                  fontSize: "12px",
                }}
                formatter={(_value, _name, item) => {
                  const p = item?.payload as { pnlRaw?: string; pnlPct?: string | null } | undefined;
                  const amt = p?.pnlRaw ? formatInr(p.pnlRaw) : "—";
                  const pct = p?.pnlPct ? ` (${p.pnlPct}%)` : "";
                  return [`${amt}${pct}`, "Unrealized P&L"];
                }}
              />
              <Bar dataKey="pnl" name="Unrealized P&L" radius={[4, 4, 0, 0]}>
                {data.map((entry) => (
                  <Cell key={entry.name} fill={entry.pnl >= 0 ? "#10b981" : "#ef4444"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  );
}
