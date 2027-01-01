"use client";

import { useCallback, useState } from "react";

import {
  EmptyState,
  ErrorState,
  Notice,
  StatusPill,
} from "@/components/ui/States";
import { Modal } from "@/components/ui/Modal";
import {
  createRecurringRule,
  getRecurringSummary,
  listRecurringExecutions,
  listRecurringRules,
  runDueRecurring,
  updateRecurringRule,
} from "@/lib/api";
import type { RecurringRuleCreate, RecurringRuleOut, RecurringRuleUpdate, RecurringFrequency } from "@/lib/types";
import { errorMessage } from "@/lib/errors";
import {
  formatInr,
  isPositiveDecimal,
  normalizeDecimal,
} from "@/lib/format";
import { useApiResource } from "@/lib/hooks";

type Kind = RecurringRuleOut["kind"];

const KIND_LABELS: Record<Kind, string> = {
  sip: "Monthly SIP",
  recurring_deposit: "Recurring Deposit",
  subscription: "Subscription",
  daily_investment: "Daily Investment",
};

const KIND_OPTIONS = [
  { value: "sip", label: "Monthly SIP" },
  { value: "recurring_deposit", label: "Recurring Deposit" },
  { value: "subscription", label: "Subscription" },
  { value: "daily_investment", label: "Daily Investment" },
] as const;

const FREQUENCY_OPTIONS = [
  { value: "daily", label: "Daily" },
  { value: "weekly", label: "Weekly" },
  { value: "monthly", label: "Monthly" },
  { value: "quarterly", label: "Quarterly" },
  { value: "yearly", label: "Yearly" },
] as const;

const INPUT_CLASS =
  "mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100";
const LABEL_CLASS = "block text-sm font-medium text-slate-800 dark:text-slate-200";

