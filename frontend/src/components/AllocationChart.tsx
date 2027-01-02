"use client";

import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

import { formatInr, isPositiveDecimal, percentDisplay } from "@/lib/format";
import type { AssetClassBreakdownOut } from "@/lib/types";

const SLICE_COLORS = [
  "#2563eb", // blue
  "#10b981", // emerald
  "#f59e0b", // amber
  "#8b5cf6", // violet
  "#06b6d4", // cyan
  "#ec4899", // pink
  "#64748b", // slate
];

function formatAssetLabel(value: string): string {
  return value
    .split("_")
    .filter(Boolean)
    .map((p) => p.charAt(0).toUpperCase() + p.slice(1))
    .join(" ");
}

/**
 * Interactive Recharts donut chart using server-computed allocation_pct values.
 * Performs no authoritative financial math; only visualizes backend percentages.
 */
export function AllocationChart({ rows }: { rows: AssetClassBreakdownOut[] }) {
  const nonZero = rows.filter((r) => isPositiveDecimal(r.allocation_pct ?? "0"));
  if (nonZero.length === 0) {
    return (
      <section
        aria-labelledby="allocation-chart-heading"
        className="flex h-full flex-col justify-between rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 shadow-sm"
      >
        <h3
          id="allocation-chart-heading"
          className="text-sm font-semibold text-[var(--dw-ink)]"
        >
          Asset allocation
        </h3>
        <div className="my-6 flex flex-1 flex-col items-center justify-center gap-3 text-center">
          <div
            aria-hidden="true"
            className="flex h-28 w-28 items-center justify-center rounded-full border-[14px] border-[var(--dw-surface-subtle)]"
          >
            <span className="text-xs font-medium text-[var(--dw-muted)]">No data</span>
          </div>
          <p className="max-w-xs text-xs leading-relaxed text-[var(--dw-muted)]">
            Add stocks, mutual funds, gold, or cash to see your live portfolio allocation breakdown here.
          </p>
        </div>
      </section>
    );
  }

  const data = nonZero.map((row, idx) => ({
    name: formatAssetLabel(row.asset_class),
    assetClass: row.asset_class,
    // Numeric value is used only for donut geometry (pixels), never displayed as money.
    value: Number(row.allocation_pct ?? "0"),
    pct: row.allocation_pct ?? "0",
    totalInr: row.total_inr,
    color: SLICE_COLORS[idx % SLICE_COLORS.length],
  }));

  return (
    <section
      aria-labelledby="allocation-chart-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <h3
        id="allocation-chart-heading"
        className="text-sm font-semibold text-slate-900 dark:text-slate-100"
      >
        Asset allocation
      </h3>
      <div className="mt-3 flex flex-col items-center gap-5 sm:flex-row sm:items-center">
        <div className="h-48 w-48 shrink-0" role="img" aria-label="Asset allocation donut chart">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={data}
                dataKey="value"
                nameKey="name"
                cx="50%"
                cy="50%"
                innerRadius={52}
                outerRadius={78}
                paddingAngle={2}
                stroke="none"
              >
                {data.map((entry) => (
                  <Cell key={entry.assetClass} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip
                contentStyle={{
                  backgroundColor: "rgba(15, 23, 42, 0.94)",
                  border: "1px solid #334155",
                  borderRadius: "8px",
                  color: "#f8fafc",
                  fontSize: "12px",
                }}
                formatter={(_val, _name, item) => {
                  const p = item?.payload as { pct?: string; totalInr?: string } | undefined;
                  return [
                    `${percentDisplay(p?.pct ?? "0") ?? "0%"} · ${p?.totalInr ? formatInr(p.totalInr) : "—"}`,
                    "",
                  ];
                }}
              />
            </PieChart>
          </ResponsiveContainer>
        </div>

        <ul className="w-full space-y-2.5 text-sm">
          {data.map((entry) => (
            <li key={entry.assetClass} className="space-y-1">
              <div className="flex items-center justify-between gap-3">
                <span className="flex items-center gap-2 text-slate-700 dark:text-slate-300">
                  <span
                    className="inline-block h-2.5 w-2.5 shrink-0 rounded-full"
                    style={{ backgroundColor: entry.color }}
                    aria-hidden="true"
                  />
                  <span className="truncate">{entry.name}</span>
                </span>
                <span className="shrink-0 text-right font-mono text-xs text-slate-900 dark:text-slate-100">
                  {percentDisplay(entry.pct) ?? "—"} · {formatInr(entry.totalInr)}
                </span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                <div
                  className="h-full rounded-full"
                  style={{
                    width: `${Math.max(1, Math.min(100, entry.value))}%`,
                    backgroundColor: entry.color,
                  }}
                />
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
