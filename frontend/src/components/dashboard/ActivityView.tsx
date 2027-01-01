"use client";

import { useCallback, useMemo, useState } from "react";

import { useDashboard } from "@/components/dashboard/DashboardContext";
import { SupersedeTransactionModal } from "@/components/dashboard/SupersedeTransactionModal";
import { TransactionFormModal } from "@/components/dashboard/TransactionFormModal";
import { TransactionTypeBadge } from "@/components/dashboard/TransactionTypeBadge";
import { ManualBadge, SourceLabel } from "@/components/provenance";
import { EmptyState, ErrorState, Skeleton, StatusPill } from "@/components/ui/States";
import { listAccounts, listTransactions } from "@/lib/api";
import { formatDate, formatDecimal, humanize } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";
import type { TransactionOut } from "@/lib/types";

const TYPE_OPTIONS = [
  "buy",
  "sell",
  "dividend",
  "interest",
  "bonus",
  "transfer_in",
  "transfer_out",
];

/** Activity: transaction history with provenance, manual entries and corrections. */
export function ActivityView() {
  const { dataVersion } = useDashboard();
  const [typeFilter, setTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "posted" | "superseded">("all");
  const [formOpen, setFormOpen] = useState(false);
  const [superseding, setSuperseding] = useState<TransactionOut | null>(null);

  // The fetchers close over nothing that changes; useApiResource refetches
  // whenever its deps ([dataVersion]) change.
  const transactionsRes = useApiResource(
    useCallback((signal: AbortSignal) => listTransactions({ signal }), []),
    [dataVersion],
  );
  const accountsRes = useApiResource(
    useCallback((signal: AbortSignal) => listAccounts(signal), []),
    [dataVersion],
  );

  const accountLabelById = useMemo(() => {
    const map = new Map<string, string>();
    for (const account of accountsRes.data ?? []) {
      map.set(account.id, account.label);
    }
    return map;
  }, [accountsRes.data]);

  const transactions = useMemo(() => transactionsRes.data ?? [], [transactionsRes.data]);
  const visible = useMemo(() => {
    return transactions.filter((transaction) => {
      if (typeFilter && transaction.transaction_type !== typeFilter) return false;
      if (statusFilter !== "all" && transaction.status !== statusFilter) return false;
      return true;
    });
  }, [transactions, typeFilter, statusFilter]);

  function canSupersede(transaction: TransactionOut): boolean {
    return transaction.status === "posted" && transaction.provider_code === null;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
            Activity
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Every recorded transaction with its provenance. Corrections supersede — history is
            never overwritten.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setFormOpen(true)}
          className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
        >
          <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
            <path d="M10.75 4.75a.75.75 0 0 0-1.5 0v4.5h-4.5a.75.75 0 0 0 0 1.5h4.5v4.5a.75.75 0 0 0 1.5 0v-4.5h4.5a.75.75 0 0 0 0-1.5h-4.5v-4.5Z" />
          </svg>
          Record sell / dividend
        </button>
      </div>

      {transactionsRes.status === "error" && !transactionsRes.data ? (
        <ErrorState
          title="Unable to load activity"
          message={transactionsRes.error ?? "The transaction list could not be loaded."}
          onRetry={transactionsRes.reload}
        />
      ) : null}

      {transactionsRes.status === "loading" && !transactionsRes.data ? (
        <div className="space-y-2" aria-busy="true">
          <Skeleton className="h-12" />
          <Skeleton className="h-12" />
          <Skeleton className="h-12" />
        </div>
      ) : null}

      {transactionsRes.data ? (
        <>
          <div className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div>
              <label htmlFor="activity-type" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Type
              </label>
              <select
                id="activity-type"
                value={typeFilter}
                onChange={(event) => setTypeFilter(event.target.value)}
                className="mt-1 block rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
              >
                <option value="">All types</option>
                {TYPE_OPTIONS.map((type) => (
                  <option key={type} value={type}>
                    {humanize(type)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="activity-status" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Status
              </label>
              <select
                id="activity-status"
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value as "all" | "posted" | "superseded")}
                className="mt-1 block rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
              >
                <option value="all">All</option>
                <option value="posted">Posted</option>
                <option value="superseded">Superseded</option>
              </select>
            </div>
            <p className="ml-auto text-xs text-slate-600 dark:text-slate-400" role="status">
              {visible.length} of {transactions.length} shown
              {transactionsRes.refreshing ? " · refreshing…" : ""}
            </p>
          </div>

          {visible.length === 0 ? (
            <EmptyState
              title={transactions.length === 0 ? "No transactions yet" : "No transactions match the filters"}
              description={
                transactions.length === 0
                  ? "Use “Add investment” for market instruments, or record a sell/dividend here."
                  : "Adjust the type or status filters above."
              }
            />
          ) : (
            <>
              {/* Desktop table */}
              <div className="hidden overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900 lg:block">
                <table className="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
                  <caption className="sr-only">Transaction history with provenance</caption>
                  <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
                    <tr>
                      <th scope="col" className="px-4 py-3">Date</th>
                      <th scope="col" className="px-4 py-3">Type</th>
                      <th scope="col" className="px-4 py-3">Instrument</th>
                      <th scope="col" className="px-4 py-3">Account</th>
                      <th scope="col" className="px-4 py-3 text-right">Quantity</th>
                      <th scope="col" className="px-4 py-3 text-right">Unit price</th>
                      <th scope="col" className="px-4 py-3 text-right">Net amount</th>
                      <th scope="col" className="px-4 py-3">Status &amp; provenance</th>
                      <th scope="col" className="px-4 py-3"><span className="sr-only">Actions</span></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {visible.map((transaction) => (
                      <tr key={transaction.id} className="align-top">
                        <td className="whitespace-nowrap px-4 py-3.5 text-slate-900 dark:text-slate-100">
                          <time dateTime={transaction.trade_date}>{formatDate(transaction.trade_date)}</time>
                        </td>
                        <td className="px-4 py-3.5">
                          <TransactionTypeBadge type={transaction.transaction_type} />
                        </td>
                        <td className="px-4 py-3.5">
                          <p className="font-medium text-slate-900 dark:text-slate-100">
                            {transaction.symbol ?? transaction.instrument_name ?? "—"}
                          </p>
                          {transaction.instrument_name && transaction.symbol ? (
                            <p className="text-xs text-slate-600 dark:text-slate-400">{transaction.instrument_name}</p>
                          ) : null}
                          {transaction.exchange ? (
                            <p className="text-xs text-slate-600 dark:text-slate-400">{transaction.exchange}</p>
                          ) : null}
                        </td>
                        <td className="px-4 py-3.5 text-slate-700 dark:text-slate-300">
                          {accountLabelById.get(transaction.account_id) ?? "Unknown account"}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-right font-mono text-slate-900 dark:text-slate-100">
                          {transaction.quantity !== null ? formatDecimal(transaction.quantity) : "—"}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-right">
                          {transaction.unit_price !== null ? (
                            <span className="font-mono text-slate-900 dark:text-slate-100">
                              {formatDecimal(transaction.unit_price)}{" "}
                              <span className="font-sans text-xs text-slate-600 dark:text-slate-400">
                                {transaction.currency}
                              </span>
                            </span>
                          ) : (
                            <span className="text-slate-500 dark:text-slate-400">—</span>
                          )}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-right font-mono font-semibold text-slate-900 dark:text-slate-100">
                          {transaction.net_amount !== null
                            ? `${formatDecimal(transaction.net_amount)} ${transaction.currency}`
                            : "—"}
                        </td>
                        <td className="px-4 py-3.5">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <StatusPill status={transaction.status} />
                            {transaction.is_user_entered ? <ManualBadge /> : null}
                            {transaction.provider_code ? (
                              <SourceLabel source={transaction.provider_code} label="Via" />
                            ) : null}
                            {transaction.unit_price_source ? (
                              <span className="text-xs text-slate-600 dark:text-slate-400">
                                Price: {transaction.unit_price_source}
                                {transaction.unit_price_as_of ? ` (${formatDate(transaction.unit_price_as_of)})` : ""}
                              </span>
                            ) : null}
                            {transaction.supersedes_transaction_id ? (
                              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                                Corrects an earlier entry
                              </span>
                            ) : null}
                          </div>
                        </td>
                        <td className="px-4 py-3.5">
                          {canSupersede(transaction) ? (
                            <button
                              type="button"
                              onClick={() => setSuperseding(transaction)}
                              aria-label={`Correct ${transaction.transaction_type} of ${transaction.symbol ?? transaction.instrument_name ?? "transaction"} dated ${transaction.trade_date}`}
                              className="min-h-9 rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800"
                            >
                              Correct
                            </button>
                          ) : (
                            <span className="text-xs text-slate-400 dark:text-slate-500">—</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Mobile / tablet cards */}
              <ul className="space-y-3 lg:hidden">
                {visible.map((transaction) => (
                  <li
                    key={transaction.id}
                    className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-2">
                        <TransactionTypeBadge type={transaction.transaction_type} />
                        <StatusPill status={transaction.status} />
                      </div>
                      <p className="text-xs text-slate-600 dark:text-slate-400">
                        <time dateTime={transaction.trade_date}>{formatDate(transaction.trade_date)}</time>
                      </p>
                    </div>
                    <p className="mt-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
                      {transaction.symbol ?? transaction.instrument_name ?? "—"}
                      {transaction.exchange ? (
                        <span className="ml-1.5 text-xs font-normal text-slate-600 dark:text-slate-400">
                          {transaction.exchange}
                        </span>
                      ) : null}
                    </p>
                    <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
                      <div>
                        <dt className="text-slate-600 dark:text-slate-400">Account</dt>
                        <dd className="font-medium text-slate-900 dark:text-slate-100">
                          {accountLabelById.get(transaction.account_id) ?? "Unknown"}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-600 dark:text-slate-400">Quantity</dt>
                        <dd className="font-mono font-medium text-slate-900 dark:text-slate-100">
                          {transaction.quantity !== null ? formatDecimal(transaction.quantity) : "—"}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-600 dark:text-slate-400">Unit price</dt>
                        <dd className="font-mono font-medium text-slate-900 dark:text-slate-100">
                          {transaction.unit_price !== null
                            ? `${formatDecimal(transaction.unit_price)} ${transaction.currency}`
                            : "—"}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-600 dark:text-slate-400">Net amount</dt>
                        <dd className="font-mono font-semibold text-slate-900 dark:text-slate-100">
                          {transaction.net_amount !== null
                            ? `${formatDecimal(transaction.net_amount)} ${transaction.currency}`
                            : "—"}
                        </dd>
                      </div>
                    </dl>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      {transaction.is_user_entered ? <ManualBadge /> : null}
                      {transaction.provider_code ? (
                        <SourceLabel source={transaction.provider_code} label="Via" />
                      ) : null}
                      {transaction.unit_price_as_of ? (
                        <span className="text-xs text-slate-600 dark:text-slate-400">
                          Price as of {formatDate(transaction.unit_price_as_of)}
                        </span>
                      ) : null}
                      {transaction.supersedes_transaction_id ? (
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                          Corrects an earlier entry
                        </span>
                      ) : null}
                    </div>
                    {canSupersede(transaction) ? (
                      <button
                        type="button"
                        onClick={() => setSuperseding(transaction)}
                        aria-label={`Correct ${transaction.transaction_type} of ${transaction.symbol ?? transaction.instrument_name ?? "transaction"} dated ${transaction.trade_date}`}
                        className="mt-3 min-h-11 w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800"
                      >
                        Correct
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>

              <p className="text-xs text-slate-600 dark:text-slate-400">
                Recorded entries are user-entered cost basis valued against recorded market prices.
                Provider-synced rows cannot be manually corrected.
              </p>
            </>
          )}
        </>
      ) : null}

      {formOpen ? (
        <TransactionFormModal
          accounts={accountsRes.data ?? []}
          onClose={() => setFormOpen(false)}
          onSaved={async () => {
            transactionsRes.reload();
          }}
        />
      ) : null}

      {superseding ? (
        <SupersedeTransactionModal
          transaction={superseding}
          onClose={() => setSuperseding(null)}
          onSaved={async () => {
            transactionsRes.reload();
          }}
        />
      ) : null}
    </div>
  );
}