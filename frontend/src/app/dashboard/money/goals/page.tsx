"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { MoneyNavHeader } from "@/components/money/MoneyNavHeader";
import { TransactionFormModal } from "@/components/money/TransactionFormModal";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { TiltSurface } from "@/components/ui/TiltSurface";
import {
  createGoal,
  getMMCategories,
  getMMGoals,
  updateGoalProgress,
} from "@/lib/api";
import { formatDate, formatInr, humanize } from "@/lib/format";
import type { MMCategoryOut, MMGoalsOverviewOut, MMTxType } from "@/lib/types";

export default function MoneyGoalsPage() {
  const [period, setPeriod] = useState<string | undefined>(undefined);
  const [data, setData] = useState<MMGoalsOverviewOut | null>(null);
  const [categories, setCategories] = useState<MMCategoryOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [goalName, setGoalName] = useState("");
  const [goalType, setGoalType] = useState("emergency");
  const [targetAmount, setTargetAmount] = useState("");
  const [targetDate, setTargetDate] = useState("2028-01-01");
  const [creating, setCreating] = useState(false);

  const [modalOpen, setModalOpen] = useState(false);
  const [modalType, setModalType] = useState<MMTxType>("savings");
  const [quickExpense, setQuickExpense] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [g, cats] = await Promise.all([getMMGoals(period), getMMCategories()]);
      setData(g);
      setCategories(cats);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load savings goals.");
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleCreateGoal(e: FormEvent) {
    e.preventDefault();
    if (!goalName.trim() || !targetAmount || Number(targetAmount) <= 0) return;
    setCreating(true);
    try {
      await createGoal({
        name: goalName.trim(),
        goal_type: goalType,
        target_amount: targetAmount,
        target_date: targetDate,
        currency: "INR",
      });
      setGoalName("");
      setTargetAmount("");
      await load();
    } finally {
      setCreating(false);
    }
  }

  async function handleAddContribution(goalId: string, name: string) {
    const raw = window.prompt(`Add contribution to "${name}" (₹):`);
    if (!raw || Number(raw) <= 0) return;
    await updateGoalProgress(goalId, raw, "Added via Money Manager");
    await load();
  }

  if (loading && !data) return <LoadingState label="Loading savings & goals…" />;
  if (error || !data) {
    return (
      <ErrorState
        title="Unable to load savings goals"
        message={error ?? "Please retry."}
        onRetry={() => void load()}
      />
    );
  }

  const ef = data.emergency_fund;

  return (
    <div className="space-y-6">
      <MoneyNavHeader
        title="Savings & Goals"
        subtitle="Cumulative savings records never reset at month-end. Reuses D-worth Financial Goals directly."
        period={data.period}
        onPeriodChange={setPeriod}
        onQuickExpense={() => {
          setModalType("expense");
          setQuickExpense(true);
          setModalOpen(true);
        }}
        onAddTransaction={() => {
          setModalType("savings");
          setQuickExpense(false);
          setModalOpen(true);
        }}
      />

      {/* Emergency Fund Tracker */}
      <TiltSurface intensity={3} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="dw-display text-xl font-semibold text-slate-900 dark:text-slate-50">
              Emergency fund tracker
            </h2>
            <p className="mt-0.5 text-xs text-[var(--dw-muted)]">
              Target: {ef.manual_target ? "manual override" : `${ef.target_months} months of essential expenses (${formatInr(ef.monthly_essential_baseline)}/mo)`}
            </p>
          </div>
          <div className="text-right">
            <p className="dw-display text-2xl font-semibold tabular-nums text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]">
              {formatInr(ef.current_balance)}
            </p>
            <p className="text-xs tabular-nums text-[var(--dw-muted)]">
              of {formatInr(ef.target_amount)} ({ef.completion_pct}%)
            </p>
          </div>
        </div>
        <div className="mt-3 h-3 overflow-hidden rounded-full bg-[var(--dw-surface-subtle)]">
          <div
            className="h-full rounded-full bg-[var(--dw-accent)] transition-all duration-500"
            style={{ width: `${Math.min(100, Number(ef.completion_pct))}%` }}
          />
        </div>
        <div className="mt-2.5 flex flex-wrap justify-between gap-2 text-xs text-[var(--dw-muted)]">
          <span>Remaining: {formatInr(ef.remaining_amount)}</span>
          <span>
            {ef.months_covered
              ? `${ef.months_covered} months of essential expenses covered`
              : "Log essential expenses to calculate months covered"}
          </span>
        </div>
      </TiltSurface>

      {/* Savings Breakdown this period */}
      <section className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
        <div className="flex items-center justify-between">
          <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
            Savings & investments ({data.period.label})
          </h2>
          <span className="text-sm font-semibold tabular-nums text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]">
            {formatInr(data.total_saved_this_period)}
          </span>
        </div>
        {data.savings_breakdown.length === 0 ? (
          <p className="mt-3 text-xs text-[var(--dw-muted)]">
            No savings contributions logged in this period yet. SIPs, FDs, RDs, and emergency deposits count here, never as consumption expenses.
          </p>
        ) : (
          <div className="mt-3 grid gap-3 sm:grid-cols-3">
            {data.savings_breakdown.map((s) => (
              <div key={s.kind} className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] p-3">
                <p className="text-xs text-[var(--dw-muted)]">{humanize(s.kind)}</p>
                <p className="mt-1 text-lg font-semibold tabular-nums text-[var(--dw-ink)]">
                  {formatInr(s.amount)}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Create Goal + Goal List */}
      <section className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
        <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
          Financial goals
        </h2>
        <form onSubmit={handleCreateGoal} className="mt-3 grid gap-2 sm:grid-cols-5">
          <input
            type="text"
            required
            value={goalName}
            onChange={(e) => setGoalName(e.target.value)}
            placeholder="Goal name (e.g. Bike fund)"
            className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs sm:col-span-2"
          />
          <select
            value={goalType}
            onChange={(e) => setGoalType(e.target.value)}
            className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs"
          >
            <option value="emergency">Emergency</option>
            <option value="house">House</option>
            <option value="education">Education</option>
            <option value="retirement">Retirement</option>
            <option value="other">Other</option>
          </select>
          <input
            type="number"
            min="1"
            step="100"
            required
            value={targetAmount}
            onChange={(e) => setTargetAmount(e.target.value)}
            placeholder="Target (₹)"
            className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs tabular-nums"
          />
          <button
            type="submit"
            disabled={creating}
            className="rounded-lg bg-[var(--dw-accent)] px-3 py-2 text-xs font-semibold text-white hover:bg-[var(--dw-accent-hover)]"
          >
            {creating ? "Adding…" : "Add goal"}
          </button>
          <div className="sm:col-span-5">
            <label className="mr-2 text-[11px] text-[var(--dw-muted)]">Target date:</label>
            <input
              type="date"
              value={targetDate}
              onChange={(e) => setTargetDate(e.target.value)}
              className="rounded border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-2 py-1 text-xs"
            />
          </div>
        </form>

        <div className="mt-5 grid gap-4 md:grid-cols-2">
          {data.goals.length === 0 ? (
            <p className="text-xs text-[var(--dw-muted)]">No goals created yet.</p>
          ) : (
            data.goals.map((g) => (
              <div key={g.id} className="rounded-xl border border-[var(--dw-border-color)] p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-semibold text-[var(--dw-ink)]">{g.name}</p>
                    <p className="text-[11px] text-[var(--dw-muted)]">
                      {humanize(g.goal_type)} · Target {formatDate(g.target_date)}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleAddContribution(g.id, g.name)}
                    className="rounded-lg border border-[var(--dw-border-color)] px-2.5 py-1 text-[11px] font-medium text-[var(--dw-accent)] hover:bg-[var(--dw-surface-subtle)] dark:text-[var(--dw-accent-ink)]"
                  >
                    + Contribute
                  </button>
                </div>
                <div className="mt-3 h-2 overflow-hidden rounded-full bg-[var(--dw-surface-subtle)]">
                  <div
                    className="h-full rounded-full bg-[var(--dw-accent)]"
                    style={{ width: `${Math.min(100, Number(g.pct))}%` }}
                  />
                </div>
                <div className="mt-1.5 flex justify-between text-xs tabular-nums text-[var(--dw-muted)]">
                  <span>{formatInr(g.current_amount)} saved</span>
                  <span>
                    {g.pct}% of {formatInr(g.target_amount)}
                  </span>
                </div>
              </div>
            ))
          )}
        </div>
      </section>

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
