"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatDate, formatInr } from "@/lib/format";
import type { ValuationHistoryPointOut } from "@/lib/types";

type RangeKey = "1M" | "3M" | "6M" | "1Y";

interface NetWorthHistoryChartProps {
  points: ValuationHistoryPointOut[];
  range: RangeKey;
  onRangeChange: (range: RangeKey) => void;
  loading?: boolean;
}

const RANGES: RangeKey[] = ["1M", "3M", "6M", "1Y"];

function compactInr(value: number): string {
  if (Math.abs(value) >= 1_00_00_000) return `₹${(value / 1_00_00_000).toFixed(1)}Cr`;
  if (Math.abs(value) >= 1_00_000) return `₹${(value / 1_00_000).toFixed(1)}L`;
  if (Math.abs(value) >= 1_000) return `₹${(value / 1_000).toFixed(0)}k`;
  return `₹${value.toFixed(0)}`;
}

/**
 * Interactive Recharts area chart rendering server-computed INR net-worth points.
 * Zero client-side financial math — strictly formats backend values.
 */
export function NetWorthHistoryChart({
  points,
  range,
  onRangeChange,
  loading = false,
}: NetWorthHistoryChartProps) {
  const data = points.map((p) => ({
    date: p.valuation_date,
    label: formatDate(p.valuation_date),
    value: Number(p.total_inr),
    raw: p.total_inr,
    partial: p.total_is_partial,
  }));
  const latest = data[data.length - 1];

  return (
    <section
      aria-labelledby="history-chart-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3
            id="history-chart-heading"
            className="text-sm font-semibold text-slate-900 dark:text-slate-100"
          >
            Net worth history
          </h3>
          {latest ? (
            <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
              {latest.label}:{" "}
              <span className="font-mono font-medium text-slate-900 dark:text-slate-100">
                {formatInr(latest.raw)}
              </span>
              {latest.partial ? " (partial)" : ""}
            </p>
          ) : null}
        </div>
        <div className="flex gap-1 rounded-lg border border-slate-200 p-0.5 dark:border-slate-700">
          {RANGES.map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => onRangeChange(key)}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                range === key
                  ? "bg-blue-600 text-white"
                  : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
              }`}
            >
              {key}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <p className="mt-6 text-xs text-slate-500 dark:text-slate-400">Loading history…</p>
      ) : data.length < 2 ? (
        <p className="mt-6 text-xs text-slate-500 dark:text-slate-400">
          Record valuations or transactions over multiple dates to see your net-worth trend.
        </p>
      ) : (
        <div className="mt-4 h-56 w-full" role="img" aria-label="Net worth history area chart">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="dworthNetWorthFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#16805f" stopOpacity={0.28} />
                  <stop offset="95%" stopColor="#16805f" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
              <XAxis
                dataKey="label"
                tick={{ fontSize: 11, fill: "#64748b" }}
                axisLine={false}
                tickLine={false}
                minTickGap={24}
              />
              <YAxis
                tickFormatter={compactInr}
                tick={{ fontSize: 11, fill: "#64748b" }}
                axisLine={false}
                tickLine={false}
                width={64}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "rgba(15, 23, 42, 0.94)",
                  border: "1px solid #334155",
                  borderRadius: "8px",
                  color: "#f8fafc",
                  fontSize: "12px",
                }}
                labelStyle={{ color: "#cbd5e1", marginBottom: "4px" }}
                formatter={(_value, _name, item) => {
                  const raw = (item?.payload as { raw?: string; partial?: boolean } | undefined);
                  const text = raw?.raw ? formatInr(raw.raw) : "—";
                  return [raw?.partial ? `${text} (partial)` : text, "Net worth"];
                }}
              />
              <Area
                type="monotone"
                dataKey="value"
                stroke="#16805f"
                strokeWidth={2.5}
                fillOpacity={1}
                fill="url(#dworthNetWorthFill)"
                activeDot={{ r: 5, strokeWidth: 0, fill: "#4cd4a4" }}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
