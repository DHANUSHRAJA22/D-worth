"use client";

import { formatInr, isPositiveDecimal, percentDisplay } from "@/lib/format";

const SLICE_COLORS = [
  "#2563eb", // blue
  "#10b981", // emerald
  "#f59e0b", // amber
  "#8b5cf6", // violet
  "#06b6d4", // cyan
];

export interface MfAllocationRow {
  category: string;
  total_inr: string;
  allocation_pct: string | null;
}

/** Mutual fund category allocation (equity / debt / hybrid).
 * Rows are backend-computed; the browser only formats and lays them out. */
export function MfAllocation({ rows = [] }: { rows?: MfAllocationRow[] }) {
  const nonZero = rows.filter(
    (row) => row.allocation_pct !== null && isPositiveDecimal(row.allocation_pct),
  );

  if (nonZero.length === 0) {
    return (
      <section
        aria-labelledby="mf-allocation-heading"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <h3 id="mf-allocation-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          MF category allocation
        </h3>
        <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
          No mutual fund category data available.
        </p>
      </section>
    );
  }

  const radius = 56;
  const circumference = 2 * Math.PI * radius;
  const slices = nonZero.reduce<
    Array<{
      row: MfAllocationRow;
      color: string;
      dash: number;
      offset: number;
    }>
  >((acc, row, idx) => {
    const pct = Math.max(0, Math.min(100, Number(row.allocation_pct ?? "0")));
    const dash = (pct / 100) * circumference;
    const prev = acc[acc.length - 1];
    const nextOffset = prev ? prev.offset + prev.dash : 0;
    return [
      ...acc,
      {
        row,
        color: SLICE_COLORS[idx % SLICE_COLORS.length],
        dash,
        offset: nextOffset,
      },
    ];
  }, []);

  return (
    <section
      aria-labelledby="mf-allocation-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex flex-col lg:flex-row lg:items-start gap-6">
        <div className="flex-none w-48 lg:w-64">
          <h3 id="mf-allocation-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-3">
            MF category allocation
          </h3>
          <svg
            width="128"
            height="128"
            viewBox="0 0 128 128"
            role="img"
            aria-label="Mutual fund category allocation donut"
            className="mx-auto shrink-0"
          >
            <circle
              cx="64"
              cy="64"
              r={radius}
              fill="none"
              stroke="currentColor"
              strokeWidth="18"
              className="text-slate-100 dark:text-slate-800"
            />
            {slices.map((slice) => (
              <circle
                key={slice.row.category}
                cx="64"
                cy="64"
                r={radius}
                fill="none"
                stroke={slice.color}
                strokeWidth="18"
                strokeDasharray={`${slice.dash} ${circumference - slice.dash}`}
                strokeDashoffset={-slice.offset}
                transform="rotate(-90 64 64)"
              >
                <title>
                  {slice.row.category}: {percentDisplay(slice.row.allocation_pct) ?? "—"} ·{" "}
                  {formatInr(slice.row.total_inr)}
                </title>
              </circle>
            ))}
          </svg>
        </div>

        <div className="flex-1 min-w-0">
          <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
            <caption className="sr-only">
              Category-wise mutual fund totals with allocation percentage
            </caption>
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
              <tr>
                <th scope="col" className="px-4 py-3">Category</th>
                <th scope="col" className="px-4 py-3 text-right">Total (INR)</th>
                <th scope="col" className="px-4 py-3 text-right">Allocation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {nonZero.map((row, idx) => (
                <tr key={row.category} className="align-top">
                  <td className="px-4 py-3 text-slate-900 dark:text-slate-100">
                    <span
                      className="inline-block h-2.5 w-2.5 shrink-0 rounded-full mr-2"
                      style={{ backgroundColor: SLICE_COLORS[idx % SLICE_COLORS.length] }}
                      aria-hidden="true"
                    />
                    {row.category.charAt(0).toUpperCase() + row.category.slice(1)}
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                    {formatInr(row.total_inr)}
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                    {percentDisplay(row.allocation_pct) ?? "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
