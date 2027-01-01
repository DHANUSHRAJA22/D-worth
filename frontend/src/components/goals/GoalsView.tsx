"use client";

import { useCallback, useState } from "react";

import { ErrorState, Notice } from "@/components/ui/States";
import { createGoal, listGoals, updateGoalProgress } from "@/lib/api";
import { formatInr } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";
import type { GoalProgress } from "@/lib/types";

const GOAL_TYPE_OPTIONS = ["emergency_fund", "retirement", "home_purchase", "education", "other"];

/** Financial goals: list, create, and progress updates. Projections are
 * assumptions labelled as such; amounts come from the backend. */
export function GoalsView() {
  const fetchGoals = useCallback(
    (signal: AbortSignal) => listGoals(signal),
    [],
  );

  const result = useApiResource(fetchGoals, []);

  const goals = result.data ?? [];
  const [creating, setCreating] = useState(false);
  const [updating, setUpdating] = useState<{ goalId: string } | null>(null);
  const [lastProgress, setLastProgress] = useState<GoalProgress | null>(null);

  // Draft create-goal form (local state only).
  const [createDraft, setCreateDraft] = useState({
    name: "",
    goal_type: "other" as const,
    target_amount: "",
    target_date: "",
  });

  // Draft update-progress form (local state only).
  const [progressDraft, setProgressDraft] = useState<{
    goalId: string | null;
    amount: string;
    notes: string;
  }>({ goalId: null, amount: "", notes: "" });

  const setCreateField = useCallback((field: string, value: string) => {
    setCreateDraft((current) => ({ ...current, [field]: value }));
  }, []);

  const openProgress = useCallback((goalId: string) => {
    setProgressDraft({ goalId, amount: "", notes: "" });
    setUpdating({ goalId });
  }, []);

  const closeProgress = useCallback(() => {
    setUpdating(null);
    setLastProgress(null);
    setProgressDraft({ goalId: null, amount: "", notes: "" });
  }, []);

  const setProgressField = useCallback((field: "amount" | "notes", value: string) => {
    setProgressDraft((current) => ({ ...current, [field]: value }));
  }, []);

  function handleCreateGoal() {
    if (!createDraft.name || !createDraft.target_amount || !createDraft.target_date) return;
    setCreating(true);
    createGoal({
      name: createDraft.name,
      goal_type: createDraft.goal_type,
      target_amount: createDraft.target_amount,
      target_date: createDraft.target_date,
    })
      .then(() => {
        setCreating(false);
        setCreateDraft({ name: "", goal_type: "other", target_amount: "", target_date: "" });
        result.reload();
      })
      .catch(() => {
        setCreating(false);
      });
  }

  function handleUpdateProgress() {
    if (!progressDraft.goalId || !progressDraft.amount) return;
    setUpdating({ goalId: progressDraft.goalId });
    updateGoalProgress(progressDraft.goalId, progressDraft.amount, progressDraft.notes || null)
      .then((progress: GoalProgress) => {
        setLastProgress(progress);
        setUpdating(null);
        setProgressDraft({ goalId: null, amount: "", notes: "" });
        result.reload();
      })
      .catch(() => {
        setUpdating(null);
      });
  }

  // We expose the last progress result through a state-like ref via a component
  // wrapper is unnecessary; instead render inline result in the update form.

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Financial goals
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Track progress toward your goals. Contributions and progress are recorded
          server-side; projections are assumptions and not guarantees.
        </p>
      </div>

      {result.status === "error" && !result.data ? (
        <ErrorState
          title="Unable to load goals"
          message={result.error ?? "The goals could not be loaded."}
          onRetry={result.reload}
        />
      ) : (
        <>
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <button
                type="button"
                onClick={() => {
                  setCreateDraft({ name: "", goal_type: "other", target_amount: "", target_date: "" });
                }}
                className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
              >
                <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
                  <path d="M10.75 4.75a.75.75 0 0 0-1.5 0v4.5h-4.5a.75.75 0 0 0 0 1.5h4.5v4.5a.75.75 0 0 0 1.5 0v-4.5h4.5a.75.75 0 0 0 0-1.5h-4.5v-4.5Z" />
                </svg>
                Create goal
              </button>
            </div>
            <p className="ml-auto text-xs text-slate-600 dark:text-slate-400" role="status">
              {goals.length} goal{goals.length === 1 ? "" : "s"}
              {result.refreshing ? " · refreshing…" : ""}
            </p>
          </div>

          {/* Goal list */}
          <section
            aria-labelledby="goals-list-heading"
            className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
                <caption className="sr-only">Financial goals with target amount, current amount, progress and target date</caption>
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
                  <tr>
                    <th scope="col" className="px-4 py-3">Goal</th>
                    <th scope="col" className="px-4 py-3 text-right">Target</th>
                    <th scope="col" className="px-4 py-3 text-right">Current</th>
                    <th scope="col" className="px-4 py-3 text-center">Progress</th>
                    <th scope="col" className="px-4 py-3">Target date</th>
                    <th scope="col" className="px-4 py-3">Type</th>
                    <th scope="col" className="px-4 py-3"><span className="sr-only">Actions</span></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {goals.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-6 text-center text-slate-600 dark:text-slate-400">
                        No goals yet. Create your first goal above.
                      </td>
                    </tr>
                  ) : (
                    goals.map((goal) => {
                      const progressPct = progressPercent(goal.current_amount, goal.target_amount);
                      return (
                        <tr key={goal.id} className="align-top">
                          <td className="px-4 py-3 text-slate-900 dark:text-slate-100">
                            {goal.name}
                            <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
                              {goal.goal_type.replace(/_/g, " ")}
                            </p>
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                            {formatInr(goal.target_amount)}
                          </td>
                          <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                            {formatInr(goal.current_amount)}
                          </td>
                          <td className="px-4 py-3 text-center">
                            <div className="flex items-center justify-center gap-2">
                              <div className="w-24 h-2 bg-slate-200 rounded-full dark:bg-slate-700 overflow-hidden">
                                <div
                                  className="h-full bg-blue-600"
                                  style={{ width: `${Math.min(100, Math.max(0, progressPct))}%` }}
                                />
                              </div>
                              <span className="text-xs font-mono text-slate-900 dark:text-slate-100">
                                {progressPct.toFixed(1)}%
                              </span>
                            </div>
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap text-slate-900 dark:text-slate-100">
                            {goal.target_date}
                          </td>
                          <td className="px-4 py-3 text-slate-600 dark:text-slate-400">
                            {goal.goal_type.replace(/_/g, " ")}
                          </td>
                          <td className="px-4 py-3">
                            <button
                              type="button"
                              onClick={() => openProgress(goal.id)}
                              disabled={updating?.goalId === goal.id}
                              className="min-h-9 rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800 disabled:opacity-60 disabled:cursor-not-allowed"
                            >
                              Update progress
                            </button>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {/* Create goal form */}
          <section
            aria-labelledby="create-goal-heading"
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <h3 id="create-goal-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-3">
              Create goal
            </h3>
            <form onSubmit={(event) => { event.preventDefault(); handleCreateGoal(); }} className="grid gap-3 sm:grid-cols-4 items-end">
              <div className="sm:col-span-2">
                <label htmlFor="goal-name" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                  Goal name
                </label>
                <input
                  id="goal-name"
                  value={createDraft.name}
                  onChange={(event) => setCreateField("name", event.target.value)}
                  placeholder="e.g. Emergency fund"
                  className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                />
              </div>
              <div>
                <label htmlFor="goal-type" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                  Goal type
                </label>
                <select
                  id="goal-type"
                  value={createDraft.goal_type}
                  onChange={(event) => setCreateField("goal_type", event.target.value as typeof createDraft.goal_type)}
                  className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                >
                  {GOAL_TYPE_OPTIONS.map((type) => (
                    <option key={type} value={type}>
                      {type.replace(/_/g, " ")}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="goal-target" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                  Target amount (₹)
                </label>
                <input
                  id="goal-target"
                  type="text"
                  value={createDraft.target_amount}
                  onChange={(event) => setCreateField("target_amount", event.target.value)}
                  placeholder="0.00"
                  className="mt-1 block w-full text-right rounded-md border border-slate-400 bg-white px-3 py-2 text-sm font-mono text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                />
              </div>
              <div>
                <label htmlFor="goal-target-date" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                  Target date
                </label>
                <input
                  id="goal-target-date"
                  type="date"
                  value={createDraft.target_date}
                  onChange={(event) => setCreateField("target_date", event.target.value)}
                  className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                />
              </div>
              <div className="sm:col-span-1 flex items-end gap-2">
                <button
                  type="submit"
                  disabled={creating}
                  className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 disabled:cursor-not-allowed"
                >
                  {creating ? "Creating…" : "Create goal"}
                </button>
              </div>
            </form>
          </section>

          {/* Update progress form */}
          {updating ? (
            <section
              aria-labelledby="update-progress-heading"
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-center justify-between mb-3">
                <h3 id="update-progress-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Update progress
                </h3>
                <button
                  type="button"
                  onClick={closeProgress}
                  className="min-h-9 rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800"
                >
                  Close
                </button>
              </div>
              <p className="mb-4 text-sm text-slate-600 dark:text-slate-400">
                Record a contribution toward the goal.
              </p>
              <form onSubmit={(event) => { event.preventDefault(); handleUpdateProgress(); }} className="grid gap-3 sm:grid-cols-4 items-end">
                <div className="sm:col-span-2">
                  <label htmlFor="progress-amount" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Contribution amount (₹)
                  </label>
                  <input
                    id="progress-amount"
                    type="text"
                    value={progressDraft.amount}
                    onChange={(event) => setProgressField("amount", event.target.value)}
                    placeholder="0.00"
                    className="mt-1 block w-full text-right rounded-md border border-slate-400 bg-white px-3 py-2 text-sm font-mono text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="progress-notes" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Notes
                  </label>
                  <input
                    id="progress-notes"
                    value={progressDraft.notes}
                    onChange={(event) => setProgressField("notes", event.target.value)}
                    placeholder="Optional"
                    className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  />
                </div>
                <div className="sm:col-span-1 flex items-end gap-2">
                  <button
                    type="submit"
                    disabled={updating !== null}
                    className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 disabled:cursor-not-allowed"
                  >
                    {updating !== null ? "Updating…" : "Update progress"}
                  </button>
                  <button
                    type="button"
                    onClick={closeProgress}
                    className="min-h-11 inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800"
                  >
                    Cancel
                  </button>
                </div>
              </form>
              <Notice tone="info" title="Projections are assumptions" className="mt-4">
                Required monthly contribution and projected achievement dates are estimates
                based on the recorded contribution; they are assumptions, not guarantees.
              </Notice>

              {lastProgress ? (
                <section className="mt-4 rounded-lg border border-blue-200 bg-blue-50 p-4 dark:border-blue-900 dark:bg-blue-950">
                  <h4 className="text-xs font-semibold text-blue-900 dark:text-blue-200 mb-1">
                    Progress update recorded
                  </h4>
                  <dl className="grid gap-2 sm:grid-cols-4 text-sm">
                    <div>
                      <dt className="text-slate-600 dark:text-slate-400">Progress</dt>
                      <dd className="text-blue-900 dark:text-blue-200 font-mono">{lastProgress.progress_pct}%</dd>
                    </div>
                    <div>
                      <dt className="text-slate-600 dark:text-slate-400">Current amount</dt>
                      <dd className="text-blue-900 dark:text-blue-200 font-mono">{formatInr(lastProgress.current_amount)}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-600 dark:text-slate-400">Remaining</dt>
                      <dd className="text-blue-900 dark:text-blue-200 font-mono">{formatInr(lastProgress.remaining_amount)}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-600 dark:text-slate-400">Required monthly</dt>
                      <dd className="text-blue-900 dark:text-blue-200 font-mono">
                        {lastProgress.required_monthly_contribution ?? "—"}
                      </dd>
                    </div>
                  </dl>
                  {lastProgress.months_remaining !== null && lastProgress.projected_achievement_date ? (
                    <p className="mt-2 text-[11px] text-blue-700 dark:text-blue-300">
                      Projected achievement: {lastProgress.projected_achievement_date} (in{" "}
                      {lastProgress.months_remaining} month{lastProgress.months_remaining === 1 ? "" : "s"}) — an
                      assumption, not a guarantee.
                    </p>
                  ) : null}
                </section>
              ) : null}
            </section>
          ) : null}

          {result.refreshing ? (
            <p className="mt-2 text-xs text-slate-600 dark:text-slate-400" role="status">
              Refreshing…
            </p>
          ) : null}
        </>
      )}
    </div>
  );
}

/** Display-only progress percentage for a progress bar. Not an authoritative
 * financial value; the backend amount strings are used for display only. */
function progressPercent(current: string, target: string): number {
  const cur = Number(current);
  const tar = Number(target);
  if (!Number.isFinite(cur) || !Number.isFinite(tar) || tar <= 0) return 0;
  return Math.min(100, Math.max(0, (cur / tar) * 100));
}
