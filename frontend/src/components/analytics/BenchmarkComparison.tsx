"use client";

import { useCallback, useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { getValuationHistory } from "@/lib/api";
import { formatCompactInr, formatDate, formatInr } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";

type Benchmark = "none" | "sp500" | "gold" | "nifty50";

const BENCHMARK_OPTIONS: Array<{ value: Benchmark; label: string; supported: boolean }> = [
  { value: "none", label: "None (portfolio only)", supported: true },
  { value: "sp500", label: "S&P 500", supported: true },
  { value: "gold", label: "Gold", supported: true },
  { value: "nifty50", label: "NIFTY 50", supported: false },
];

const WIDTH = 640;
const HEIGHT = 240;
const PAD_LEFT = 60;
const PAD_RIGHT = 24;
const PAD_TOP = 32;
const PAD_BOTTOM = 34;

/** Portfolio vs benchmark growth chart, both indexed to a ₹10,000 base.
 * Portfolio series comes from backend valuation history. Benchmark values are
 * not fabricated: unsupported/unavailable benchmarks are shown as notices. */
export function BenchmarkComparison() {
  const [benchmark, setBenchmark] = useState<Benchmark>("none");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");

  const fetchHistory = useCallback(
    (signal: AbortSignal) =>
      getValuationHistory({ fromDate, toDate, signal }),
    [fromDate, toDate],
  );

  const result = useApiResource(fetchHistory, [fromDate, toDate]);

  const data = result.data;
  const points = data?.points ?? [];
  const selected = BENCHMARK_OPTIONS.find((o) => o.value === benchmark)!;
  const benchmarkUnsupported = selected.value !== "none" && !selected.supported;
  const benchmarkUnavailable = selected.value !== "none" && selected.supported;

  // Index portfolio points to a ₹10,000 base for display scaling only.
  // String amounts are preserved in tooltips; numeric conversion is used only
  // for pixel scaling, matching the existing history chart pattern.
  const baseValue = points.length > 0 ? Number(points[0].total_inr) : 0;
  const indexedPoints = points.map((p) => {
    const value = Number(p.total_inr);
    const indexed = baseValue > 0 ? (value / baseValue) * 10000 : 0;
    return { ...p, indexed };
  });

  const maxIndexed =
    indexedPoints.length > 0
      ? Math.max(...indexedPoints.map((p) => p.indexed))
      : 1;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Benchmark comparison
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Portfolio growth indexed to a ₹10,000 base. Benchmark series are not
          fabricated — unsupported or unavailable benchmarks are shown as notices.
        </p>
      </div>

      {/* Controls */}
      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <div>
            <label htmlFor="benchmark-select" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              Benchmark
            </label>
            <select
              id="benchmark-select"
              value={benchmark}
              onChange={(event) => setBenchmark(event.target.value as Benchmark)}
              className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
            >
              {BENCHMARK_OPTIONS.map((option) => (
                <option key={option.value} value={option.value} disabled={!option.supported && option.value !== "none"}>
                  {option.label}
                  {!option.supported ? " (unsupported)" : ""}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="benchmark-from" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              From
            </label>
            <input
              id="benchmark-from"
              type="date"
              value={fromDate}
              onChange={(event) => setFromDate(event.target.value)}
              className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          <div>
            <label htmlFor="benchmark-to" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              To
            </label>
            <input
              id="benchmark-to"
              type="date"
              value={toDate}
              onChange={(event) => setToDate(event.target.value)}
              className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          <div className="mt-[26px]">
            <button
              type="button"
              onClick={result.reload}
              disabled={result.status === "loading"}
              className="min-h-11 inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800 disabled:opacity-60 disabled:cursor-not-allowed"
            >
              Refresh
            </button>
          </div>
        </div>

        {benchmarkUnsupported ? (
          <p className="mt-3 text-xs text-red-800 dark:text-red-300" role="alert">
            NIFTY 50 is not a supported benchmark in this backend.
          </p>
        ) : benchmarkUnavailable ? (
          <p className="mt-3 text-xs text-amber-900 dark:text-amber-200">
            {selected.label} data is not yet available from the backend; only the portfolio
            series is shown.
          </p>
        ) : null}
      </section>

      {result.status === "error" && !result.data ? (
        <ErrorState
          title="Unable to load valuation history"
          message={result.error ?? "The portfolio history could not be loaded."}
          onRetry={result.reload}
        />
      ) : result.status === "loading" ? (
        <div className="space-y-2" aria-busy="true">
          <LoadingState label="Loading portfolio history…" />
        </div>
      ) : points.length === 0 ? (
        <EmptyState
          title="No valuation history"
          description="Record valuations over multiple dates to see portfolio growth."
        />
      ) : (
        <>
          <section
            aria-labelledby="benchmark-chart-heading"
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <h3 id="benchmark-chart-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Growth of ₹10,000
              </h3>
              <p className="ml-auto text-xs text-slate-600 dark:text-slate-400">
                {points.length} recorded point{points.length === 1 ? "" : "s"}
              </p>
            </div>

            <div className="relative" style={{ height: HEIGHT + 60 }}>
              <svg
                viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
                className="h-full w-full"
                role="img"
                aria-label={`Portfolio growth indexed to ₹10,000 base from ${formatDate(points[0].valuation_date)} to ${formatDate(points[points.length - 1].valuation_date)}`}
              >
                <defs>
                  <linearGradient id="portfolio-gradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#2563eb" stopOpacity="0.25" />
                    <stop offset="100%" stopColor="#2563eb" stopOpacity="0.02" />
                  </linearGradient>
                </defs>

                {/* Horizontal gridlines */}
                {[0, 25, 50, 75, 100].map((pct) => {
                  const y = PAD_TOP + (1 - pct / 100) * (HEIGHT - PAD_TOP - PAD_BOTTOM);
                  return (
                    <g key={pct}>
                      <line
                        x1={PAD_LEFT}
                        y1={y}
                        x2={WIDTH - PAD_RIGHT}
                        y2={y}
                        stroke="currentColor"
                        strokeWidth="1"
                        className="text-slate-200 dark:text-slate-800"
                      />
                      <text
                        x={PAD_LEFT - 8}
                        y={y + 4}
                        textAnchor="end"
                        className="fill-slate-500 text-[10px] dark:fill-slate-400"
                      >
                        {pct === 0 ? "0" : `${Math.round((pct / 100) * maxIndexed)}`}
                      </text>
                    </g>
                  );
                })}

                {/* Portfolio area + line */}
                {indexedPoints.length > 0 ? (
                  <>
                    <path
                      d={buildAreaPath(indexedPoints, maxIndexed)}
                      fill="url(#portfolio-gradient)"
                      stroke="none"
                    />
                    <path
                      d={buildLinePath(indexedPoints, maxIndexed)}
                      fill="none"
                      stroke="#2563eb"
                      strokeWidth="2.5"
                      strokeLinejoin="round"
                      strokeLinecap="round"
                      className="dark:stroke-blue-400"
                    />
                    {indexedPoints.map((p, idx) => (
                      <circle
                        key={p.valuation_date}
                        cx={PAD_LEFT + (idx / Math.max(indexedPoints.length - 1, 1)) * (WIDTH - PAD_LEFT - PAD_RIGHT)}
                        cy={PAD_TOP + (1 - p.indexed / maxIndexed) * (HEIGHT - PAD_TOP - PAD_BOTTOM)}
                        r={3}
                        fill="#2563eb"
                        tabIndex={0}
                        aria-label={`${formatDate(p.valuation_date)}: ₹10,000 base → ${formatCompactInr(String(p.indexed))}`}
                        onMouseEnter={() => {}}
                        onFocus={() => {}}
                        className="cursor-pointer outline-none focus-visible:stroke-slate-900 focus-visible:stroke-2 dark:focus-visible:stroke-white"
                      />
                    ))}
                  </>
                ) : null}

                {/* X-axis labels */}
                <text
                  x={PAD_LEFT}
                  y={HEIGHT - 6}
                  textAnchor="start"
                  className="fill-slate-500 text-[10px] dark:fill-slate-400"
                >
                  {formatDate(points[0].valuation_date)}
                </text>
                <text
                  x={WIDTH - PAD_RIGHT}
                  y={HEIGHT - 6}
                  textAnchor="end"
                  className="fill-slate-500 text-[10px] dark:fill-slate-400"
                >
                  {formatDate(points[points.length - 1].valuation_date)}
                </text>
              </svg>
            </div>

            <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
              Portfolio grew from {formatInr(points[0].total_inr)} to{" "}
              {formatInr(points[points.length - 1].total_inr)}. Values are backend-computed;
              the ₹10,000 indexing is for display only. Hover/focus a point for the exact amount.
            </p>
          </section>

          {/* Relative performance summary */}
          {points.length > 1 && (
            <section
              aria-labelledby="relative-performance-heading"
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <h3 id="relative-performance-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-3">
                Relative performance
              </h3>
              <p className="text-sm text-slate-600 dark:text-slate-400">
                Benchmark comparison requires backend benchmark series, which are not yet
                available. The portfolio series above shows your recorded growth; select a
                benchmark once backend data is supported.
              </p>
            </section>
          )}
        </>
      )}
    </div>
  );
}

function buildLinePath(
  points: Array<{ indexed: number }>,
  maxIndexed: number,
): string {
  return points
    .map((p, idx) => {
      const x =
        PAD_LEFT + (idx / Math.max(points.length - 1, 1)) * (WIDTH - PAD_LEFT - PAD_RIGHT);
      const y = PAD_TOP + (1 - p.indexed / maxIndexed) * (HEIGHT - PAD_TOP - PAD_BOTTOM);
      return `${idx === 0 ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}`;
    })
    .join(" ");
}

function buildAreaPath(
  points: Array<{ indexed: number }>,
  maxIndexed: number,
): string {
  if (points.length === 0) return "";
  const xLast =
    PAD_LEFT +
    ((points.length - 1) / Math.max(points.length - 1, 1)) * (WIDTH - PAD_LEFT - PAD_RIGHT);
  const xFirst = PAD_LEFT;
  const bottom = HEIGHT - PAD_BOTTOM;
  return `${buildLinePath(points, maxIndexed)} L${xLast.toFixed(2)},${bottom.toFixed(2)} L${xFirst.toFixed(2)},${bottom.toFixed(2)} Z`;
}
