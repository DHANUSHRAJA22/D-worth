"use client";

import { useCallback, useState } from "react";

import { EmptyState, ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { getCapitalGainsReport } from "@/lib/api";
import { formatDateTime, formatInr } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";
import type { CapitalGainsReport } from "@/lib/types";

const CURRENT_FY = "2025-26";
const FY_OPTIONS = ["2023-24", "2024-25", "2025-26", "2026-27"];

/** Capital gains report: realized gains by financial year, asset-class
 * breakdown and holding period details. Backend-computed estimates. */
export function CapitalGainsReport() {
  const [financialYear, setFinancialYear] = useState(CURRENT_FY);

  const fetchReport = useCallback(
    (signal: AbortSignal) => getCapitalGainsReport({ financialYear, signal }),
    [financialYear],
  );

  const result = useApiResource(fetchReport, [financialYear]);

  const data = result.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Capital gains report
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Realized gains and losses by financial year, with asset-class breakdown and holding
          period details. Computed by the backend; tax is an estimate.
        </p>
      </div>

      {result.status === "error" && !result.data ? (
        <ErrorState
          title="Unable to load capital gains report"
          message={result.error ?? "The capital gains report could not be loaded."}
          onRetry={result.reload}
        />
      ) : result.status === "loading" ? (
        <div className="space-y-2" aria-busy="true">
          <LoadingState label="Loading capital gains report…" />
        </div>
      ) : data ? (
        <>
          <Notice
            tone="warning"
            title="Estimate only — not a tax filing"
            className="mb-4"
          >
            Realized gains, losses and tax are backend-computed estimates based on recorded
            transactions. They are not a substitute for professional tax advice.
          </Notice>

          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <label htmlFor="cg-fy-selector" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Financial year
              </label>
              <select
                id="cg-fy-selector"
                value={financialYear}
                onChange={(event) => setFinancialYear(event.target.value)}
                className="mt-1 block rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
              >
                {FY_OPTIONS.map((fy) => (
                  <option key={fy} value={fy}>
                    {fy}
                  </option>
                ))}
              </select>
            </div>
            <p className="ml-auto text-xs text-slate-600 dark:text-slate-400" role="status">
              Generated {data.generated_at ? formatDateTime(data.generated_at) : "—"}
              {result.refreshing ? " · refreshing…" : ""}
            </p>
          </div>

          {/* Summary KPIs */}
          <section
            aria-labelledby="cg-summary-heading"
            className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <h3 id="cg-summary-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-3">
              Realized gains summary
            </h3>
            <div className="grid gap-4 sm:grid-cols-4">
              <CgKpi label="Realized gains" value={data.realized_gain_inr} positive />
              <CgKpi label="Realized losses" value={data.realized_loss_inr} negative />
              <CgKpi label="Net realized gain" value={data.net_gain_inr} />
              <CgKpi label="Tax (estimate)" value={data.tax_inr} />
            </div>
          </section>

          {/* Asset-class breakdown */}
          {data.by_asset_class.length > 0 ? (
            <section
              aria-labelledby="cg-asset-class-heading"
              className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
                  <caption className="sr-only">Realized capital gains breakdown by asset class</caption>
                  <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
                    <tr>
                      <th scope="col" className="px-4 py-3">Asset class</th>
                      <th scope="col" className="px-4 py-3 text-right">Realized gains</th>
                      <th scope="col" className="px-4 py-3 text-right">Realized losses</th>
                      <th scope="col" className="px-4 py-3 text-right">Net gain</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {data.by_asset_class.map((row) => (
                      <tr key={row.asset_class} className="align-top">
                        <td className="px-4 py-3 text-slate-900 dark:text-slate-100">
                          {row.asset_class.charAt(0).toUpperCase() + row.asset_class.slice(1)}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                          {formatInr(row.realized_gain_inr)}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                          {formatInr(row.realized_loss_inr)}
                        </td>
                        <td className="px-4 py-3 text-right font-mono font-semibold text-slate-900 dark:text-slate-100">
                          {formatInr(row.net_gain_inr)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ) : null}

          {/* Holding period details */}
          <section
            aria-labelledby="cg-holdings-heading"
            className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <h3 id="cg-holdings-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-3">
              Holding period details
            </h3>
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
                <caption className="sr-only">Realized capital gains holding period details per holding</caption>
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
                  <tr>
                    <th scope="col" className="px-4 py-3">Symbol</th>
                    <th scope="col" className="px-4 py-3">Buy date</th>
                    <th scope="col" className="px-4 py-3">Sell date</th>
                    <th scope="col" className="px-4 py-3 text-center">Holding period (days)</th>
                    <th scope="col" className="px-4 py-3 text-right">Gain (INR)</th>
                    <th scope="col" className="px-4 py-3 text-right">Loss (INR)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.holdings.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-6 text-center text-slate-600 dark:text-slate-400">
                        No realized holdings for this financial year.
                      </td>
                    </tr>
                  ) : (
                    data.holdings.map((holding) => (
                      <tr key={`${holding.symbol}-${holding.buy_date}-${holding.sell_date}`} className="align-top">
                        <td className="px-4 py-3 text-slate-900 dark:text-slate-100">
                          {holding.symbol}
                          {holding.instrument_name ? (
                            <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">{holding.instrument_name}</p>
                          ) : null}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap text-slate-900 dark:text-slate-100">
                          {holding.buy_date}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap text-slate-600 dark:text-slate-400">
                          {holding.sell_date ?? "—"}
                        </td>
                        <td className="px-4 py-3 text-center font-mono text-slate-900 dark:text-slate-100">
                          {holding.holding_period_days}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                          {formatInr(holding.gain_inr)}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                          {holding.loss_inr !== null ? formatInr(holding.loss_inr) : "—"}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {/* Export CSV */}
          <div>
            <button
              type="button"
              onClick={() => exportCsv(data)}
              className="inline-flex min-h-11 items-center gap-2 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
                <path d="M10 15a1 1 0 0 1-1-1V3a1 1 0 1 1 2 0v11a1 1 0 0 1-1 1Zm-5 0a1 1 0 0 1-1-1V3a1 1 0 1 1 2 0v11a1 1 0 0 1-1 1Zm10 0a1 1 0 0 1-1-1V3a1 1 0 1 1 2 0v11a1 1 0 0 1-1 1Zm-5-14a1 1 0 0 1-1-1H3a1 1 0 1 0 0 2h1.586l-4.293 4.293a1 1 0 0 0 1.414 1.414L10 7.414l2.293 2.293a1 1 0 0 0 1.414-1.414L11.586 4H19a1 1 0 1 0 0-2z" />
              </svg>
              Export CSV
            </button>
          </div>
        </>
      ) : (
        <EmptyState
          title="No capital gains data"
          description="Select a financial year to load the capital gains report."
        />
      )}
    </div>
  );
}

function CgKpi({
  label,
  value,
  positive = false,
  negative = false,
}: {
  label: string;
  value: string;
  positive?: boolean;
  negative?: boolean;
}) {
  let colorClass = "text-slate-900 dark:text-slate-100";
  if (positive) colorClass = "text-emerald-700 dark:text-emerald-400";
  if (negative) colorClass = "text-red-700 dark:text-red-400";
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
        {label}
      </p>
      <p className={`mt-1 font-mono text-lg font-bold ${colorClass}`}>
        {formatInr(value)}
      </p>
    </div>
  );
}

function exportCsv(data: CapitalGainsReport): void {
  const headers = [
    "Symbol",
    "Instrument",
    "Buy date",
    "Sell date",
    "Holding period (days)",
    "Gain (INR)",
    "Loss (INR)",
  ];
  const rows = data.holdings.map((h) => [
    h.symbol,
    h.instrument_name ?? "",
    h.buy_date,
    h.sell_date ?? "",
    String(h.holding_period_days),
    h.gain_inr,
    h.loss_inr ?? "",
  ]);
  const csv = [headers, ...rows]
    .map((fields) =>
      fields.map((f) => `"${String(f).replace(/"/g, '""')}"`).join(","),
    )
    .join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `dworth-capital-gains-${data.financial_year}.csv`;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(url);
}
