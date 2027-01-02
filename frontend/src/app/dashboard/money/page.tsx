"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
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

import { AnimeCompanionWidget } from "@/components/money/AnimeCompanion";
import { MoneyNavHeader } from "@/components/money/MoneyNavHeader";
import { MoneySettingsModal } from "@/components/money/MoneySettingsModal";
import { TransactionFormModal } from "@/components/money/TransactionFormModal";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { TiltSurface } from "@/components/ui/TiltSurface";
import {
  getMMCategories,
  getMMOverview,
  syncMMFromDworth,
  updateMMPreferences,
} from "@/lib/api";
import { formatCompactInr, formatDate, formatInr, humanize } from "@/lib/format";
import type { MMCategoryOut, MMOverviewOut, MMTxType } from "@/lib/types";

function DeltaBadge({ delta, deltaPct, invert = false }: { delta: string; deltaPct: string | null; invert?: boolean }) {
  const num = Number(delta);
  if (num === 0 && !deltaPct) {
    return <span className="text-[11px] text-[var(--dw-muted)]">No prior change</span>;
  }
  const positive = num > 0;
  const good = invert ? !positive : positive;
  const color = good
    ? "text-emerald-700 dark:text-emerald-400"
    : "text-amber-700 dark:text-amber-400";
  return (
    <span className={`text-[11px] font-medium tabular-nums ${color}`}>
      {positive ? "↑" : "↓"} {formatInr(String(Math.abs(num).toFixed(2)))}
      {deltaPct ? ` (${positive ? "+" : ""}${deltaPct}%)` : ""} vs prev
    </span>
  );
}