export default function RecurringPage() {
  const rulesRes = useApiResource(
    useCallback((signal: AbortSignal) => listRecurringRules(signal), []),
    [],
  );
  const summaryRes = useApiResource(
    useCallback((signal: AbortSignal) => getRecurringSummary(signal), []),
    [],
  );
  const [runDialog, setRunDialog] = useState(false);
  const [runResult, setRunResult] = useState<{
    executed: number;
    skipped: number;
    error?: string;
  } | null>(null);
  const [formTarget, setFormTarget] = useState<RecurringRuleOut | "new" | null>(null);
  const [selectedRuleId, setSelectedRuleId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const closeForm = useCallback(() => setFormTarget(null), []);
  const handleSaved = useCallback(
    (message: string) => {
      setNotice(message);
      rulesRes.reload();
      summaryRes.reload();
    },
    [rulesRes.reload, summaryRes.reload],
  );

  const rules = rulesRes.data ?? [];
  const summary = summaryRes.data;

  const handleRunDue = useCallback(async () => {
    setRunDialog(true);
    setRunResult(null);
    try {
      const result = await runDueRecurring();
      setRunResult({
        executed: result.executed,
        skipped: result.skipped_duplicates,
      });
      rulesRes.reload();
    } catch (err) {
      setRunResult({
        executed: 0,
        skipped: 0,
        error: errorMessage(err, "Failed to run due recurring rules."),
      });
    } finally {
      setRunDialog(false);
    }
  }, [rulesRes]);

  const handlePauseResume = useCallback(
    async (rule: RecurringRuleOut) => {
      const next = rule.status === "active" ? "paused" : "active";
      try {
        await updateRecurringRule(rule.id, { status: next });
        rulesRes.reload();
        setNotice(`${rule.label} ${next === "paused" ? "paused" : "resumed"}.`);
      } catch (err) {
        setNotice(`Failed to ${next} rule: ${errorMessage(err)}`);
      }
    },
    [rulesRes],
  );

  const handleDeleteRule = useCallback(
    async (rule: RecurringRuleOut) => {
      try {
        await updateRecurringRule(rule.id, { status: "completed" });
        rulesRes.reload();
        summaryRes.reload();
        setNotice(`Rule "${rule.label}" marked as completed.`);
      } catch (err) {
        setNotice(`Failed to delete rule: ${errorMessage(err)}`);
      }
    },
    [rulesRes, summaryRes],
  );

  if (rulesRes.status === "error" && !rulesRes.data) {
    return (
      <ErrorState
        title="Unable to load recurring rules"
        message={rulesRes.error ?? "The recurring rules could not be loaded."}
        onRetry={rulesRes.reload}
      />
    );
  }

  return (
    <div className="space-y-8">
      {notice ? (
        <Notice tone="success" className="text-sm">
          <div className="flex items-start justify-between gap-3">
            <span>{notice}</span>
            <button
              type="button"
              onClick={() => setNotice(null)}
              className="font-medium underline underline-offset-2"
            >
              Dismiss
            </button>
          </div>
        </Notice>
      ) : null}

      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Automated Recurring Engine
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Set up SIPs, RDs, subscriptions and daily investments once. The
          backend catches up missed dates idempotently — no duplicates, no
          manual monthly re-entry.
        </p>
      </div>

      {/* Server-computed commitment summary per currency */}
      {summary ? (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-4">
            Commitment summary (server-computed estimate)
          </h3>
          {summary.warnings && summary.warnings.length > 0 ? (
            <div className="mb-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
              <p className="font-semibold">Warnings</p>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {summary.warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </div>
          ) : null}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {summary.items.length > 0 ? (
              summary.items.map((item) => (
                <SummaryCard
                  key={item.currency}
                  label={`${item.currency} monthly`}
                  value={formatInr(item.monthly_equivalent)}
                  sublabel={`${formatInr(item.annualized_equivalent)}/yr · ${item.rule_count} rule${item.rule_count !== 1 ? "s" : ""}`}
                />
              ))
            ) : (
              <div className="col-span-full text-center text-slate-600 dark:text-slate-400 py-8">
                No recurring rules configured
              </div>
            )}
          </div>
          <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">
            {summary.is_estimate
              ? "All figures are estimates computed by the backend from active rules."
              : "All figures are computed by the backend from active rules."}
            Tracked occurrences are not yet posted transactions.
          </p>
        </section>
      ) : (
        <div className="space-y-2" aria-busy="true">
          <Notice tone="info" className="text-sm">
            Loading commitment summary…
          </Notice>
        </div>
      )}

      {/* Rules list */}
      <section
        aria-labelledby="recurring-rules-heading"
        className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="flex items-center justify-between gap-3 p-5 border-b border-slate-200 dark:border-slate-800">
          <h3 id="recurring-rules-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Recurring Rules
          </h3>
          <button
            type="button"
            onClick={() => setFormTarget("new")}
            className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
          >
            <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
              <path d="M10.75 4.75a.75.75 0 0 0-1.5 0v4.5h-4.5a.75.75 0 0 0 0 1.5h4.5v4.5a.75.75 0 0 0 1.5 0v-4.5h4.5a.75.75 0 0 0 0-1.5h-4.5v-4.5Z" />
            </svg>
            Add rule
          </button>
        </div>

        {rules.length === 0 ? (
          <EmptyState
            title="No recurring rules yet"
            description="Create your first SIP, RD, subscription or daily investment rule."
            action={
              <button
                type="button"
                onClick={() => setFormTarget("new")}
                className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
              >
                <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
                  <path d="M10.75 4.75a.75.75 0 0 0-1.5 0v4.5h-4.5a.75.75 0 0 0 0 1.5h4.5v4.5a.75.75 0 0 0 1.5 0v-4.5h4.5a.75.75 0 0 0 0-1.5h-4.5v-4.5Z" />
                </svg>
                Add rule
              </button>
            }
          />
        ) : (
          <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
              <tr>
                <th scope="col" className="px-4 py-3">Label</th>
                <th scope="col" className="px-4 py-3 text-right">Amount</th>
                <th scope="col" className="px-4 py-3">Frequency</th>
                <th scope="col" className="px-4 py-3">Next Run</th>
                <th scope="col" className="px-4 py-3">Status</th>
                <th scope="col" className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {rules.map((rule) => (
                <tr
                  key={rule.id}
                  className={`align-middle group hover:bg-slate-50/50 dark:hover:bg-slate-800/50 ${
                    selectedRuleId === rule.id ? "bg-blue-50/50 dark:bg-blue-950/20" : ""
                  }`}
                  onClick={() => setSelectedRuleId((id) => (id === rule.id ? null : rule.id))}
                >
                  <td className="px-4 py-3 cursor-pointer">
                    <p className="font-medium text-slate-900 dark:text-slate-100">
                      {rule.label}
                    </p>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      {KIND_LABELS[rule.kind]} · {rule.currency}
                    </p>
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100 cursor-pointer">
                    {formatInr(rule.amount)}
                  </td>
                  <td className="px-4 py-3 text-slate-600 dark:text-slate-400 cursor-pointer">
                    {rule.frequency}
                  </td>
                  <td className="px-4 py-3 text-slate-900 dark:text-slate-100 cursor-pointer">
                    {rule.next_run_date}
                  </td>
                  <td className="px-4 py-3 cursor-pointer">
                    <StatusPill status={rule.status} />
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex flex-wrap justify-end gap-2">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setFormTarget(rule);
                        }}
                        aria-label={`Edit ${rule.label}`}
                        className="min-h-9 rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-600 dark:text-slate-300 dark:hover:bg-slate-800"
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          void handlePauseResume(rule);
                        }}
                        className="min-h-9 rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-600 dark:text-slate-300 dark:hover:bg-slate-800"
                      >
                        {rule.status === "active" ? "Pause" : "Resume"}
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          void handleDeleteRule(rule);
                        }}
                        className="min-h-9 rounded-md border border-red-300 px-2.5 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50 dark:border-red-800 dark:text-red-400 dark:hover:bg-red-950/30"
                      >
                        Complete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {/* Execution history for selected rule */}
      {selectedRuleId ? (
        <ExecutionHistory ruleId={selectedRuleId} onClose={() => setSelectedRuleId(null)} />
      ) : null}

      {/* Run due dialog */}
      {runDialog ? (
        <RunDueDialog
          open
          onClose={() => setRunDialog(false)}
          executed={runResult?.executed ?? 0}
          skipped={runResult?.skipped ?? 0}
          error={runResult?.error}
        />
      ) : null}

      {formTarget !== null ? (
        <RecurringRuleFormModal
          rule={formTarget === "new" ? null : formTarget}
          onClose={closeForm}
          onSaved={handleSaved}
        />
      ) : null}
    </div>
  );
}

function SummaryCard({
  label,
  value,
  sublabel,
}: {
  label: string;
  value: string;
  sublabel?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
        {label}
      </p>
      <p className="mt-1 font-mono text-lg font-bold text-slate-900 dark:text-slate-50">
        {value}
      </p>
      {sublabel ? (
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{sublabel}</p>
      ) : null}
    </div>
  );
}

function ExecutionHistory({ ruleId, onClose }: { ruleId: string; onClose: () => void }) {
  const executionsRes = useApiResource(
    useCallback(
      (signal: AbortSignal) => listRecurringExecutions(ruleId, signal),
      [ruleId],
    ),
    [ruleId],
  );

  const executions = executionsRes.data ?? [];

  return (
    <section
      aria-labelledby="execution-history-heading"
      className="mt-8 rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex items-center justify-between gap-3 p-5 border-b border-slate-200 dark:border-slate-800">
        <h3 id="execution-history-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          Execution History
        </h3>
        <button
          type="button"
          onClick={onClose}
          className="min-h-9 rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-600 dark:text-slate-300 dark:hover:bg-slate-800"
        >
          Close
        </button>
      </div>
      {executionsRes.status === "error" ? (
        <p className="p-4 text-sm text-red-800 dark:text-red-300">
          Unable to load execution history.
        </p>
      ) : executions.length === 0 ? (
        <EmptyState title="No executions yet" description="Run due to generate executions." />
      ) : (
        <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
          <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
            <tr>
              <th scope="col" className="px-4 py-3">Due Date</th>
              <th scope="col" className="px-4 py-3 text-right">Amount</th>
              <th scope="col" className="px-4 py-3">Status</th>
              <th scope="col" className="px-4 py-3">Transaction</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {executions.map((exec) => (
              <tr key={exec.id} className="align-top">
                <td className="px-4 py-3 text-slate-900 dark:text-slate-100">
                  {exec.due_date}
                </td>
                <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                  {formatInr(exec.amount)}
                </td>
                <td className="px-4 py-3">
                  <StatusPill status={exec.status} />
                </td>
                <td className="px-4 py-3 text-xs text-slate-600 dark:text-slate-400">
                  {exec.transaction_id
                    ? `Posted (${exec.transaction_id.slice(0, 8)}…)`
                    : exec.manual_valuation_id
                      ? `Manual valuation (${exec.manual_valuation_id.slice(0, 8)}…)`
                      : exec.status === "executed"
                        ? "Tracked (no transaction posted)"
                        : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function RunDueDialog({
  open,
  onClose,
  executed,
  skipped,
  error,
}: {
  open: boolean;
  onClose: () => void;
  executed: number;
  skipped: number;
  error?: string;
}) {
  if (!open) return null;

  return (
    <Modal open onClose={onClose} labelledBy="run-due-title" panelClassName="max-w-md">
      <div className="border-b border-slate-200 px-6 py-4 dark:border-slate-700">
        <h2 id="run-due-title" className="text-lg font-semibold text-slate-900 dark:text-slate-100">
          Run due recurring rules
        </h2>
      </div>
      <div className="space-y-4 px-6 py-5 text-sm text-slate-700 dark:text-slate-300">
        {error ? (
          <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-900 dark:bg-red-950/60 dark:text-red-200">
            {error}
          </p>
        ) : (
          <>
            <p className="font-medium">Catch-up complete</p>
            <ul className="list-disc space-y-1 pl-5">
              <li>{executed} new execution(s)</li>
              {skipped > 0 && <li>{skipped} skipped (already existed)</li>}
            </ul>
          </>
        )}
      </div>
      <div className="flex flex-wrap justify-end gap-3 border-t border-slate-200 px-6 py-4 dark:border-slate-700">
        <button
          type="button"
          onClick={onClose}
          className="inline-flex min-h-11 items-center rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
        >
          OK
        </button>
      </div>
    </Modal>
  );
}

function RecurringRuleFormModal({
  rule,
  onClose,
  onSaved,
}: {
  rule: RecurringRuleOut | null;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const isEdit = rule !== null;
  const [kind, setKind] = useState<Kind>(rule?.kind ?? "sip");
  const [frequency, setFrequency] = useState<RecurringFrequency>(rule?.frequency ?? "monthly");
  const [amount, setAmount] = useState(rule?.amount ?? "");
  const [currency, setCurrency] = useState(rule?.currency ?? "INR");
  const [startDate, setStartDate] = useState(rule?.start_date ?? "");
  const [endDate, setEndDate] = useState(rule?.end_date ?? "");
  const [dayOfMonth, setDayOfMonth] = useState(stringifyNumber(rule?.day_of_month));
  const [nextRunDate, setNextRunDate] = useState(rule?.next_run_date ?? "");
  const [label, setLabel] = useState(rule?.label ?? "");
  const [note, setNote] = useState(rule?.note ?? "");
  const [instrumentId, setInstrumentId] = useState(rule?.instrument_id ?? "");
  const [accountId, setAccountId] = useState(rule?.account_id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function stringifyNumber(value: number | null | undefined): string {
    return value === null || value === undefined ? "" : String(value);
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setError(null);

    if (!label.trim()) {
      setError("Enter a label for this rule.");
      return;
    }
    const amountNorm = normalizeDecimal(amount);
    if (!isPositiveDecimal(amountNorm)) {
      setError("Amount must be a positive decimal number.");
      return;
    }
    if (!startDate) {
      setError("Enter a start date.");
      return;
    }
    if (!nextRunDate) {
      setError("Enter a next run date.");
      return;
    }
    const dayNorm = dayOfMonth.trim() === "" ? null : Number.parseInt(dayOfMonth, 10);
    if (dayNorm !== null && (Number.isNaN(dayNorm) || dayNorm < 1 || dayNorm > 31)) {
      setError("Day of month must be between 1 and 31.");
      return;
    }

    setBusy(true);
    try {
      if (rule) {
        const update: RecurringRuleUpdate = {
          amount: amountNorm,
          currency: currency.trim().toUpperCase(),
          end_date: endDate.trim() === "" ? null : endDate,
          day_of_month: dayNorm,
          next_run_date: nextRunDate,
          label: label.trim(),
          note: note.trim() === "" ? null : note.trim(),
        };
        await updateRecurringRule(rule.id, update);
        onSaved(`Updated recurring rule "${rule.label}".`);
      } else {
        const create: RecurringRuleCreate = {
          kind,
          frequency,
          amount: amountNorm,
          currency: currency.trim().toUpperCase(),
          start_date: startDate,
          end_date: endDate.trim() === "" ? null : endDate,
          day_of_month: dayNorm,
          next_run_date: nextRunDate,
          label: label.trim(),
          note: note.trim() === "" ? null : note.trim(),
          instrument_id: instrumentId.trim() === "" ? null : instrumentId,
          account_id: accountId.trim() === "" ? null : accountId,
        };
        await createRecurringRule(create);
        onSaved(`Added recurring rule "${create.label}".`);
      }
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open onClose={onClose} labelledBy="recurring-rule-form-title" panelClassName="max-w-2xl">
      <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4 dark:border-slate-700">
        <h2 id="recurring-rule-form-title" className="text-lg font-semibold text-slate-900 dark:text-slate-100">
          {isEdit ? `Edit ${rule.label}` : "Add recurring rule"}
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close recurring rule dialog"
          className="rounded-md p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
        >
          <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
            <path d="M6.28 5.22a.75.75 0 0 0-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 1 0 1.06 1.06L10 11.06l3.72 3.72a.75.75 0 1 0 1.06-1.06L11.06 10l3.72-3.72a.75.75 0 0 0-1.06-1.06L10 8.94 6.28 5.22Z" />
          </svg>
        </button>
      </div>

      <form onSubmit={handleSubmit} noValidate className="flex min-h-0 flex-1 flex-col">
        <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
          {error ? (
            <p
              role="alert"
              className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-900 dark:bg-red-950/60 dark:text-red-200"
            >
              {error}
            </p>
          ) : null}

          {isEdit ? (
            <p className="text-sm text-slate-700 dark:text-slate-300">
              {rule.label} · {KIND_LABELS[rule.kind]} · {rule.currency}
            </p>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="recurring-kind" className={LABEL_CLASS}>
                  Kind
                </label>
                <select
                  id="recurring-kind"
                  value={kind}
                  onChange={(e) => setKind(e.target.value as Kind)}
                  className={INPUT_CLASS}
                >
                  {KIND_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="recurring-frequency" className={LABEL_CLASS}>
                  Frequency
                </label>
                <select
                  id="recurring-frequency"
                  value={frequency}
                  onChange={(e) => setFrequency(e.target.value as typeof FREQUENCY_OPTIONS[0]["value"])}
                  className={INPUT_CLASS}
                >
                  {FREQUENCY_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="recurring-amount" className={LABEL_CLASS}>
                Amount
              </label>
              <input
                id="recurring-amount"
                type="text"
                inputMode="decimal"
                required
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                className={`${INPUT_CLASS} font-mono`}
                placeholder="e.g. 5000"
              />
            </div>
            <div>
              <label htmlFor="recurring-currency" className={LABEL_CLASS}>
                Currency
              </label>
              <input
                id="recurring-currency"
                type="text"
                required
                maxLength={3}
                value={currency}
                onChange={(e) => setCurrency(e.target.value)}
                className={`${INPUT_CLASS} uppercase`}
                placeholder="INR"
              />
            </div>
            <div>
              <label htmlFor="recurring-start" className={LABEL_CLASS}>
                Start date
              </label>
              <input
                id="recurring-start"
                type="date"
                required
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="recurring-end" className={LABEL_CLASS}>
                End date (optional)
              </label>
              <input
                id="recurring-end"
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="recurring-day" className={LABEL_CLASS}>
                Day of month (optional)
              </label>
              <input
                id="recurring-day"
                type="number"
                min="1"
                max="31"
                value={dayOfMonth}
                onChange={(e) => setDayOfMonth(e.target.value)}
                className={INPUT_CLASS}
                placeholder="1-31"
              />
            </div>
            <div>
              <label htmlFor="recurring-next-run" className={LABEL_CLASS}>
                Next run date
              </label>
              <input
                id="recurring-next-run"
                type="date"
                required
                value={nextRunDate}
                onChange={(e) => setNextRunDate(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="recurring-label" className={LABEL_CLASS}>
                Label
              </label>
              <input
                id="recurring-label"
                type="text"
                required
                maxLength={100}
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                className={INPUT_CLASS}
                placeholder="e.g. Monthly SIP - HDFC Top 100"
              />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="recurring-note" className={LABEL_CLASS}>
                Note (optional)
              </label>
              <textarea
                id="recurring-note"
                rows={2}
                maxLength={500}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                className={INPUT_CLASS}
                placeholder="e.g. SIP for retirement goal"
              />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="recurring-instrument" className={LABEL_CLASS}>
                Instrument ID (optional)
              </label>
              <input
                id="recurring-instrument"
                type="text"
                value={instrumentId}
                onChange={(e) => setInstrumentId(e.target.value)}
                className={INPUT_CLASS}
                placeholder="Leave blank for cash recurring"
              />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="recurring-account" className={LABEL_CLASS}>
                Account ID (optional)
              </label>
              <input
                id="recurring-account"
                type="text"
                value={accountId}
                onChange={(e) => setAccountId(e.target.value)}
                className={INPUT_CLASS}
                placeholder="Leave blank for default account"
              />
            </div>
          </div>
        </div>

        <div className="flex flex-wrap justify-end gap-3 border-t border-slate-200 px-6 py-4 dark:border-slate-700">
          <button
            type="button"
            onClick={onClose}
            className="inline-flex min-h-11 items-center rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy}
            className="inline-flex min-h-11 items-center rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {busy ? "Saving…" : isEdit ? "Save changes" : "Add rule"}
          </button>
        </div>
      </form>
    </Modal>
  );
}