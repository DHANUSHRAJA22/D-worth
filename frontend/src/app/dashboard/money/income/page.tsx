"use client";

import { useCallback, useEffect, useState } from "react";

import { MoneyNavHeader } from "@/components/money/MoneyNavHeader";
import { TransactionFormModal } from "@/components/money/TransactionFormModal";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { TiltSurface } from "@/components/ui/TiltSurface";
import {
  getMMCategories,
  getMMOverview,
  getMMTransactions,
  updateMMTransaction,
} from "@/lib/api";
import { formatDate, formatInr, humanize } from "@/lib/format";
import type { MMCategoryOut, MMPeriodInfo, MMTransactionOut, MMTxType } from "@/lib/types";

export default function IncomeManagementPage() {
  const [period, setPeriod] = useState<string | undefined>(undefined);
  const [periodInfo, setPeriodInfo] = useState<MMPeriodInfo | undefined>(undefined);
  const [incomeRows, setIncomeRows] = useState<MMTransactionOut[]>([]);
  const [categories, setCategories] = useState<MMCategoryOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [modalType, setModalType] = useState<MMTxType>("income");
  const [quickExpense, setQuickExpense] = useState(false);
  const [editing, setEditing] = useState<MMTransactionOut | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, txs, cats] = await Promise.all([
        getMMOverview(period),
        getMMTransactions({ period, tx_type: "income", include_excluded: true }),
        getMMCategories(),
      ]);
      setPeriodInfo(ov.period);
      setIncomeRows(txs);
      setCategories(cats);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load income.");
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => {
    void load();
  }, [load]);

  const received = incomeRows.filter((r) => !r.is_excluded && (r.income_status ?? "received") === "received");
  const expected = incomeRows.filter((r) => !r.is_excluded && r.income_status === "expected");
  const totalReceived = received.reduce((acc, r) => acc + Number(r.amount), 0);
  const totalExpected = expected.reduce((acc, r) => acc + Number(r.amount), 0);

  async function markReceived(tx: MMTransactionOut) {
    await updateMMTransaction(tx.id, { income_status: "received" });
    await load();
  }

  return (
    <div className="space-y-6">
      <MoneyNavHeader
        title="Income Management"
        subtitle="Only received income counts in your available balance. Expected income stays strictly separate."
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
          setModalType("income");
          setQuickExpense(false);
          setModalOpen(true);
        }}
      />

      {loading ? (
        <LoadingState label="Loading income…" />
      ) : error ? (
        <ErrorState title="Unable to load income" message={error} onRetry={() => void load()} />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            <TiltSurface intensity={4} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
              <p className="text-xs font-medium text-[var(--dw-muted)]">Received income (counted in balance)</p>
              <p className="mt-1 dw-display text-3xl font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
                {formatInr(totalReceived.toFixed(2))}
              </p>
              <p className="mt-1 text-xs text-[var(--dw-muted)]">{received.length} entries</p>
            </TiltSurface>
            <TiltSurface intensity={4} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
              <p className="text-xs font-medium text-[var(--dw-muted)]">Expected income (not in balance yet)</p>
              <p className="mt-1 dw-display text-3xl font-semibold tabular-nums text-amber-700 dark:text-amber-400">
                {formatInr(totalExpected.toFixed(2))}
              </p>
              <p className="mt-1 text-xs text-[var(--dw-muted)]">{expected.length} upcoming entries</p>
            </TiltSurface>
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <section className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
              <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
                Received
              </h2>
              <div className="mt-3 divide-y divide-[var(--dw-border-color)] text-xs">
                {received.length === 0 ? (
                  <p className="py-6 text-[var(--dw-muted)]">No received income logged in this period.</p>
                ) : (
                  received.map((tx) => (
                    <div key={tx.id} className="flex items-center justify-between py-2.5">
                      <div>
                        <p className="font-medium text-[var(--dw-ink)]">
                          {tx.description || tx.merchant || tx.category_name || "Income"}
                        </p>
                        <p className="text-[11px] text-[var(--dw-muted)]">
                          {formatDate(tx.tx_date)} · {tx.category_name ?? "Income"}
                          {tx.is_recurring ? ` · Recurring ${humanize(tx.recurring_frequency ?? "monthly")}` : ""}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
                          +{formatInr(tx.amount)}
                        </span>
                        <button
                          type="button"
                          onClick={() => {
                            setEditing(tx);
                            setModalType("income");
                            setQuickExpense(false);
                            setModalOpen(true);
                          }}
                          className="text-[var(--dw-accent)] hover:underline dark:text-[var(--dw-accent-ink)]"
                        >
                          Edit
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </section>

            <section className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
              <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
                Expected & upcoming
              </h2>
              <div className="mt-3 divide-y divide-[var(--dw-border-color)] text-xs">
                {expected.length === 0 ? (
                  <p className="py-6 text-[var(--dw-muted)]">No expected income scheduled.</p>
                ) : (
                  expected.map((tx) => (
                    <div key={tx.id} className="flex items-center justify-between py-2.5">
                      <div>
                        <p className="font-medium text-[var(--dw-ink)]">
                          {tx.description || tx.merchant || tx.category_name || "Expected income"}
                        </p>
                        <p className="text-[11px] text-[var(--dw-muted)]">
                          Expected {formatDate(tx.tx_date)} · {tx.category_name ?? "Income"}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold tabular-nums text-amber-700 dark:text-amber-400">
                          {formatInr(tx.amount)}
                        </span>
                        <button
                          type="button"
                          onClick={() => void markReceived(tx)}
                          className="rounded-md bg-[var(--dw-accent)] px-2.5 py-1 text-[11px] font-medium text-white hover:bg-[var(--dw-accent-hover)]"
                        >
                          Mark received
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </section>
          </div>
        </>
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