export default function MoneyOverviewPage() {
  const [period, setPeriod] = useState<string | undefined>(undefined);
  const [data, setData] = useState<MMOverviewOut | null>(null);
  const [categories, setCategories] = useState<MMCategoryOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [syncMsg, setSyncMsg] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [quickExpense, setQuickExpense] = useState(false);
  const [modalType, setModalType] = useState<MMTxType>("expense");
  const [settingsOpen, setSettingsOpen] = useState(false);

  const load = useCallback(async (targetPeriod?: string) => {
    setLoading(true);
    setError(null);
    try {
      const [ov, cats] = await Promise.all([
        getMMOverview(targetPeriod),
        getMMCategories(),
      ]);
      setData(ov);
      setCategories(cats);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Money Manager.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(period);
  }, [load, period]);

  async function handleSync() {
    setSyncing(true);
    setSyncMsg(null);
    try {
      const res = await syncMMFromDworth(period ?? data?.period.period_key);
      setSyncMsg(`Synced: ${res.created} added, ${res.updated} updated, ${res.skipped} unchanged.`);
      await load(period ?? data?.period.period_key);
    } catch (err) {
      setSyncMsg(err instanceof Error ? err.message : "Sync failed.");
    } finally {
      setSyncing(false);
    }
  }

  function openQuickExpense() {
    setModalType("expense");
    setQuickExpense(true);
    setModalOpen(true);
  }

  function openAddTx() {
    setModalType("expense");
    setQuickExpense(false);
    setModalOpen(true);
  }

  if (loading && !data) return <LoadingState label="Loading Money Manager…" />;
  if (error || !data) {
    return (
      <ErrorState
        title="Unable to load Money Manager"
        message={error ?? "Please retry."}
        onRetry={() => void load(period)}
      />
    );
  }

  const donutData = data.allocation
    .filter((s) => Number(s.actual_amount) > 0 || Number(s.planned_amount) > 0)
    .map((s) => ({
      name: s.label,
      value: Number(s.actual_amount) > 0 ? Number(s.actual_amount) : Number(s.planned_amount),
      actual: s.actual_amount,
      planned: s.planned_amount,
      color: s.color,
    }));

  const cards = [
    {
      label: "Total Income",
      value: formatInr(data.total_income.current),
      sub: Number(data.expected_income) > 0 ? `Expected separately: ${formatInr(data.expected_income)}` : "Received only",
      delta: data.total_income,
      href: "/dashboard/money/income",
      invert: false,
    },
    {
      label: "Total Expenses",
      value: formatInr(data.total_expenses.current),
      sub: data.total_expenses.pct_of_income ? `${data.total_expenses.pct_of_income}% of income` : "Consumption spend",
      delta: data.total_expenses,
      href: "/dashboard/money/expenses",
      invert: true,
    },
    {
      label: "Savings & Investments",
      value: formatInr(data.total_savings.current),
      sub: data.total_savings.pct_of_income ? `${data.total_savings.pct_of_income}% of income` : "SIP, FD, RD & Emergency",
      delta: data.total_savings,
      href: "/dashboard/money/goals",
      invert: false,
    },
    {
      label: "Financial Commitments",
      value: formatInr(data.financial_commitments.current),
      sub: `EMI ${formatCompactInr(data.loan_emi_commitments)} · Ins ${formatCompactInr(data.insurance_commitments)}`,
      delta: data.financial_commitments,
      href: "/dashboard/money/transactions?tx_type=commitment",
      invert: true,
    },
    {
      label: "Remaining Balance",
      value: formatInr(data.remaining_available_balance.current),
      sub: Number(data.explicit_opening_balance) > 0
        ? `Includes explicit opening ${formatInr(data.explicit_opening_balance)}`
        : "Fresh cycle (no carry-forward)",
      delta: data.remaining_available_balance,
      href: "/dashboard/money/reports",
      invert: false,
    },
    {
      label: "Savings Rate",
      value: `${data.savings_rate_pct.current}%`,
      sub: data.monthly_budget_remaining !== null
        ? `Budget left: ${formatInr(data.monthly_budget_remaining)}`
        : "Target via Budget & Plan",
      delta: data.savings_rate_pct,
      href: "/dashboard/money/budget",
      invert: false,
    },
  ];

  return (
    <div className="space-y-6">
      <MoneyNavHeader
        title="Money Manager"
        subtitle="Earn consciously. Spend wisely. Save consistently. No automatic monthly carry-forward."
        period={data.period}
        onPeriodChange={(p) => setPeriod(p)}
        onQuickExpense={openQuickExpense}
        onAddTransaction={openAddTx}
        onSync={() => void handleSync()}
        syncing={syncing}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      {syncMsg ? (
        <div className="rounded-lg border border-[var(--dw-accent)]/40 bg-[var(--dw-accent-soft)] px-4 py-2 text-xs font-medium text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]">
          {syncMsg}
        </div>
      ) : null}

      {/* Karu companion (hidden automatically when disabled or snoozed) */}
      <AnimeCompanionWidget
        companion={data.companion}
        onDismiss={() =>
          void updateMMPreferences({ dismiss_hours: 6 }).then(() => load(period))
        }
        onToggleMute={() =>
          void updateMMPreferences({ companion_muted: !data.companion.muted }).then(() =>
            load(period),
          )
        }
        onHide={() =>
          void updateMMPreferences({ companion_enabled: false }).then(() => load(period))
        }
      />

      {/* 6 Primary KPI Cards */}
      <section className="grid min-w-0 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {cards.map((card) => (
          <Link key={card.label} href={card.href} className="block min-w-0">
            <TiltSurface
              intensity={4}
              className="h-full rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 shadow-sm hover:border-[var(--dw-accent)]/60"
            >
              <p className="text-xs font-medium text-[var(--dw-muted)]">{card.label}</p>
              <p className="mt-2 dw-display text-2xl font-semibold tabular-nums text-slate-900 dark:text-slate-50">
                {card.value}
              </p>
              <p className="mt-1 text-xs text-[var(--dw-muted)]">{card.sub}</p>
              <div className="mt-2.5 border-t border-[var(--dw-border-color)] pt-2">
                <DeltaBadge
                  delta={card.delta.delta}
                  deltaPct={card.delta.delta_pct}
                  invert={card.invert}
                />
              </div>
            </TiltSurface>
          </Link>
        ))}
      </section>

      {/* Non-expense settlement transparency bar */}
      {Number(data.card_bill_payments) > 0 || Number(data.internal_transfers) > 0 ? (
        <div className="flex flex-wrap gap-3 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] px-4 py-3 text-xs text-[var(--dw-muted)]">
          {Number(data.card_bill_payments) > 0 ? (
            <span>
              Credit card bill settlements:{" "}
              <strong className="tabular-nums text-[var(--dw-ink)]">
                {formatInr(data.card_bill_payments)}
              </strong>{" "}
              (excluded from consumption expenses to prevent double-counting)
            </span>
          ) : null}
          {Number(data.internal_transfers) > 0 ? (
            <span>
              Internal transfers:{" "}
              <strong className="tabular-nums text-[var(--dw-ink)]">
                {formatInr(data.internal_transfers)}
              </strong>{" "}
              (excluded from income & expenses)
            </span>
          ) : null}
        </div>
      ) : null}

      {/* Allocation Donut & 6-Month Cashflow */}
      <div className="grid gap-5 lg:grid-cols-12">
        <section className="min-w-0 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 lg:col-span-5">
          <div className="flex items-center justify-between">
            <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
              Monthly allocation
            </h2>
            <Link
              href="/dashboard/money/budget"
              className="text-xs font-medium text-[var(--dw-accent)] hover:underline dark:text-[var(--dw-accent-ink)]"
            >
              Adjust plan →
            </Link>
          </div>

          {donutData.length === 0 ? (
            <p className="py-12 text-center text-xs text-[var(--dw-muted)]">
              Add income or configure your allocation plan to visualize distribution.
            </p>
          ) : (
            <div className="mt-3 h-52 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={donutData}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={52}
                    outerRadius={82}
                    paddingAngle={2}
                  >
                    {donutData.map((entry, idx) => (
                      <Cell key={idx} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(val: unknown) => formatInr(String(Number(val ?? 0).toFixed(2)))}
                    contentStyle={{
                      backgroundColor: "var(--dw-surface)",
                      border: "1px solid var(--dw-border-color)",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}

          <div className="mt-3 space-y-2">
            {data.allocation.slice(0, 6).map((slice) => (
              <div key={slice.key} className="flex items-center justify-between text-xs">
                <div className="flex items-center gap-2 min-w-0">
                  <span
                    className="h-2.5 w-2.5 shrink-0 rounded-full"
                    style={{ backgroundColor: slice.color }}
                  />
                  <span className="truncate text-[var(--dw-ink)]">{slice.label}</span>
                </div>
                <div className="shrink-0 text-right tabular-nums">
                  <span className="font-medium text-[var(--dw-ink)]">
                    {formatInr(slice.actual_amount)}
                  </span>
                  <span className="ml-1.5 text-[var(--dw-muted)]">
                    / {slice.planned_pct}%
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="min-w-0 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 lg:col-span-7">
          <div className="flex items-center justify-between">
            <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
              Six-month cash flow
            </h2>
            <span className="text-xs text-[var(--dw-muted)]">
              Income · Expenses · Savings · Commitments
            </span>
          </div>
          <div className="mt-4 h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.monthly_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--dw-border-color)" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: "var(--dw-muted)" }} />
                <YAxis
                  tickFormatter={(v) => formatCompactInr(String(v))}
                  tick={{ fontSize: 11, fill: "var(--dw-muted)" }}
                  width={56}
                />
                <Tooltip
                  formatter={(val: unknown) => formatInr(String(Number(val ?? 0).toFixed(2)))}
                  contentStyle={{
                    backgroundColor: "var(--dw-surface)",
                    border: "1px solid var(--dw-border-color)",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="income" name="Income" fill="#16805F" radius={[4, 4, 0, 0]} />
                <Bar dataKey="expenses" name="Expenses" fill="#C06C4A" radius={[4, 4, 0, 0]} />
                <Bar dataKey="savings" name="Savings" fill="#4CD4A4" radius={[4, 4, 0, 0]} />
                <Bar dataKey="commitments" name="Commitments" fill="#D4AC54" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* Budget Alerts & Goals Preview & Recent Activity */}
      <div className="grid gap-5 lg:grid-cols-12">
        <section className="min-w-0 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 lg:col-span-5">
          <div className="flex items-center justify-between">
            <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
              Budget watch
            </h2>
            <Link
              href="/dashboard/money/budget"
              className="text-xs font-medium text-[var(--dw-accent)] hover:underline dark:text-[var(--dw-accent-ink)]"
            >
              Manage →
            </Link>
          </div>
          {data.budget_alerts.length === 0 ? (
            <p className="mt-4 text-xs text-[var(--dw-muted)]">
              No monthly budgets set for {data.period.label}. Budgets start fresh every month.
            </p>
          ) : (
            <div className="mt-3 space-y-3">
              {data.budget_alerts.slice(0, 4).map((b) => {
                const pct = Math.min(100, Number(b.utilization_pct));
                const barColor =
                  b.level === "exceeded"
                    ? "#DC2626"
                    : b.level === "warn_80"
                      ? "#D97706"
                      : b.level === "warn_50"
                        ? "#D4AC54"
                        : "#16805F";
                return (
                  <div key={b.budget_id}>
                    <div className="flex justify-between text-xs">
                      <span className="font-medium text-[var(--dw-ink)]">{b.label}</span>
                      <span className="tabular-nums text-[var(--dw-muted)]">
                        {formatInr(b.spent_amount)} / {formatInr(b.limit_amount)} ({b.utilization_pct}%)
                      </span>
                    </div>
                    <div className="mt-1 h-2 overflow-hidden rounded-full bg-[var(--dw-surface-subtle)]">
                      <div
                        className="h-full rounded-full transition-all duration-500"
                        style={{ width: `${pct}%`, backgroundColor: barColor }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          <div className="mt-6 border-t border-[var(--dw-border-color)] pt-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-[var(--dw-ink)]">Savings goals</h3>
              <Link href="/dashboard/money/goals" className="text-xs text-[var(--dw-accent)] hover:underline dark:text-[var(--dw-accent-ink)]">
                View all →
              </Link>
            </div>
            {data.goals_preview.length === 0 ? (
              <p className="mt-2 text-xs text-[var(--dw-muted)]">
                No active goals yet. Track emergency funds and targets inside Goals.
              </p>
            ) : (
              <div className="mt-2.5 space-y-2.5">
                {data.goals_preview.map((g) => (
                  <div key={g.id}>
                    <div className="flex justify-between text-xs">
                      <span className="text-[var(--dw-ink)]">{g.name}</span>
                      <span className="tabular-nums text-[var(--dw-muted)]">{g.pct}%</span>
                    </div>
                    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-[var(--dw-surface-subtle)]">
                      <div
                        className="h-full rounded-full bg-[var(--dw-accent)]"
                        style={{ width: `${Math.min(100, Number(g.pct))}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        <section className="min-w-0 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 lg:col-span-7">
          <div className="flex items-center justify-between">
            <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
              Recent entries
            </h2>
            <Link
              href="/dashboard/money/transactions"
              className="text-xs font-medium text-[var(--dw-accent)] hover:underline dark:text-[var(--dw-accent-ink)]"
            >
              All transactions ({data.transaction_count}) →
            </Link>
          </div>
          {data.recent_transactions.length === 0 ? (
            <div className="py-10 text-center">
              <p className="text-sm text-[var(--dw-muted)]">
                No entries in {data.period.label} yet.
              </p>
              <button
                type="button"
                onClick={openQuickExpense}
                className="mt-3 rounded-lg bg-[var(--dw-accent)] px-4 py-2 text-xs font-semibold text-white"
              >
                Log first expense
              </button>
            </div>
          ) : (
            <div className="mt-3 divide-y divide-[var(--dw-border-color)]">
              {data.recent_transactions.map((tx) => (
                <div key={tx.id} className="flex items-center justify-between gap-3 py-2.5 text-xs">
                  <div className="min-w-0 flex-1">
                    <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                      <span className="truncate font-medium text-[var(--dw-ink)]">
                        {tx.description || tx.merchant || tx.category_name || humanize(tx.tx_type)}
                      </span>
                      {tx.is_synced ? (
                        <span className="rounded bg-[var(--dw-surface-subtle)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--dw-muted)]">
                          Synced
                        </span>
                      ) : null}
                      {tx.is_excluded ? (
                        <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                          Excluded
                        </span>
                      ) : null}
                    </div>
                    <p className="text-[11px] text-[var(--dw-muted)]">
                      {formatDate(tx.tx_date)} · {tx.category_name ?? humanize(tx.tx_type)} · {humanize(tx.payment_method)}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 font-semibold tabular-nums ${
                      tx.tx_type === "income"
                        ? "text-emerald-700 dark:text-emerald-400"
                        : tx.tx_type === "savings"
                          ? "text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
                          : "text-[var(--dw-ink)]"
                    }`}
                  >
                    {tx.tx_type === "income" ? "+" : tx.tx_type === "transfer" ? "" : "-"}
                    {formatInr(tx.amount)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <TransactionFormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        categories={categories}
        initialType={modalType}
        quickExpenseMode={quickExpense}
        onSaved={() => void load(period)}
      />

      <MoneySettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        periodKey={data.period.period_key}
        currentOpening={data.explicit_opening_balance}
        onSaved={() => void load(period)}
      />
    </div>
  );
}
