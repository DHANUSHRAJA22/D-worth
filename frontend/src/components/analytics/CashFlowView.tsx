"use client";

import { useCallback, useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { getCashFlow } from "@/lib/api";
import { formatInr } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";

type GroupBy = "daily" | "weekly" | "monthly" | "quarterly" | "annual";

const GROUP_BY_OPTIONS: Array<{ value: GroupBy; label: string }> = [
  { value: "daily", label: "Daily" },
  { value: "weekly", label: "Weekly" },
  { value: "monthly", label: "Monthly" },
  { value: "quarterly", label: "Quarterly" },
  { value: "annual", label: "Annual" },
];

/** Cash flow statement: inflows, outflows, net and running balance per period. */
export function CashFlowView() {
  const [groupBy, setGroupBy] = useState<GroupBy>("monthly");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");

  const fetchCashFlow = useCallback(
    (signal: AbortSignal) =>
      getCashFlow({ fromDate, toDate, groupBy, signal }),
    [fromDate, toDate, groupBy],
  );

  const result = useApiResource(fetchCashFlow, [fromDate, toDate, groupBy]);

  const data = result.data;
  const points = data?.points ?? [];
  const totals = data?.totals;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Cash flow statement
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Inflows, outflows, net and running balance per period. Figures are backend-computed
          from recorded transactions and valuations.
        </p>
      </div>

      {/* Controls */}
      <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <div>
            <label htmlFor="cashflow-group-by" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              Grouping
            </label>
            <select
              id="cashflow-group-by"
              value={groupBy}
              onChange={(event) => setGroupBy(event.target.value as GroupBy)}
              className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
            >
              {GROUP_BY_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="cashflow-from" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              From
            </label>
            <input
              id="cashflow-from"
              type="date"
              value={fromDate}
              onChange={(event) => setFromDate(event.target.value)}
              className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          <div>
            <label htmlFor="cashflow-to" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              To
            </label>
            <input
              id="cashflow-to"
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
      </section>

      {result.status === "error" && !result.data ? (
        <ErrorState
          title="Unable to load cash flow"
          message={result.error ?? "The cash flow statement could not be loaded."}
          onRetry={result.reload}
        />
      ) : data ? (
        <>
          {points.length === 0 ? (
            <EmptyState
              title="No cash flow data"
              description="No recorded transactions fall within the selected period and grouping."
            />
          ) : (
            <>
              <section
                aria-labelledby="cashflow-table-heading"
                className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
                    <caption className="sr-only">
                      Cash flow by period ({data.group_by}) with inflows, outflows, net and running balance
                    </caption>
                    <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
                      <tr>
                        <th scope="col" className="px-4 py-3">Period</th>
                        <th scope="col" className="px-4 py-3 text-right">Inflows</th>
                        <th scope="col" className="px-4 py-3 text-right">Outflows</th>
                        <th scope="col" className="px-4 py-3 text-right">Net</th>
                        <th scope="col" className="px-4 py-3 text-right">Running balance</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {points.map((point) => (
                        <tr key={point.period} className="align-top">
                          <td className="px-4 py-3 whitespace-nowrap text-slate-900 dark:text-slate-100">
                            {point.period}
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                            {formatInr(point.inflows)}
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                            {formatInr(point.outflows)}
                          </td>
                          <td className="px-4 py-3 text-right font-mono font-semibold">
                            <span
                              className={`${
                                point.net.startsWith("-")
                                  ? "text-red-800 dark:text-red-300"
                                  : "text-slate-900 dark:text-slate-100"
                              }`}
                            >
                              {formatInr(point.net)}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                            {formatInr(point.running_balance)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                    {totals ? (
                      <tfoot className="bg-slate-50 dark:bg-slate-800/40">
                        <tr>
                          <th scope="row" className="px-4 py-3 font-semibold text-slate-900 dark:text-slate-100">
                            Totals
                          </th>
                          <td className="px-4 py-3 text-right font-mono font-semibold text-slate-900 dark:text-slate-100">
                            {formatInr(totals.inflows)}
                          </td>
                          <td className="px-4 py-3 text-right font-mono font-semibold text-slate-900 dark:text-slate-100">
                            {formatInr(totals.outflows)}
                          </td>
                          <td className="px-4 py-3 text-right font-mono font-semibold text-slate-900 dark:text-slate-100">
                            {formatInr(totals.net)}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <span className="text-xs text-slate-600 dark:text-slate-400">
                              (final balance above)
                            </span>
                          </td>
                        </tr>
                      </tfoot>
                    ) : null}
                  </table>
                </div>
                {data.group_by && (
                  <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
                    Grouped by {data.group_by.charAt(0).toUpperCase() + data.group_by.slice(1)}.
                    Running balance accumulates across periods in chronological order.
                  </p>
                )}
              </section>
              {result.refreshing ? (
                <p className="mt-2 text-xs text-slate-600 dark:text-slate-400" role="status">
                  Refreshing…
                </p>
              ) : null}
            </>
          )}
        </>
      ) : result.status === "loading" ? (
        <div className="space-y-2" aria-busy="true">
          <LoadingState label="Loading cash flow…" />
        </div>
      ) : null}
    </div>
  );
}
