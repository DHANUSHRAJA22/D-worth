"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { MoneyNavHeader } from "@/components/money/MoneyNavHeader";
import { TransactionFormModal } from "@/components/money/TransactionFormModal";
import { ErrorState, LoadingState } from "@/components/ui/States";
import {
  deleteMMBudget,
  getMMAllocationPlan,
  getMMBudgets,
  getMMCategories,
  saveMMAllocationPlan,
  upsertMMBudget,
} from "@/lib/api";
import { formatInr } from "@/lib/format";
import type {
  MMAllocationItemIn,
  MMAllocationPlanOut,
  MMBudgetListOut,
  MMCategoryOut,
  MMTxType,
} from "@/lib/types";

export default function BudgetAndPlanPage() {
  const [period, setPeriod] = useState<string | undefined>(undefined);
  const [plan, setPlan] = useState<MMAllocationPlanOut | null>(null);
  const [budgets, setBudgets] = useState<MMBudgetListOut | null>(null);
  const [categories, setCategories] = useState<MMCategoryOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Editable allocation draft
  const [draftIncome, setDraftIncome] = useState("0");
  const [draftItems, setDraftItems] = useState<MMAllocationItemIn[]>([]);
  const [newLabel, setNewLabel] = useState("");
  const [previewOpen, setPreviewOpen] = useState(false);
  const [savingPlan, setSavingPlan] = useState(false);
  const [planMsg, setPlanMsg] = useState<string | null>(null);

  // Budget form
  const [budgetCatId, setBudgetCatId] = useState("");
  const [budgetLimit, setBudgetLimit] = useState("");
  const [savingBudget, setSavingBudget] = useState(false);

  const [modalOpen, setModalOpen] = useState(false);
  const [quickExpense, setQuickExpense] = useState(true);
  const [modalType, setModalType] = useState<MMTxType>("expense");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [p, b, cats] = await Promise.all([
        getMMAllocationPlan(period),
        getMMBudgets(period),
        getMMCategories(),
      ]);
      setPlan(p);
      setBudgets(b);
      setCategories(cats);
      setDraftIncome(p.monthly_income);
      setDraftItems(
        p.is_saved
          ? p.items.map((s) => ({
              key: s.key,
              label: s.label,
              bucket: s.bucket as MMAllocationItemIn["bucket"],
              planned_pct: s.planned_pct,
              planned_amount: s.planned_amount,
              is_custom: s.bucket === "custom",
              rationale: s.rationale,
            }))
          : p.recommended_items,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load budget & allocation plan.");
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => {
    void load();
  }, [load]);

  const totalPct = draftItems.reduce((acc, i) => acc + (Number(i.planned_pct) || 0), 0);
  const incomeNum = Number(draftIncome) || 0;
  const totalAmount = draftItems.reduce((acc, i) => acc + (Number(i.planned_amount) || 0), 0);
  const pctExceeded = totalPct > 100.01;

  function updateItemPct(idx: number, pctStr: string) {
    const pct = Number(pctStr) || 0;
    setDraftItems((prev) =>
      prev.map((item, i) =>
        i === idx
          ? {
              ...item,
              planned_pct: pctStr,
              planned_amount: ((incomeNum * pct) / 100).toFixed(2),
            }
          : item,
      ),
    );
  }

  function updateItemAmount(idx: number, amtStr: string) {
    const amt = Number(amtStr) || 0;
    setDraftItems((prev) =>
      prev.map((item, i) =>
        i === idx
          ? {
              ...item,
              planned_amount: amtStr,
              planned_pct: incomeNum > 0 ? ((amt / incomeNum) * 100).toFixed(2) : item.planned_pct,
            }
          : item,
      ),
    );
  }

  function handleIncomeChange(val: string) {
    setDraftIncome(val);
    const nextInc = Number(val) || 0;
    setDraftItems((prev) =>
      prev.map((item) => ({
        ...item,
        planned_amount: ((nextInc * (Number(item.planned_pct) || 0)) / 100).toFixed(2),
      })),
    );
  }

  function addCustomBucket() {
    if (!newLabel.trim()) return;
    setDraftItems((prev) => [
      ...prev,
      {
        key: `custom-${Date.now()}`,
        label: newLabel.trim(),
        bucket: "custom",
        planned_pct: "0.00",
        planned_amount: "0.00",
        is_custom: true,
        rationale: "User-defined allocation bucket.",
      },
    ]);
    setNewLabel("");
  }

  async function handleSavePlan() {
    if (pctExceeded) return;
    setSavingPlan(true);
    setPlanMsg(null);
    try {
      await saveMMAllocationPlan(
        {
          monthly_income: Number(draftIncome || 0).toFixed(2),
          items: draftItems.map((i) => ({
            ...i,
            planned_pct: Number(i.planned_pct || 0).toFixed(2),
            planned_amount: Number(i.planned_amount || 0).toFixed(2),
          })),
        },
        period ?? plan?.period.period_key,
      );
      setPlanMsg("Allocation plan saved.");
      setPreviewOpen(false);
      await load();
    } catch (err) {
      setPlanMsg(err instanceof Error ? err.message : "Could not save allocation plan.");
    } finally {
      setSavingPlan(false);
    }
  }

  async function handleSaveBudget(e: FormEvent) {
    e.preventDefault();
    if (!plan || !budgetLimit || Number(budgetLimit) <= 0) return;
    setSavingBudget(true);
    try {
      await upsertMMBudget({
        period_key: plan.period.period_key,
        category_id: budgetCatId || null,
        limit_amount: budgetLimit,
      });
      setBudgetLimit("");
      setBudgetCatId("");
      await load();
    } finally {
      setSavingBudget(false);
    }
  }

  if (loading && !plan) return <LoadingState label="Loading budget & allocation plan…" />;
  if (error || !plan || !budgets) {
    return (
      <ErrorState
        title="Unable to load budget planner"
        message={error ?? "Please retry."}
        onRetry={() => void load()}
      />
    );
  }

  const allBudgetBars = ([budgets.overall] as const)
    .filter((b): b is NonNullable<typeof b> => b !== null)
    .concat(budgets.categories);

  return (
    <div className="space-y-6">
      <MoneyNavHeader
        title="Budget & Salary Allocation"
        subtitle="Adaptive recommendations based on your actual EMIs, SIPs, insurance, and emergency fund progress. Budgets never roll over."
        period={plan.period}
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

      {/* Adaptive Allocation Planner */}
      <section className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="dw-display text-xl font-semibold text-slate-900 dark:text-slate-50">
              Adaptive salary allocation planner
            </h2>
            <p className="text-xs text-[var(--dw-muted)]">
              Adjusted to your active D-worth commitments — never a blind 50/30/20 rule.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setDraftItems(plan.recommended_items)}
              className="rounded-lg border border-[var(--dw-border-color)] px-3 py-1.5 text-xs font-medium text-[var(--dw-ink)] hover:bg-[var(--dw-surface-subtle)]"
            >
              Use adaptive recommendation
            </button>
            <button
              type="button"
              disabled={pctExceeded}
              onClick={() => setPreviewOpen(true)}
              className="rounded-lg bg-[var(--dw-accent)] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[var(--dw-accent-hover)] disabled:opacity-50"
            >
              Preview & save
            </button>
          </div>
        </div>

        {/* Why these percentages */}
        <ul className="mt-3 space-y-1 rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] p-3 text-xs text-[var(--dw-muted)]">
          {plan.recommendation_notes.map((n, i) => (
            <li key={i}>• {n}</li>
          ))}
        </ul>

        <div className="mt-4 flex flex-wrap items-center gap-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
              Monthly take-home income (₹)
            </label>
            <input
              type="number"
              min="0"
              step="100"
              value={draftIncome}
              onChange={(e) => handleIncomeChange(e.target.value)}
              className="w-52 rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm tabular-nums text-[var(--dw-ink)]"
            />
          </div>
          <div className="text-xs">
            <p className="text-[var(--dw-muted)]">Total allocated</p>
            <p className={`text-base font-semibold tabular-nums ${pctExceeded ? "text-red-600 dark:text-red-400" : "text-[var(--dw-ink)]"}`}>
              {totalPct.toFixed(1)}% ({formatInr(totalAmount.toFixed(2))})
            </p>
          </div>
          <div className="text-xs">
            <p className="text-[var(--dw-muted)]">Unallocated</p>
            <p className="text-base font-semibold tabular-nums text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]">
              {Math.max(0, 100 - totalPct).toFixed(1)}% ({formatInr(Math.max(0, incomeNum - totalAmount).toFixed(2))})
            </p>
          </div>
        </div>

        {pctExceeded ? (
          <p className="mt-2 text-xs font-medium text-red-600 dark:text-red-400">
            Total allocation cannot exceed 100%. Reduce one or more buckets to save.
          </p>
        ) : null}
        {planMsg ? (
          <p className="mt-2 text-xs font-medium text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]">
            {planMsg}
          </p>
        ) : null}

        <div className="mt-4 space-y-2.5">
          {draftItems.map((item, idx) => (
            <div
              key={item.key}
              className="grid items-center gap-3 rounded-lg border border-[var(--dw-border-color)] p-3 sm:grid-cols-12"
            >
              <div className="sm:col-span-5">
                <p className="text-xs font-semibold text-[var(--dw-ink)]">{item.label}</p>
                {item.rationale ? (
                  <p className="text-[11px] text-[var(--dw-muted)]">{item.rationale}</p>
                ) : null}
              </div>
              <div className="sm:col-span-3">
                <label className="text-[10px] text-[var(--dw-muted)]">Percent (%)</label>
                <input
                  type="number"
                  min="0"
                  max="100"
                  step="0.5"
                  value={item.planned_pct}
                  onChange={(e) => updateItemPct(idx, e.target.value)}
                  className="w-full rounded border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-2.5 py-1.5 text-xs tabular-nums"
                />
              </div>
              <div className="sm:col-span-3">
                <label className="text-[10px] text-[var(--dw-muted)]">Amount (₹)</label>
                <input
                  type="number"
                  min="0"
                  step="50"
                  value={item.planned_amount}
                  onChange={(e) => updateItemAmount(idx, e.target.value)}
                  className="w-full rounded border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-2.5 py-1.5 text-xs tabular-nums"
                />
              </div>
              <div className="flex justify-end sm:col-span-1">
                <button
                  type="button"
                  onClick={() => setDraftItems((prev) => prev.filter((_, i) => i !== idx))}
                  aria-label={`Remove ${item.label}`}
                  className="rounded px-2 py-1 text-xs text-[var(--dw-muted)] hover:text-red-600"
                >
                  ✕
                </button>
              </div>
            </div>
          ))}
        </div>

        <div className="mt-3 flex gap-2">
          <input
            type="text"
            value={newLabel}
            onChange={(e) => setNewLabel(e.target.value)}
            placeholder="Add custom bucket (e.g. Travel fund)…"
            className="w-64 rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-1.5 text-xs text-[var(--dw-ink)]"
          />
          <button
            type="button"
            onClick={addCustomBucket}
            className="rounded-lg border border-[var(--dw-border-color)] px-3 py-1.5 text-xs font-medium text-[var(--dw-ink)] hover:bg-[var(--dw-surface-subtle)]"
          >
            + Add bucket
          </button>
        </div>

        {previewOpen ? (
          <div className="mt-4 rounded-xl border border-[var(--dw-accent)]/50 bg-[var(--dw-accent-soft)] p-4">
            <h3 className="text-sm font-semibold text-[var(--dw-ink)]">Confirm allocation plan</h3>
            <p className="mt-1 text-xs text-[var(--dw-muted)]">
              Saving {draftItems.length} buckets totaling {totalPct.toFixed(1)}% ({formatInr(totalAmount.toFixed(2))}) out of {formatInr(incomeNum.toFixed(2))}.
            </p>
            <div className="mt-3 flex gap-2">
              <button
                type="button"
                disabled={savingPlan}
                onClick={() => void handleSavePlan()}
                className="rounded-lg bg-[var(--dw-accent)] px-4 py-1.5 text-xs font-semibold text-white"
              >
                {savingPlan ? "Saving…" : "Confirm & save plan"}
              </button>
              <button
                type="button"
                onClick={() => setPreviewOpen(false)}
                className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface)] px-3 py-1.5 text-xs font-medium"
              >
                Cancel
              </button>
            </div>
          </div>
        ) : null}
      </section>

      {/* Monthly Budgets with 50% / 80% / 100% Warnings */}
      <section className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
        <h2 className="dw-display text-xl font-semibold text-slate-900 dark:text-slate-50">
          Monthly budgets — {plan.period.label}
        </h2>
        <p className="mt-0.5 text-xs text-[var(--dw-muted)]">
          Each period starts fresh. Unused budget never carries forward into the next month.
        </p>

        <form onSubmit={handleSaveBudget} className="mt-4 flex flex-wrap gap-2">
          <select
            value={budgetCatId}
            onChange={(e) => setBudgetCatId(e.target.value)}
            className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs text-[var(--dw-ink)]"
          >
            <option value="">Overall monthly consumption budget</option>
            {categories
              .filter((c) => c.tx_type === "expense")
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
          </select>
          <input
            type="number"
            min="1"
            step="50"
            required
            value={budgetLimit}
            onChange={(e) => setBudgetLimit(e.target.value)}
            placeholder="Limit (₹)"
            className="w-36 rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-xs tabular-nums text-[var(--dw-ink)]"
          />
          <button
            type="submit"
            disabled={savingBudget}
            className="rounded-lg bg-[var(--dw-accent)] px-4 py-2 text-xs font-semibold text-white hover:bg-[var(--dw-accent-hover)]"
          >
            {savingBudget ? "Saving…" : "Set budget"}
          </button>
        </form>

        <div className="mt-5 space-y-4">
          {allBudgetBars.length === 0 ? (
            <p className="py-6 text-center text-xs text-[var(--dw-muted)]">
              No budgets configured for {plan.period.label} yet.
            </p>
          ) : (
            allBudgetBars.map((b) => {
              const pct = Math.min(100, Number(b.utilization_pct));
              const barColor =
                b.level === "exceeded"
                  ? "#DC2626"
                  : b.level === "warn_80"
                    ? "#D97706"
                    : b.level === "warn_50"
                      ? "#D4AC54"
                      : "#16805F";
              const badgeText =
                b.level === "exceeded"
                  ? "Exceeded (100%+)"
                  : b.level === "warn_80"
                    ? "Warning (80%+)"
                    : b.level === "warn_50"
                      ? "Halfway (50%+)"
                      : "On track";
              return (
                <div key={b.budget_id} className="rounded-lg border border-[var(--dw-border-color)] p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-[var(--dw-ink)]">{b.label}</span>
                      <span
                        className="rounded px-1.5 py-0.5 text-[10px] font-medium text-white"
                        style={{ backgroundColor: barColor }}
                      >
                        {badgeText}
                      </span>
                    </div>
                    <div className="flex items-center gap-3 tabular-nums">
                      <span className="text-[var(--dw-muted)]">
                        {formatInr(b.spent_amount)} / {formatInr(b.limit_amount)} ({b.utilization_pct}%)
                      </span>
                      <button
                        type="button"
                        onClick={() => void deleteMMBudget(b.budget_id).then(load)}
                        className="text-red-600 hover:underline dark:text-red-400"
                      >
                        Remove
                      </button>
                    </div>
                  </div>
                  <div className="mt-2 h-2.5 overflow-hidden rounded-full bg-[var(--dw-surface-subtle)]">
                    <div
                      className="h-full rounded-full transition-all duration-500"
                      style={{ width: `${pct}%`, backgroundColor: barColor }}
                    />
                  </div>
                  <p className="mt-1 text-[11px] tabular-nums text-[var(--dw-muted)]">
                    Remaining: {formatInr(b.remaining_amount)}
                  </p>
                </div>
              );
            })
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
