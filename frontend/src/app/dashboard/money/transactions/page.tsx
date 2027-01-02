"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import { MoneyNavHeader } from "@/components/money/MoneyNavHeader";
import { TransactionFormModal } from "@/components/money/TransactionFormModal";
import { ErrorState, LoadingState } from "@/components/ui/States";
import {
  deleteMMTransaction,
  duplicateMMTransaction,
  getMMCategories,
  getMMOverview,
  getMMTransactions,
  syncMMFromDworth,
  updateMMTransaction,
} from "@/lib/api";
import { formatDate, formatInr, humanize } from "@/lib/format";
import type { MMCategoryOut, MMPeriodInfo, MMTransactionOut, MMTxType } from "@/lib/types";

function TransactionsInner() {
  const searchParams = useSearchParams();
  const [period, setPeriod] = useState<string | undefined>(undefined);
  const [periodInfo, setPeriodInfo] = useState<MMPeriodInfo | undefined>(undefined);
  const [rows, setRows] = useState<MMTransactionOut[]>([]);
  const [categories, setCategories] = useState<MMCategoryOut[]>([]);
  const [txTypeFilter, setTxTypeFilter] = useState(searchParams.get("tx_type") ?? "");
  const [categoryFilter, setCategoryFilter] = useState(searchParams.get("category_id") ?? "");
  const [paymentFilter, setPaymentFilter] = useState("");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("date_desc");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);

  const [modalOpen, setModalOpen] = useState(false);
  const [quickExpense, setQuickExpense] = useState(false);
  const [modalType, setModalType] = useState<MMTxType>("expense");
  const [editing, setEditing] = useState<MMTransactionOut | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, txs, cats] = await Promise.all([
        getMMOverview(period),
        getMMTransactions({
          period,
          tx_type: txTypeFilter || undefined,
          category_id: categoryFilter || undefined,
          payment_method: paymentFilter || undefined,
          search: search || undefined,
          sort,
          include_excluded: true,
        }),
        getMMCategories(),
      ]);
      setPeriodInfo(ov.period);
      setRows(txs);
      setCategories(cats);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load transactions.");
    } finally {
      setLoading(false);
    }
  }, [period, txTypeFilter, categoryFilter, paymentFilter, search, sort]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleToggleExclude(tx: MMTransactionOut) {
    await updateMMTransaction(tx.id, { is_excluded: !tx.is_excluded });
    await load();
  }

  async function handleDuplicate(tx: MMTransactionOut) {
    await duplicateMMTransaction(tx.id);
    await load();
  }

  async function handleDelete(tx: MMTransactionOut) {
    if (!window.confirm(`Delete "${tx.description || tx.merchant || humanize(tx.tx_type)}" (${formatInr(tx.amount)})?`)) {
      return;
    }
    await deleteMMTransaction(tx.id);
    await load();
  }

  async function handleSync() {
    setSyncing(true);
    try {
      await syncMMFromDworth(period ?? periodInfo?.period_key);
      await load();
    } finally {
      setSyncing(false);
    }
  }

  return (
    <div className="space-y-5">
      <MoneyNavHeader
        title="Transactions"
        subtitle="Manual entries and synced D-worth records. Exclude synced rows anytime without touching source modules."
        period={periodInfo}
        onPeriodChange={setPeriod}
        onQuickExpense={() => {
          setEditing(null);
          setModalType("expense");
          setQuickExpense(true);
          setModalOpen(true);
        }}
        onAddTransaction={() => {
          setEditing(null);
          setModalType("expense");
          setQuickExpense(false);
          setModalOpen(true);
        }}
        onSync={() => void handleSync()}
        syncing={syncing}
      />

      {/* Filter bar */}
      <div className="flex flex-wrap gap-2 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-3">
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search merchant, note, account…"
          className="min-w-[190px] flex-1 rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-1.5 text-xs text-[var(--dw-ink)]"
        />
        <select
          value={txTypeFilter}
          onChange={(e) => setTxTypeFilter(e.target.value)}
          className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-2.5 py-1.5 text-xs text-[var(--dw-ink)]"
        >
          <option value="">All types</option>
          <option value="expense">Expense</option>
          <option value="income">Income</option>
          <option value="savings">Savings</option>
          <option value="commitment">Commitment</option>
          <option value="transfer">Transfer</option>
        </select>
        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-2.5 py-1.5 text-xs text-[var(--dw-ink)]"
        >
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <select
          value={paymentFilter}
          onChange={(e) => setPaymentFilter(e.target.value)}
          className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-2.5 py-1.5 text-xs text-[var(--dw-ink)]"
        >
          <option value="">All methods</option>
          <option value="upi">UPI</option>
          <option value="credit_card">Credit card</option>
          <option value="debit_card">Debit card</option>
          <option value="cash">Cash</option>
          <option value="bank_transfer">Bank transfer</option>
        </select>
        <select
          value={sort}
          onChange={(e) => setSort(e.target.value)}
          className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-2.5 py-1.5 text-xs text-[var(--dw-ink)]"
        >
          <option value="date_desc">Newest first</option>
          <option value="date_asc">Oldest first</option>
          <option value="amount_desc">Highest amount</option>
          <option value="amount_asc">Lowest amount</option>
        </select>
      </div>

      {loading ? (
        <LoadingState label="Loading transactions…" />
      ) : error ? (
        <ErrorState title="Could not load transactions" message={error} onRetry={() => void load()} />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)]">
          <table className="w-full min-w-[780px] text-left text-xs">
            <thead className="border-b border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] text-[var(--dw-muted)]">
              <tr>
                <th className="px-4 py-2.5 font-medium">Date</th>
                <th className="px-3 py-2.5 font-medium">Entry</th>
                <th className="px-3 py-2.5 font-medium">Type & Category</th>
                <th className="px-3 py-2.5 font-medium">Method / Card</th>
                <th className="px-3 py-2.5 text-right font-medium">Amount</th>
                <th className="px-4 py-2.5 text-right font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--dw-border-color)]">
              {rows.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-12 text-center text-[var(--dw-muted)]">
                    No matching transactions for this period.
                  </td>
                </tr>
              ) : (
                rows.map((tx) => (
                  <tr key={tx.id} className={tx.is_excluded ? "opacity-55" : undefined}>
                    <td className="whitespace-nowrap px-4 py-3 tabular-nums text-[var(--dw-muted)]">
                      {formatDate(tx.tx_date)}
                    </td>
                    <td className="px-3 py-3">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-medium text-[var(--dw-ink)]">
                          {tx.description || tx.merchant || tx.category_name || humanize(tx.tx_type)}
                        </span>
                        {tx.is_synced ? (
                          <span className="rounded bg-[var(--dw-surface-subtle)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--dw-muted)]">
                            Synced · {humanize(tx.sync_status ?? "scheduled")}
                          </span>
                        ) : (
                          <span className="rounded bg-[var(--dw-accent-soft)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]">
                            Manual
                          </span>
                        )}
                        {tx.commitment_kind === "card_bill_payment" ? (
                          <span className="rounded bg-[var(--dw-surface-subtle)] px-1.5 py-0.5 text-[10px] text-[var(--dw-muted)]">
                            No double-count
                          </span>
                        ) : null}
                        {tx.income_status === "expected" ? (
                          <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                            Expected
                          </span>
                        ) : null}
                      </div>
                      {tx.merchant && tx.description ? (
                        <p className="text-[11px] text-[var(--dw-muted)]">{tx.merchant}</p>
                      ) : null}
                    </td>
                    <td className="px-3 py-3 text-[var(--dw-muted)]">
                      <span className="font-medium text-[var(--dw-ink)]">{humanize(tx.tx_type)}</span>
                      {tx.category_name ? ` · ${tx.category_name}` : ""}
                    </td>
                    <td className="px-3 py-3 text-[var(--dw-muted)]">
                      {humanize(tx.payment_method)}
                      {tx.card_label ? ` · ${tx.card_label}` : tx.account_label ? ` · ${tx.account_label}` : ""}
                    </td>
                    <td className="whitespace-nowrap px-3 py-3 text-right font-semibold tabular-nums text-[var(--dw-ink)]">
                      {tx.tx_type === "income" ? "+" : tx.tx_type === "transfer" ? "" : "-"}
                      {formatInr(tx.amount)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => void handleToggleExclude(tx)}
                          className="rounded px-1.5 py-1 text-[11px] text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)] hover:text-[var(--dw-ink)]"
                        >
                          {tx.is_excluded ? "Include" : "Exclude"}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setEditing(tx);
                            setQuickExpense(false);
                            setModalOpen(true);
                          }}
                          className="rounded px-1.5 py-1 text-[11px] text-[var(--dw-accent)] hover:bg-[var(--dw-surface-subtle)] dark:text-[var(--dw-accent-ink)]"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleDuplicate(tx)}
                          className="rounded px-1.5 py-1 text-[11px] text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)]"
                        >
                          Copy
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleDelete(tx)}
                          className="rounded px-1.5 py-1 text-[11px] text-red-600 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950/40"
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      <TransactionFormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        categories={categories}
        initialType={modalType}
        quickExpenseMode={quickExpense}
        editing={editing}
        onSaved={() => void load()}
      />
    </div>
  );
}

export default function TransactionsPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading transactions…" />}>
      <TransactionsInner />
    </Suspense>
  );
}
