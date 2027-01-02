"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { MoneyNavHeader } from "@/components/money/MoneyNavHeader";
import { TransactionFormModal } from "@/components/money/TransactionFormModal";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { TiltSurface } from "@/components/ui/TiltSurface";
import { getMMCategories, getMMExpenseAnalytics } from "@/lib/api";
import { formatCompactInr, formatDate, formatInr, humanize } from "@/lib/format";
import type { MMCategoryOut, MMExpenseAnalyticsOut, MMTxType } from "@/lib/types";

export default function ExpenseAnalyticsPage() {
  const [period, setPeriod] = useState<string | undefined>(undefined);
  const [paymentMethod, setPaymentMethod] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [merchantFilter, setMerchantFilter] = useState("");
  const [data, setData] = useState<MMExpenseAnalyticsOut | null>(null);
  const [categories, setCategories] = useState<MMCategoryOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [quickExpense, setQuickExpense] = useState(true);
  const [modalType, setModalType] = useState<MMTxType>("expense");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [res, cats] = await Promise.all([
        getMMExpenseAnalytics({
          period,
          payment_method: paymentMethod || undefined,
          category_id: categoryFilter || undefined,
          merchant: merchantFilter || undefined,
        }),
        getMMCategories(),
      ]);
      setData(res);
      setCategories(cats);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load expense analytics.");
    } finally {
      setLoading(false);
    }
  }, [period, paymentMethod, categoryFilter, merchantFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading && !data) return <LoadingState label="Loading expense analytics…" />;
  if (error || !data) {
    return (
      <ErrorState
        title="Unable to load expense analytics"
        message={error ?? "Please retry."}
        onRetry={() => void load()}
      />
    );
  }

  const donutData = data.categories
    .filter((c) => Number(c.total_amount) > 0)
    .map((c) => ({ name: c.category_name, value: Number(c.total_amount), color: c.color }));

  return (
    <div className="space-y-6">
      <MoneyNavHeader
        title="Expense Analytics"
        subtitle="Where is my money going? Consumption spending only — SIPs, EMIs, and card bill payments are excluded."
        period={data.period}
        onPeriodChange={setPeriod}
        onQuickExpense={() => {
          setModalType("expense");
          setQuickExpense(true);
          setModalOpen(true);
        }}
        onAddTransaction={() => {
          setModalType("expense");
          setQuickExpense(false);
          setModalOpen(true);
        }}
      />

      {/* Filters */}
      <div className="flex flex-wrap gap-2 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-3">
        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-1.5 text-xs text-[var(--dw-ink)]"
        >
          <option value="">All categories</option>
          {categories
            .filter((c) => c.tx_type === "expense")
            .map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
        </select>
        <select
          value={paymentMethod}
          onChange={(e) => setPaymentMethod(e.target.value)}
          className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-1.5 text-xs text-[var(--dw-ink)]"
        >
          <option value="">All payment methods</option>
          <option value="upi">UPI</option>
          <option value="credit_card">Credit card</option>
          <option value="debit_card">Debit card</option>
          <option value="cash">Cash</option>
          <option value="bank_transfer">Bank transfer</option>
          <option value="other">Other</option>
        </select>
        <input
          type="text"
          value={merchantFilter}
          onChange={(e) => setMerchantFilter(e.target.value)}
          placeholder="Filter merchant…"
          className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-1.5 text-xs text-[var(--dw-ink)]"
        />
        {categoryFilter || paymentMethod || merchantFilter ? (
          <button
            type="button"
            onClick={() => {
              setCategoryFilter("");
              setPaymentMethod("");
              setMerchantFilter("");
            }}
            className="rounded-lg px-2.5 py-1.5 text-xs font-medium text-[var(--dw-accent)] hover:underline dark:text-[var(--dw-accent-ink)]"
          >
            Clear filters
          </button>
        ) : null}
      </div>

      {/* Top stats + deterministic insights */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <TiltSurface intensity={4} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
          <p className="text-xs text-[var(--dw-muted)]">Total expenses</p>
          <p className="mt-1 dw-display text-2xl font-semibold tabular-nums text-slate-900 dark:text-slate-50">
            {formatInr(data.total_expenses)}
          </p>
        </TiltSurface>
        <TiltSurface intensity={4} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
          <p className="text-xs text-[var(--dw-muted)]">Previous period</p>
          <p className="mt-1 dw-display text-2xl font-semibold tabular-nums text-slate-900 dark:text-slate-50">
            {formatInr(data.previous_total_expenses)}
          </p>
        </TiltSurface>
        <TiltSurface intensity={4} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
          <p className="text-xs text-[var(--dw-muted)]">Daily average</p>
          <p className="mt-1 dw-display text-2xl font-semibold tabular-nums text-slate-900 dark:text-slate-50">
            {formatInr(data.daily_average)}
          </p>
        </TiltSurface>
        <TiltSurface intensity={4} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
          <p className="text-xs text-[var(--dw-muted)]">Transactions</p>
          <p className="mt-1 dw-display text-2xl font-semibold tabular-nums text-slate-900 dark:text-slate-50">
            {data.tx_count}
          </p>
        </TiltSurface>
      </div>

      {/* Deterministic insights */}
      <div className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
        <p className="text-xs font-semibold text-[var(--dw-ink)]">Spending insights</p>
        <ul className="mt-2 space-y-1 text-xs text-[var(--dw-muted)]">
          {data.insights.map((line, i) => (
            <li key={i}>• {line}</li>
          ))}
        </ul>
      </div>

      {/* Donut & Daily Trend */}
      <div className="grid gap-5 lg:grid-cols-12">
        <section className="min-w-0 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 lg:col-span-5">
          <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
            Category share
          </h2>
          {donutData.length === 0 ? (
            <p className="py-12 text-center text-xs text-[var(--dw-muted)]">
              No consumption expenses yet.
            </p>
          ) : (
            <div className="mt-2 h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={donutData} dataKey="value" nameKey="name" innerRadius={56} outerRadius={88} paddingAngle={2}>
                    {donutData.map((entry, idx) => (
                      <Cell key={idx} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(val: unknown) => formatInr(String(Number(val ?? 0).toFixed(2)))}
                    contentStyle={{ backgroundColor: "var(--dw-surface)", border: "1px solid var(--dw-border-color)", borderRadius: "8px", fontSize: "12px" }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>

        <section className="min-w-0 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 lg:col-span-7">
          <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
            Daily spending trend
          </h2>
          <div className="mt-3 h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.daily_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--dw-border-color)" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 10, fill: "var(--dw-muted)" }} />
                <YAxis tickFormatter={(v) => formatCompactInr(String(v))} tick={{ fontSize: 10, fill: "var(--dw-muted)" }} width={52} />
                <Tooltip formatter={(val: unknown) => formatInr(String(Number(val ?? 0).toFixed(2)))} contentStyle={{ backgroundColor: "var(--dw-surface)", border: "1px solid var(--dw-border-color)", borderRadius: "8px", fontSize: "12px" }} />
                <Area type="monotone" dataKey="amount" name="Spent" stroke="#16805F" fill="rgba(22,128,95,0.2)" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* Weekly & Monthly Trends */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="min-w-0 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
          <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
            Weekly spend
          </h2>
          <div className="mt-3 h-52 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.weekly_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--dw-border-color)" vertical={false} />
                <XAxis dataKey="week" tick={{ fontSize: 11, fill: "var(--dw-muted)" }} />
                <YAxis tickFormatter={(v) => formatCompactInr(String(v))} tick={{ fontSize: 10, fill: "var(--dw-muted)" }} width={52} />
                <Tooltip formatter={(val: unknown) => formatInr(String(Number(val ?? 0).toFixed(2)))} contentStyle={{ backgroundColor: "var(--dw-surface)", border: "1px solid var(--dw-border-color)", borderRadius: "8px", fontSize: "12px" }} />
                <Bar dataKey="amount" name="Spent" fill="#D4AC54" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="min-w-0 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
          <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
            Payment method split
          </h2>
          {data.payment_method_breakdown.length === 0 ? (
            <p className="py-12 text-center text-xs text-[var(--dw-muted)]">No data yet.</p>
          ) : (
            <div className="mt-3 space-y-2.5">
              {data.payment_method_breakdown.map((pm) => (
                <div key={pm.method}>
                  <div className="flex justify-between text-xs">
                    <span className="text-[var(--dw-ink)]">
                      {humanize(pm.method)} ({pm.count})
                    </span>
                    <span className="tabular-nums text-[var(--dw-muted)]">
                      {formatInr(pm.amount)} · {pm.pct}%
                    </span>
                  </div>
                  <div className="mt-1 h-2 overflow-hidden rounded-full bg-[var(--dw-surface-subtle)]">
                    <div className="h-full rounded-full bg-[var(--dw-accent)]" style={{ width: `${Math.min(100, Number(pm.pct))}%` }} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Category drill-down table */}
      <section className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
        <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
          Category breakdown (click to drill down)
        </h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-xs">
            <thead className="border-b border-[var(--dw-border-color)] text-[var(--dw-muted)]">
              <tr>
                <th className="py-2 pr-3 font-medium">Category</th>
                <th className="py-2 px-3 text-right font-medium">Spent</th>
                <th className="py-2 px-3 text-right font-medium">Share</th>
                <th className="py-2 px-3 text-right font-medium">Txns</th>
                <th className="py-2 px-3 text-right font-medium">Budget left</th>
                <th className="py-2 pl-3 text-right font-medium">MoM change</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--dw-border-color)]">
              {data.categories.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-[var(--dw-muted)]">
                    No category expenses recorded in this period.
                  </td>
                </tr>
              ) : (
                data.categories.map((c) => (
                  <tr key={c.category_id ?? c.category_name} className="hover:bg-[var(--dw-surface-subtle)]">
                    <td className="py-2.5 pr-3">
                      <Link
                        href={
                          c.category_id
                            ? `/dashboard/money/transactions?tx_type=expense&category_id=${c.category_id}`
                            : "/dashboard/money/transactions?tx_type=expense"
                        }
                        className="inline-flex items-center gap-2 font-medium text-[var(--dw-ink)] hover:text-[var(--dw-accent)] dark:hover:text-[var(--dw-accent-ink)]"
                      >
                        <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: c.color }} />
                        {c.category_name}
                        {c.is_essential ? (
                          <span className="rounded bg-[var(--dw-surface-subtle)] px-1.5 py-0.5 text-[10px] text-[var(--dw-muted)]">
                            Essential
                          </span>
                        ) : null}
                      </Link>
                    </td>
                    <td className="py-2.5 px-3 text-right font-semibold tabular-nums text-[var(--dw-ink)]">
                      {formatInr(c.total_amount)}
                    </td>
                    <td className="py-2.5 px-3 text-right tabular-nums text-[var(--dw-muted)]">
                      {c.pct_of_expenses}%
                    </td>
                    <td className="py-2.5 px-3 text-right tabular-nums text-[var(--dw-muted)]">
                      {c.tx_count}
                    </td>
                    <td className="py-2.5 px-3 text-right tabular-nums text-[var(--dw-muted)]">
                      {c.budget_remaining !== null ? formatInr(c.budget_remaining) : "—"}
                    </td>
                    <td className="py-2.5 pl-3 text-right tabular-nums text-[var(--dw-muted)]">
                      {c.mom_delta_pct ? `${Number(c.mom_delta) > 0 ? "+" : ""}${c.mom_delta_pct}%` : "—"}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Merchants, Highest & Frequent */}
      <div className="grid gap-5 lg:grid-cols-2">
        <section className="min-w-0 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
          <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
            Top merchants
          </h2>
          <div className="mt-3 space-y-2 text-xs">
            {data.merchant_breakdown.length === 0 ? (
              <p className="text-[var(--dw-muted)]">No merchant data yet.</p>
            ) : (
              data.merchant_breakdown.map((m) => (
                <div key={m.merchant} className="flex items-center justify-between border-b border-[var(--dw-border-color)] pb-1.5 last:border-0">
                  <span className="truncate text-[var(--dw-ink)]">
                    {m.merchant} <span className="text-[var(--dw-muted)]">({m.count}x)</span>
                  </span>
                  <span className="shrink-0 font-medium tabular-nums text-[var(--dw-ink)]">
                    {formatInr(m.amount)}
                  </span>
                </div>
              ))
            )}
          </div>
        </section>

        <section className="min-w-0 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
          <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
            Highest-value transactions
          </h2>
          <div className="mt-3 space-y-2 text-xs">
            {data.highest_transactions.length === 0 ? (
              <p className="text-[var(--dw-muted)]">No transactions yet.</p>
            ) : (
              data.highest_transactions.map((tx) => (
                <div key={tx.id} className="flex items-center justify-between border-b border-[var(--dw-border-color)] pb-1.5 last:border-0">
                  <div className="min-w-0">
                    <p className="truncate font-medium text-[var(--dw-ink)]">
                      {tx.merchant || tx.description || tx.category_name || "Expense"}
                    </p>
                    <p className="text-[11px] text-[var(--dw-muted)]">
                      {formatDate(tx.tx_date)} · {tx.category_name ?? "Uncategorized"}
                    </p>
                  </div>
                  <span className="shrink-0 font-semibold tabular-nums text-[var(--dw-ink)]">
                    {formatInr(tx.amount)}
                  </span>
                </div>
              ))
            )}
          </div>
        </section>
      </div>

      <TransactionFormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        categories={categories}
        initialType={modalType}
        quickExpenseMode={quickExpense}
        onSaved={() => void load()}
      />
    </div>
  );
}
