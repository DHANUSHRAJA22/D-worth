"use client";

import { useCallback, useMemo, useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { listTransactions } from "@/lib/api";
import { formatDate, formatDecimal } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";
import type { TransactionOut } from "@/lib/types";

type IncomeGroup = "none" | "month" | "year" | "asset";

const INCOME_TYPES = new Set(["dividend", "interest"]);

const GROUP_OPTIONS: Array<{ value: IncomeGroup; label: string }> = [
  { value: "none", label: "None" },
  { value: "month", label: "By month" },
  { value: "year", label: "By year" },
  { value: "asset", label: "By asset" },
];

function monthKey(tradeDate: string): string {
  return tradeDate.slice(0, 7); // "YYYY-MM"
}

function yearKey(tradeDate: string): string {
  return tradeDate.slice(0, 4);
}

/** Dividend and interest income tracking from recorded transactions.
 * Figures are backend-computed; grouping is presentational only. */
export function IncomeView() {
  const fetchTransactions = useCallback(
    (signal: AbortSignal) => listTransactions({ signal }),
    [],
  );

  const result = useApiResource(fetchTransactions, []);

  const [groupBy, setGroupBy] = useState<IncomeGroup>("none");

  const income = useMemo(
    () =>
      (result.data ?? []).filter((t) => INCOME_TYPES.has(t.transaction_type)),
    [result.data],
  );

  const grouped = useMemo(() => {
    if (groupBy === "none") return null;
    const map = new Map<string, TransactionOut[]>();
    for (const tx of income) {
      const key =
        groupBy === "month" ? monthKey(tx.trade_date) :
        groupBy === "year" ? yearKey(tx.trade_date) :
        tx.instrument_name ?? tx.symbol ?? "Unknown";
      const bucket = map.get(key) ?? [];
      bucket.push(tx);
      map.set(key, bucket);
    }
    return map;
  }, [income, groupBy]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Dividend &amp; interest income
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Recorded dividend and interest income from your transactions. Amounts and currency
          are backend-computed; grouping is presentational only.
        </p>
      </div>

      {result.status === "error" && !result.data ? (
        <ErrorState
          title="Unable to load income"
          message={result.error ?? "The income list could not be loaded."}
          onRetry={result.reload}
        />
      ) : result.status === "loading" ? (
        <div className="space-y-2" aria-busy="true">
          <LoadingState label="Loading income…" />
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <label htmlFor="income-group" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Grouping
              </label>
              <select
                id="income-group"
                value={groupBy}
                onChange={(event) => setGroupBy(event.target.value as IncomeGroup)}
                className="mt-1 block rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
              >
                {GROUP_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
            <p className="ml-auto text-xs text-slate-600 dark:text-slate-400" role="status">
              {income.length} income record{income.length === 1 ? "" : "s"}
              {result.refreshing ? " · refreshing…" : ""}
            </p>
          </div>

          {income.length === 0 ? (
            <EmptyState
              title="No dividend or interest income"
              description="Record dividend or interest transactions to see them here."
            />
          ) : grouped ? (
            <div className="space-y-4">
              {[...grouped.entries()].map(([key, items]) => (
                <section
                  key={key}
                  aria-labelledby={`income-group-${key}`}
                  className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
                >
                  <h3 id={`income-group-${key}`} className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-3">
                    {key}
                  </h3>
                  <IncomeTable rows={items} />
                </section>
              ))}
            </div>
          ) : (
            <IncomeTable rows={income} />
          )}

          <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
            Yield on cost requires cost-basis data per position and is computed by the backend;
            it is not shown here until a backend endpoint is available.
          </p>
        </>
      )}
    </div>
  );
}

function IncomeTable({ rows }: { rows: TransactionOut[] }) {
  const sorted = [...rows].sort((a, b) => b.trade_date.localeCompare(a.trade_date));
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
        <caption className="sr-only">Dividend and interest income records</caption>
        <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
          <tr>
            <th scope="col" className="px-4 py-3">Date</th>
            <th scope="col" className="px-4 py-3">Instrument</th>
            <th scope="col" className="px-4 py-3">Type</th>
            <th scope="col" className="px-4 py-3 text-right">Amount</th>
            <th scope="col" className="px-4 py-3 text-right">Currency</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
          {sorted.map((tx) => (
            <tr key={tx.id} className="align-top">
              <td className="px-4 py-3 whitespace-nowrap text-slate-900 dark:text-slate-100">
                <time dateTime={tx.trade_date}>{formatDate(tx.trade_date)}</time>
              </td>
              <td className="px-4 py-3">
                <p className="font-medium text-slate-900 dark:text-slate-100">
                  {tx.symbol ?? tx.instrument_name ?? "—"}
                </p>
              </td>
              <td className="px-4 py-3">
                <span className="inline-flex items-center rounded-full border border-slate-200 px-2.5 py-0.5 text-xs font-medium text-slate-700 dark:border-slate-700 dark:text-slate-300">
                  {tx.transaction_type.charAt(0).toUpperCase() + tx.transaction_type.slice(1)}
                </span>
              </td>
              <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                {tx.net_amount !== null ? `${formatDecimal(tx.net_amount)}` : "—"}
              </td>
              <td className="px-4 py-3 text-right text-slate-600 dark:text-slate-400">
                {tx.currency}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
