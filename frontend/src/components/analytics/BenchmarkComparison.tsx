"use client";

import { useCallback, useMemo, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { TiltSurface } from "@/components/ui/TiltSurface";
import { getValuation, getValuationHistory } from "@/lib/api";
import { formatDate, formatInr } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";

type BenchmarkPreset = "none" | "nifty50" | "sp500" | "gold" | "fd" | "custom";

const BENCHMARK_META: Record<
  BenchmarkPreset,
  { label: string; refCagr: number | null; note: string }
> = {
  none: { label: "None (portfolio only)", refCagr: null, note: "" },
  nifty50: {
    label: "NIFTY 50 Index (~12% ref CAGR)",
    refCagr: 12,
    note: "Illustrative reference curve compounding at 12% p.a. (not live index ticks).",
  },
  sp500: {
    label: "S&P 500 (~10% ref CAGR)",
    refCagr: 10,
    note: "Illustrative reference curve compounding at 10% p.a.",
  },
  gold: {
    label: "Gold (~9% ref CAGR)",
    refCagr: 9,
    note: "Illustrative reference curve compounding at 9% p.a.",
  },
  fd: {
    label: "Bank FD / Liquid (~7% ref CAGR)",
    refCagr: 7,
    note: "Illustrative reference curve compounding at 7% p.a.",
  },
  custom: {
    label: "Custom fund / benchmark CAGR",
    refCagr: null,
    note: "Compounds at your entered annual return rate for side-by-side comparison.",
  },
};

/** Portfolio (or selected asset class slice) vs Benchmark / Fund comparison.
 * Guards against zero-base division so SVG attributes never receive NaN. */
export function BenchmarkComparison() {
  const [benchmark, setBenchmark] = useState<BenchmarkPreset>("nifty50");
  const [customFundName, setCustomFundName] = useState("Target Mutual Fund");
  const [customCagr, setCustomCagr] = useState("14");
  const [scope, setScope] = useState<string>("entire");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");

  const fetchHistory = useCallback(
    (signal: AbortSignal) => getValuationHistory({ fromDate, toDate, signal }),
    [fromDate, toDate],
  );
  const fetchVal = useCallback((signal: AbortSignal) => getValuation({ signal }), []);

  const result = useApiResource(fetchHistory, [fromDate, toDate]);
  const valResult = useApiResource(fetchVal, []);

  const points = result.data?.points ?? [];
  const positions = valResult.data?.positions ?? [];

  const assetClasses = useMemo(() => {
    const set = new Set<string>();
    for (const p of positions) {
      if (p.asset_class) set.add(p.asset_class);
    }
    return Array.from(set).sort();
  }, [positions]);

  const effectiveCagr = useMemo(() => {
    if (benchmark === "none") return null;
    if (benchmark === "custom") {
      const n = Number(customCagr);
      return Number.isFinite(n) && n >= -90 && n <= 200 ? n : null;
    }
    return BENCHMARK_META[benchmark].refCagr;
  }, [benchmark, customCagr]);

  const benchLabel =
    benchmark === "custom"
      ? `${customFundName.trim() || "Custom fund"} (${effectiveCagr ?? 0}%)`
      : BENCHMARK_META[benchmark].label;

  const chartData = useMemo(() => {
    if (points.length === 0) return [];
    const basePortfolio = Number(points[0].total_inr);
    const startMs = new Date(`${points[0].valuation_date}T00:00:00`).getTime();
    const safeBase = Number.isFinite(basePortfolio) && basePortfolio > 0 ? basePortfolio : 0;

    return points.map((p) => {
      const val = Number(p.total_inr);
      const indexedPortfolio =
        safeBase > 0 && Number.isFinite(val)
          ? Number(((val / safeBase) * 10000).toFixed(2))
          : 10000;

      const elapsedYears =
        (new Date(`${p.valuation_date}T00:00:00`).getTime() - startMs) /
        (365.25 * 86_400_000);
      const safeYears = Number.isFinite(elapsedYears) && elapsedYears > 0 ? elapsedYears : 0;
      const indexedBench =
        effectiveCagr !== null
          ? Number((10000 * Math.pow(1 + effectiveCagr / 100, safeYears)).toFixed(2))
          : null;

      return {
        date: p.valuation_date,
        label: formatDate(p.valuation_date),
        rawPortfolio: p.total_inr,
        portfolio: indexedPortfolio,
        benchmark: indexedBench,
      };
    });
  }, [points, effectiveCagr]);

  const selectedScopeShare = useMemo(() => {
    if (scope === "entire" || !valResult.data?.by_asset_class) return null;
    const match = valResult.data.by_asset_class.find((r) => r.asset_class === scope);
    return match ? match : null;
  }, [scope, valResult.data]);

  const lastPoint = chartData.length > 0 ? chartData[chartData.length - 1] : null;
  const alpha =
    lastPoint && lastPoint.benchmark !== null
      ? Number((lastPoint.portfolio - lastPoint.benchmark).toFixed(2))
      : null;

  return (
    <div className="space-y-6 p-5 sm:p-6">
      <div>
        <h2 className="dw-display text-xl font-semibold tracking-tight text-[var(--dw-ink)]">
          Portfolio vs benchmark &amp; fund comparison
        </h2>
        <p className="mt-1 text-sm text-[var(--dw-muted)]">
          Compare your entire portfolio (or a selected slice) indexed to ₹10,000 against any benchmark or custom fund CAGR.
        </p>
      </div>

      {/* Controls */}
      <div className="grid gap-4 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)]/50 p-4 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <label htmlFor="scope-select" className="block text-xs font-medium text-[var(--dw-ink)]">
            Compare scope
          </label>
          <select
            id="scope-select"
            value={scope}
            onChange={(e) => setScope(e.target.value)}
            className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
          >
            <option value="entire">Entire portfolio</option>
            {assetClasses.map((ac) => (
              <option key={ac} value={ac}>
                {ac.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase())} slice
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="benchmark-select" className="block text-xs font-medium text-[var(--dw-ink)]">
            Benchmark / fund
          </label>
          <select
            id="benchmark-select"
            value={benchmark}
            onChange={(e) => setBenchmark(e.target.value as BenchmarkPreset)}
            className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
          >
            {Object.entries(BENCHMARK_META).map(([k, m]) => (
              <option key={k} value={k}>
                {m.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label htmlFor="benchmark-from" className="block text-xs font-medium text-[var(--dw-ink)]">
            From date
          </label>
          <input
            id="benchmark-from"
            type="date"
            value={fromDate}
            onChange={(e) => setFromDate(e.target.value)}
            className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
          />
        </div>

        <div>
          <label htmlFor="benchmark-to" className="block text-xs font-medium text-[var(--dw-ink)]">
            To date
          </label>
          <input
            id="benchmark-to"
            type="date"
            value={toDate}
            onChange={(e) => setToDate(e.target.value)}
            className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
          />
        </div>

        {benchmark === "custom" ? (
          <>
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium text-[var(--dw-ink)]">
                Fund / benchmark name
              </label>
              <input
                value={customFundName}
                onChange={(e) => setCustomFundName(e.target.value)}
                placeholder="e.g. Parag Parikh Flexi Cap"
                className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[var(--dw-ink)]">
                Expected CAGR (%)
              </label>
              <input
                type="number"
                step="0.1"
                min="-90"
                max="200"
                value={customCagr}
                onChange={(e) => setCustomCagr(e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm tabular-nums dark:border-slate-700 dark:bg-slate-800"
              />
            </div>
          </>
        ) : null}
      </div>

      {selectedScopeShare ? (
        <div className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-accent-soft)] px-4 py-2.5 text-xs text-[var(--dw-ink)]">
          Selected slice currently holds{" "}
          <span className="font-semibold tabular-nums">
            {formatInr(selectedScopeShare.total_inr)}
          </span>{" "}
          ({selectedScopeShare.allocation_pct ?? "—"}% of portfolio). Historical curve below shows consolidated portfolio valuation until per-slice history is recorded.
        </div>
      ) : null}

      {benchmark !== "none" ? (
        <p className="text-xs text-[var(--dw-muted)]">{BENCHMARK_META[benchmark].note}</p>
      ) : null}

      {result.status === "error" && !result.data ? (
        <ErrorState
          title="Unable to load valuation history"
          message={result.error ?? "The portfolio history could not be loaded."}
          onRetry={result.reload}
        />
      ) : result.status === "loading" ? (
        <LoadingState label="Loading portfolio history…" />
      ) : chartData.length === 0 ? (
        <EmptyState
          title="No valuation history yet"
          description="Record investments over multiple dates to plot portfolio growth against any benchmark."
        />
      ) : (
        <TiltSurface
          intensity={2.5}
          className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 shadow-sm"
        >
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-[var(--dw-ink)]">
                Growth of ₹10,000
              </h3>
              <p className="text-xs text-[var(--dw-muted)]">
                {chartData.length} recorded {chartData.length === 1 ? "point" : "points"}
                {Number(points[0].total_inr) === 0
                  ? " (portfolio base is ₹0 — indexed flat at ₹10,000 until positions are added)"
                  : ""}
              </p>
            </div>
            {alpha !== null ? (
              <div className="text-right">
                <p className="text-[11px] text-[var(--dw-muted)]">Spread vs reference</p>
                <p
                  className={`text-sm font-semibold tabular-nums ${
                    alpha >= 0
                      ? "text-emerald-700 dark:text-emerald-400"
                      : "text-rose-700 dark:text-rose-400"
                  }`}
                >
                  {alpha >= 0 ? "+" : ""}
                  {formatInr(String(alpha))}
                </p>
              </div>
            ) : null}
          </div>

          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 10, right: 20, left: 0, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
                <XAxis
                  dataKey="label"
                  tick={{ fontSize: 11, fill: "#64748b" }}
                  axisLine={false}
                  tickLine={false}
                  minTickGap={24}
                />
                <YAxis
                  tick={{ fontSize: 11, fill: "#64748b" }}
                  axisLine={false}
                  tickLine={false}
                  width={64}
                  tickFormatter={(v) => `₹${Math.round(Number(v)).toLocaleString("en-IN")}`}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#111416",
                    border: "1px solid #2A2E31",
                    borderRadius: "8px",
                    color: "#EDEBE4",
                    fontSize: "12px",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                <Line
                  type="monotone"
                  dataKey="portfolio"
                  name="Your portfolio"
                  stroke="#16805f"
                  strokeWidth={2.5}
                  dot={{ r: 3, fill: "#16805f" }}
                  activeDot={{ r: 5 }}
                />
                {effectiveCagr !== null ? (
                  <Line
                    type="monotone"
                    dataKey="benchmark"
                    name={benchLabel}
                    stroke="#d4ac54"
                    strokeWidth={2}
                    strokeDasharray="6 4"
                    dot={false}
                  />
                ) : null}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </TiltSurface>
      )}
    </div>
  );
}
