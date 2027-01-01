"use client";

import { useCallback, useState } from "react";

import { EmptyState, ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { getTaxReport } from "@/lib/api";
import { formatDateTime, formatInr } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";
import type { TaxReport } from "@/lib/types";

const CURRENT_FY = "2025-26";
const FY_OPTIONS = ["2023-24", "2024-25", "2025-26", "2026-27"];

/** India tax report: STCG/LTCG classification and tax payable computation.
 * All figures are backend-computed estimates labelled as such. */
export function TaxReport() {
  const [financialYear, setFinancialYear] = useState(CURRENT_FY);

  const fetchTaxReport = useCallback(
    (signal: AbortSignal) => getTaxReport({ financialYear, signal }),
    [financialYear],
  );

  const result = useApiResource(fetchTaxReport, [financialYear]);

  const data = result.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          India tax report
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          STCG / LTCG classification and tax payable for the selected financial year. Computed by
          the backend and clearly labelled as an estimate — not a tax filing.
        </p>
      </div>

      {result.status === "error" && !result.data ? (
        <ErrorState
          title="Unable to load tax report"
          message={result.error ?? "The tax report could not be loaded."}
          onRetry={result.reload}
        />
      ) : result.status === "loading" ? (
        <div className="space-y-2" aria-busy="true">
          <LoadingState label="Loading tax report…" />
        </div>
      ) : data ? (
        <>
          <Notice
            tone="warning"
            title="Estimate only — not a tax filing"
            className="mb-4"
          >
            Tax payable is a backend-computed estimate based on recorded gains and the selected
            financial year&apos;s rules. It is not a substitute for professional tax advice or a tax
            return filing.
          </Notice>

          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <label htmlFor="tax-fy-selector" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Financial year
              </label>
              <select
                id="tax-fy-selector"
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

          {/* Tax rule version */}
          {data.tax_rule_version ? (
            <section
              aria-labelledby="tax-rule-heading"
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <h3 id="tax-rule-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-2">
                Tax rules applied
              </h3>
              <dl className="grid gap-2 sm:grid-cols-2 text-sm">
                <div>
                  <dt className="text-slate-600 dark:text-slate-400">Financial year</dt>
                  <dd className="text-slate-900 dark:text-slate-100">{data.tax_rule_version.financial_year}</dd>
                </div>
                <div>
                  <dt className="text-slate-600 dark:text-slate-400">STCG rate</dt>
                  <dd className="text-slate-900 dark:text-slate-100">{data.tax_rule_version.stcg_rate_pct}%</dd>
                </div>
                <div>
                  <dt className="text-slate-600 dark:text-slate-400">LTCG rate</dt>
                  <dd className="text-slate-900 dark:text-slate-100">{data.tax_rule_version.ltcg_rate_pct}%</dd>
                </div>
                <div>
                  <dt className="text-slate-600 dark:text-slate-400">LTCG exemption limit</dt>
                  <dd className="text-slate-900 dark:text-slate-100">
                    {data.tax_rule_version.ltcg_exemption_limit_inr ? formatInr(data.tax_rule_version.ltcg_exemption_limit_inr) : "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-600 dark:text-slate-400">Source</dt>
                  <dd className="text-slate-900 dark:text-slate-100">{data.tax_rule_version.source}</dd>
                </div>
              </dl>
            </section>
          ) : null}

          {/* Tax payable summary */}
          <section
            aria-labelledby="tax-payable-heading"
            className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <h3 id="tax-payable-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-3">
              Tax payable (estimate)
            </h3>
            <div className="grid gap-4 sm:grid-cols-3">
              <TaxKpi label="STCG gain" value={data.stcg_gain_inr} />
              <TaxKpi label="LTCG gain" value={data.ltcg_gain_inr} />
              <TaxKpi label="STCG tax" value={data.stcg_tax_inr} />
              <TaxKpi label="LTCG tax" value={data.ltcg_tax_inr} />
              <TaxKpi label="Total tax payable" value={data.total_tax_inr} emphasis />
            </div>
            <p className="mt-3 text-xs text-slate-600 dark:text-slate-400">
              {data.is_estimate ? "All tax figures above are estimates." : "All tax figures above are backend-computed."}
            </p>
          </section>

          {/* STCG / LTCG classification table */}
          <section
            aria-labelledby="tax-classification-heading"
            className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
                <caption className="sr-only">STCG / LTCG classification with holding period, gain and tax per holding</caption>
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
                  <tr>
                    <th scope="col" className="px-4 py-3">Symbol</th>
                    <th scope="col" className="px-4 py-3">Buy date</th>
                    <th scope="col" className="px-4 py-3">Sell date</th>
                    <th scope="col" className="px-4 py-3 text-center">Holding period (days)</th>
                    <th scope="col" className="px-4 py-3">Classification</th>
                    <th scope="col" className="px-4 py-3 text-right">Gain (INR)</th>
                    <th scope="col" className="px-4 py-3 text-right">Tax (INR)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.holdings.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-6 text-center text-slate-600 dark:text-slate-400">
                        No classified holdings for this financial year.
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
                        <td className="px-4 py-3">
                          <span
                            className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                              holding.classification === "STCG" || holding.classification === "short_term"
                                ? "border-red-200 text-red-800 dark:border-red-900 dark:text-red-300"
                                : "border-emerald-200 text-emerald-800 dark:border-emerald-900 dark:text-emerald-300"
                            }`}
                          >
                            {holding.classification}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                          {formatInr(holding.gain_inr)}
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                          {formatInr(holding.tax_inr)}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
              Holding period is the number of days between buy date and sell date. Classification
              (STCG / LTCG) follows the backend&apos;s tax rules for the selected financial year.
            </p>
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
          title="No tax data"
          description="Select a financial year to load the tax report."
        />
      )}
    </div>
  );
}

function TaxKpi({
  label,
  value,
  emphasis = false,
}: {
  label: string;
  value: string;
  emphasis?: boolean;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
        {label}
      </p>
      <p className={`mt-1 font-mono text-lg font-bold ${
        emphasis ? "text-blue-700 dark:text-blue-400" : "text-slate-900 dark:text-slate-100"
      }`}>
        {formatInr(value)}
      </p>
    </div>
  );
}

function exportCsv(data: TaxReport): void {
  const headers = [
    "Symbol",
    "Instrument",
    "Buy date",
    "Sell date",
    "Holding period (days)",
    "Classification",
    "Gain (INR)",
    "Tax (INR)",
  ];
  const rows = data.holdings.map((h) => [
    h.symbol,
    h.instrument_name ?? "",
    h.buy_date,
    h.sell_date ?? "",
    String(h.holding_period_days),
    h.classification,
    h.gain_inr,
    h.tax_inr,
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
  anchor.download = `dworth-tax-report-${data.financial_year}.csv`;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(url);
}
