"use client";

import { useCallback, useEffect, useState } from "react";

import { MoneyNavHeader } from "@/components/money/MoneyNavHeader";
import { TransactionFormModal } from "@/components/money/TransactionFormModal";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { TiltSurface } from "@/components/ui/TiltSurface";
import { getMMCategories, getMMReport } from "@/lib/api";
import { formatDate, formatInr } from "@/lib/format";
import type { MMCategoryOut, MMReportOut, MMTxType } from "@/lib/types";

export default function MoneyReportsPage() {
  const [period, setPeriod] = useState<string | undefined>(undefined);
  const [data, setData] = useState<MMReportOut | null>(null);
  const [categories, setCategories] = useState<MMCategoryOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [modalType, setModalType] = useState<MMTxType>("expense");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [rep, cats] = await Promise.all([getMMReport(period), getMMCategories()]);
      setData(rep);
      setCategories(cats);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load monthly report.");
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading && !data) return <LoadingState label="Generating report…" />;
  if (error || !data) {
    return (
      <ErrorState
        title="Unable to load monthly report"
        message={error ?? "Please retry."}
        onRetry={() => void load()}
      />
    );
  }

  return (
    <div className="space-y-6">
      <MoneyNavHeader
        title="Monthly Reports"
        subtitle="Immutable historical snapshots computed from stored records — zero automatic carry-forward."
        period={data.period}
        onPeriodChange={setPeriod}
        onQuickExpense={() => {
          setModalType("expense");
          setModalOpen(true);
        }}
        onAddTransaction={() => {
          setModalType("income");
          setModalOpen(true);
        }}
      />

      {/* Historical Period Switcher */}
      <div className="flex flex-wrap items-center gap-2">
        <label className="text-xs font-medium text-[var(--dw-muted)]">Select period:</label>
        <select
          value={data.period.period_key}
          onChange={(e) => setPeriod(e.target.value)}
          className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface)] px-3 py-1.5 text-xs text-[var(--dw-ink)]"
        >
          {data.available_periods.map((p) => (
            <option key={p.period_key} value={p.period_key}>
              {p.label}
            </option>
          ))}
        </select>
      </div>

      {/* Deterministic Natural-Language Summary */}
      <section className="rounded-xl border border-[var(--dw-accent)]/40 bg-[var(--dw-accent-soft)] p-5">
        <p className="text-sm font-medium leading-relaxed text-[var(--dw-ink)]">
          {data.summary_text}
        </p>
        <p className="mt-2 text-[11px] text-[var(--dw-muted)]">
          {data.no_carry_forward_note}
        </p>
      </section>

      {/* Core Report Metrics */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {[
          { label: "Received income", val: formatInr(data.total_income), delta: data.previous_comparison.income_delta },
          { label: "Consumption expenses", val: formatInr(data.total_expenses), delta: data.previous_comparison.expenses_delta },
          { label: "Savings & investments", val: formatInr(data.total_savings), delta: data.previous_comparison.savings_delta },
          { label: "Financial commitments", val: formatInr(data.financial_commitments), delta: data.previous_comparison.commitments_delta },
          { label: "Remaining balance", val: formatInr(data.remaining_available_balance), delta: null },
          { label: "Savings rate", val: `${data.savings_rate_pct}%`, delta: null },
        ].map((item) => (
          <TiltSurface key={item.label} intensity={4} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
            <p className="text-xs text-[var(--dw-muted)]">{item.label}</p>
            <p className="mt-1 dw-display text-2xl font-semibold tabular-nums text-slate-900 dark:text-slate-50">
              {item.val}
            </p>
            {item.delta !== null ? (
              <p className="mt-1 text-[11px] tabular-nums text-[var(--dw-muted)]">
                vs {data.previous_comparison.previous_label}: {Number(item.delta) >= 0 ? "+" : ""}
                {formatInr(item.delta)}
              </p>
            ) : null}
          </TiltSurface>
        ))}
      </div>

      {/* Highlights */}
      <div className="grid gap-5 md:grid-cols-2">
        <section className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
          <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
            Highest spending category
          </h2>
          {data.highest_category ? (
            <div className="mt-2">
              <p className="text-lg font-semibold text-[var(--dw-ink)]">
                {data.highest_category.name}
              </p>
              <p className="text-xs tabular-nums text-[var(--dw-muted)]">
                {formatInr(data.highest_category.amount)} ({data.highest_category.pct}% of expenses)
              </p>
            </div>
          ) : (
            <p className="mt-2 text-xs text-[var(--dw-muted)]">No expenses logged this period.</p>
          )}
        </section>

        <section className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
          <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
            Biggest transaction
          </h2>
          {data.biggest_transaction ? (
            <div className="mt-2">
              <p className="text-lg font-semibold text-[var(--dw-ink)]">
                {data.biggest_transaction.merchant ||
                  data.biggest_transaction.description ||
                  data.biggest_transaction.category_name ||
                  "Expense"}
              </p>
              <p className="text-xs tabular-nums text-[var(--dw-muted)]">
                {formatInr(data.biggest_transaction.amount)} on {formatDate(data.biggest_transaction.tx_date)}
              </p>
            </div>
          ) : (
            <p className="mt-2 text-xs text-[var(--dw-muted)]">No expenses logged this period.</p>
          )}
        </section>
      </div>

      {/* Category Table */}
      <section className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
        <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
          Budget adherence & categories
        </h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[540px] text-left text-xs">
            <thead className="border-b border-[var(--dw-border-color)] text-[var(--dw-muted)]">
              <tr>
                <th className="py-2 pr-3 font-medium">Category</th>
                <th className="py-2 px-3 text-right font-medium">Spent</th>
                <th className="py-2 px-3 text-right font-medium">Share</th>
                <th className="py-2 pl-3 text-right font-medium">Budget limit</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--dw-border-color)]">
              {data.categories.length === 0 ? (
                <tr>
                  <td colSpan={4} className="py-6 text-center text-[var(--dw-muted)]">
                    No category spending recorded for this period.
                  </td>
                </tr>
              ) : (
                data.categories.map((c) => (
                  <tr key={c.category_id ?? c.category_name}>
                    <td className="py-2 pr-3 font-medium text-[var(--dw-ink)]">{c.category_name}</td>
                    <td className="py-2 px-3 text-right tabular-nums text-[var(--dw-ink)]">{formatInr(c.total_amount)}</td>
                    <td className="py-2 px-3 text-right tabular-nums text-[var(--dw-muted)]">{c.pct_of_expenses}%</td>
                    <td className="py-2 pl-3 text-right tabular-nums text-[var(--dw-muted)]">
                      {c.budget_limit ? formatInr(c.budget_limit) : "—"}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <TransactionFormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        categories={categories}
        initialType={modalType}
        quickExpenseMode={modalType === "expense"}
        onSaved={() => void load()}
      />
    </div>
  );
}
