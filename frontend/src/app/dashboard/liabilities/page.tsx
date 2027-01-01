"use client";

import { useCallback, useState } from "react";

import { EmptyState, ErrorState, Notice, StatusPill } from "@/components/ui/States";
import { Modal } from "@/components/ui/Modal";
import {
  createLiability,
  getLiabilitySummary,
  listLiabilities,
  updateLiability,
} from "@/lib/api";
import type { LiabilityCreate, LiabilityOut, LiabilityUpdate } from "@/lib/types";
import { errorMessage } from "@/lib/errors";
import {
  formatDecimal,
  formatInr,
  humanize,
  isDecimalString,
  isNegativeDecimal,
  isPositiveDecimal,
  normalizeDecimal,
} from "@/lib/format";
import { useApiResource } from "@/lib/hooks";

const LIABILITY_TYPES = [
  "home_loan",
  "car_loan",
  "personal_loan",
  "education_loan",
  "credit_card",
  "other",
] as const;

type LiabilityType = (typeof LIABILITY_TYPES)[number];

const INPUT_CLASS =
  "mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100";
const LABEL_CLASS = "block text-sm font-medium text-slate-800 dark:text-slate-200";

export default function LiabilitiesPage() {
  const liabsRes = useApiResource(
    useCallback((signal: AbortSignal) => listLiabilities(signal), []),
    [],
  );
  const summaryRes = useApiResource(
    useCallback((signal: AbortSignal) => getLiabilitySummary({ signal }), []),
    [],
  );

  const [formTarget, setFormTarget] = useState<LiabilityOut | "new" | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<LiabilityOut | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const closeForm = useCallback(() => setFormTarget(null), []);
  const closeDelete = useCallback(() => setDeleteTarget(null), []);

  const handleSaved = useCallback(
    (message: string) => {
      setNotice(message);
      liabsRes.reload();
      summaryRes.reload();
    },
    [liabsRes.reload, summaryRes.reload],
  );

  const liabilities = liabsRes.data ?? [];
  const summary = summaryRes.data;

  if (liabsRes.status === "error" && !liabsRes.data) {
    return (
      <ErrorState
        title="Unable to load liabilities"
        message={liabsRes.error ?? "The liabilities could not be loaded."}
        onRetry={liabsRes.reload}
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
          Liabilities &amp; EMIs
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Track loans, credit cards and other liabilities. True Net Worth = Total Assets − Total Liabilities.
        </p>
      </div>

      {/* Summary cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <SummaryCard
          label="Total Liabilities"
          value={summary ? formatInr(summary.total_liabilities_inr) : "—"}
          sublabel={summary ? `₹ ${formatDecimal(summary.monthly_emi_outflow_inr)}/mo EMI` : ""}
        />
        <SummaryCard
          label="Monthly EMI Outflow"
          value={summary ? formatInr(summary.monthly_emi_outflow_inr) : "—"}
          sublabel={`${summary?.active_liability_count ?? 0} active`}
        />
        <SummaryCard
          label="Debt-to-Asset Ratio"
          value={summary && summary.debt_to_asset_ratio !== null ? `${summary.debt_to_asset_ratio}%` : "—"}
          sublabel="Liabilities ÷ Assets"
        />
        <SummaryCard
          label="True Net Worth"
          value="—"
          sublabel="See Overview for Assets − Liabilities"
          valueClassName="text-slate-900 dark:text-slate-50"
        />
      </div>

      {summary?.warnings && summary.warnings.length > 0 ? (
        <Notice tone="warning" title="Partial data" className="mt-2">
          <ul className="list-disc space-y-1 pl-5 text-sm text-amber-900 dark:text-amber-200">
            {summary.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </Notice>
      ) : null}

      {/* Liabilities list with amortization preview */}
      <section
        aria-labelledby="liabilities-heading"
        className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="flex items-center justify-between gap-3 p-5 border-b border-slate-200 dark:border-slate-800">
          <h3 id="liabilities-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Your Liabilities
          </h3>
          <button
            type="button"
            onClick={() => setFormTarget("new")}
            className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
          >
            <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
              <path d="M10.75 4.75a.75.75 0 0 0-1.5 0v4.5h-4.5a.75.75 0 0 0 0 1.5h4.5v4.5a.75.75 0 0 0 1.5 0v-4.5h4.5a.75.75 0 0 0 0-1.5h-4.5v-4.5Z" />
            </svg>
            Add liability
          </button>
        </div>

        {liabilities.length === 0 ? (
          <EmptyState
            title="No liabilities yet"
            description="Add your first loan, credit card or other liability."
            action={
              <button
                type="button"
                onClick={() => setFormTarget("new")}
                className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
              >
                <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
                  <path d="M10.75 4.75a.75.75 0 0 0-1.5 0v4.5h-4.5a.75.75 0 0 0 0 1.5h4.5v4.5a.75.75 0 0 0 1.5 0v-4.5h4.5a.75.75 0 0 0 0-1.5h-4.5v-4.5Z" />
                </svg>
                Add liability
              </button>
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
              <caption className="sr-only">Recorded liabilities</caption>
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
                <tr>
                  <th scope="col" className="px-4 py-3">Label</th>
                  <th scope="col" className="px-4 py-3">Type</th>
                  <th scope="col" className="px-4 py-3 text-right">Principal</th>
                  <th scope="col" className="px-4 py-3 text-right">EMI</th>
                  <th scope="col" className="px-4 py-3">Status</th>
                  <th scope="col" className="px-4 py-3">Payoff</th>
                  <th scope="col" className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {liabilities.map((liab) => (
                  <LiabilityRow
                    key={liab.id}
                    liability={liab}
                    onEdit={() => setFormTarget(liab)}
                    onDelete={() => setDeleteTarget(liab)}
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {formTarget !== null ? (
        <LiabilityFormModal
          liability={formTarget === "new" ? null : formTarget}
          onClose={closeForm}
          onSaved={handleSaved}
        />
      ) : null}

      {deleteTarget !== null ? (
        <DeleteLiabilityModal
          liability={deleteTarget}
          onClose={closeDelete}
          onDeleted={handleSaved}
        />
      ) : null}
    </div>
  );
}

function SummaryCard({
  label,
  value,
  sublabel,
  valueClassName,
}: {
  label: string;
  value: string;
  sublabel?: string;
  valueClassName?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
        {label}
      </p>
      <p className={`mt-1.5 font-mono text-lg font-bold tracking-tight ${valueClassName ?? "text-slate-900 dark:text-slate-50"}`}>
        {value}
      </p>
      {sublabel ? (
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{sublabel}</p>
      ) : null}
    </div>
  );
}

function LiabilityRow({
  liability,
  onEdit,
  onDelete,
}: {
  liability: LiabilityOut;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const amort = liability.amortization;
  const feasible = amort?.feasible ?? false;
  const mismatch = amort?.remaining_months_mismatch ?? false;

  return (
    <tr key={liability.id} className="align-middle group hover:bg-slate-50/50 dark:hover:bg-slate-800/50">
      <td className="px-4 py-3">
        <p className="font-medium text-slate-900 dark:text-slate-100">
          {liability.label}
        </p>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          {humanize(liability.liability_type)}
        </p>
      </td>
      <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
        {formatInr(liability.principal_outstanding)}
      </td>
      <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
        {formatInr(liability.emi_amount)}
      </td>
      <td className="px-4 py-3">
        <StatusPill status={liability.status} />
      </td>
      <td className="px-4 py-3">
        {amort ? (
          <div className="space-y-1">
            <p className="font-mono text-sm text-slate-900 dark:text-slate-100">
              {amort.months_to_payoff !== null ? `${amort.months_to_payoff} months` : "—"}
            </p>
            {amort.total_interest !== null && (
              <p className="text-xs text-slate-600 dark:text-slate-400">
                Total interest: {formatInr(amort.total_interest)}
              </p>
            )}
            {!feasible && (
              <p className="text-xs text-red-700 dark:text-red-400">⚠ Infeasible</p>
            )}
            {mismatch && (
              <p className="text-xs text-amber-700 dark:text-amber-400">⚠ Term mismatch</p>
            )}
          </div>
        ) : (
          <span className="text-xs text-slate-500 dark:text-slate-400">—</span>
        )}
      </td>
      <td className="px-4 py-3 text-right">
        <div className="inline-flex flex-wrap justify-end gap-2">
          <button
            type="button"
            onClick={onEdit}
            aria-label={`Edit ${liability.label}`}
            className="min-h-9 rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-600 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            Edit
          </button>
          <button
            type="button"
            onClick={onDelete}
            aria-label={`Delete ${liability.label}`}
            className="min-h-9 rounded-md border border-red-300 px-2.5 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50 dark:border-red-800 dark:text-red-400 dark:hover:bg-red-950/30"
          >
            Delete
          </button>
        </div>
      </td>
    </tr>
  );
}

function LiabilityFormModal({
  liability,
  onClose,
  onSaved,
}: {
  liability: LiabilityOut | null;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const isEdit = liability !== null;
  const [liabilityType, setLiabilityType] = useState<LiabilityType>(
    liability?.liability_type ?? "home_loan",
  );
  const [label, setLabel] = useState(liability?.label ?? "");
  const [principal, setPrincipal] = useState(liability?.principal_outstanding ?? "");
  const [interestRate, setInterestRate] = useState(liability?.interest_rate_annual ?? "");
  const [emiAmount, setEmiAmount] = useState(liability?.emi_amount ?? "");
  const [emiDay, setEmiDay] = useState(stringifyNumber(liability?.emi_day_of_month));
  const [remainingMonths, setRemainingMonths] = useState(stringifyNumber(liability?.remaining_months));
  const [currency, setCurrency] = useState(liability?.currency ?? "INR");
  const [status, setStatus] = useState(liability?.status ?? "active");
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
      setError("Enter a label for this liability.");
      return;
    }
    const principalNorm = normalizeDecimal(principal);
    if (!isPositiveDecimal(principalNorm)) {
      setError("Principal must be a positive decimal number.");
      return;
    }
    const rateNorm = normalizeDecimal(interestRate);
    if (rateNorm !== "" && (!isDecimalString(rateNorm) || isNegativeDecimal(rateNorm))) {
      setError("Interest rate must be a non-negative decimal number, or blank.");
      return;
    }
    const emiNorm = normalizeDecimal(emiAmount);
    if (!isPositiveDecimal(emiNorm)) {
      setError("EMI amount must be a positive decimal number.");
      return;
    }
    const emiDayNorm = emiDay.trim() === "" ? null : Number.parseInt(emiDay, 10);
    if (emiDayNorm !== null && (Number.isNaN(emiDayNorm) || emiDayNorm < 1 || emiDayNorm > 31)) {
      setError("EMI day must be between 1 and 31.");
      return;
    }
    const remNorm = remainingMonths.trim() === "" ? null : Number.parseInt(remainingMonths, 10);
    if (remNorm !== null && (Number.isNaN(remNorm) || remNorm < 1)) {
      setError("Remaining months must be a positive integer, or blank.");
      return;
    }

    setBusy(true);
    try {
      if (liability) {
        const update: LiabilityUpdate = {
          label: label.trim(),
          principal_outstanding: principalNorm,
          interest_rate_annual: rateNorm === "" ? undefined : rateNorm,
          emi_amount: emiNorm,
          emi_day_of_month: emiDayNorm,
          remaining_months: remNorm,
          currency: currency.trim().toUpperCase(),
          status: status === "closed" ? "closed" : "active",
        };
        await updateLiability(liability.id, update);
        onSaved(`Updated liability "${liability.label}".`);
      } else {
        const create: LiabilityCreate = {
          liability_type: liabilityType,
          label: label.trim(),
          principal_outstanding: principalNorm,
          interest_rate_annual: rateNorm === "" ? undefined : rateNorm,
          emi_amount: emiNorm,
          emi_day_of_month: emiDayNorm,
          remaining_months: remNorm,
          currency: currency.trim().toUpperCase(),
          status: status === "closed" ? "closed" : "active",
        };
        await createLiability(create);
        onSaved(`Added liability "${create.label}".`);
      }
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open onClose={onClose} labelledBy="liability-form-title" panelClassName="max-w-xl">
      <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4 dark:border-slate-700">
        <h2 id="liability-form-title" className="text-lg font-semibold text-slate-900 dark:text-slate-100">
          {isEdit ? `Edit ${liability.label}` : "Add liability"}
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close liability dialog"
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
              {liability.label} · {humanize(liability.liability_type)}
            </p>
          ) : (
            <div>
              <label htmlFor="liability-type" className={LABEL_CLASS}>
                Liability type
              </label>
              <select
                id="liability-type"
                value={liabilityType}
                onChange={(e) => setLiabilityType(e.target.value as LiabilityType)}
                className={INPUT_CLASS}
              >
                {LIABILITY_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {humanize(type)}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div>
            <label htmlFor="liability-label" className={LABEL_CLASS}>
              Label
            </label>
            <input
              id="liability-label"
              type="text"
              required
              maxLength={100}
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              className={INPUT_CLASS}
              placeholder="e.g. Home loan, Car loan, Credit card"
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="liability-principal" className={LABEL_CLASS}>
                Principal outstanding
              </label>
              <input
                id="liability-principal"
                type="text"
                inputMode="decimal"
                required
                value={principal}
                onChange={(e) => setPrincipal(e.target.value)}
                className={`${INPUT_CLASS} font-mono`}
                placeholder="e.g. 5000000"
              />
            </div>
            <div>
              <label htmlFor="liability-rate" className={LABEL_CLASS}>
                Interest rate (% p.a., optional)
              </label>
              <input
                id="liability-rate"
                type="text"
                inputMode="decimal"
                value={interestRate}
                onChange={(e) => setInterestRate(e.target.value)}
                className={`${INPUT_CLASS} font-mono`}
                placeholder="e.g. 8.5"
              />
            </div>
            <div>
              <label htmlFor="liability-emi" className={LABEL_CLASS}>
                EMI amount
              </label>
              <input
                id="liability-emi"
                type="text"
                inputMode="decimal"
                required
                value={emiAmount}
                onChange={(e) => setEmiAmount(e.target.value)}
                className={`${INPUT_CLASS} font-mono`}
                placeholder="e.g. 45000"
              />
            </div>
            <div>
              <label htmlFor="liability-emi-day" className={LABEL_CLASS}>
                EMI day of month (optional)
              </label>
              <input
                id="liability-emi-day"
                type="number"
                min="1"
                max="31"
                value={emiDay}
                onChange={(e) => setEmiDay(e.target.value)}
                className={INPUT_CLASS}
                placeholder="1-31"
              />
            </div>
            <div>
              <label htmlFor="liability-remaining" className={LABEL_CLASS}>
                Remaining months (optional)
              </label>
              <input
                id="liability-remaining"
                type="number"
                min="1"
                value={remainingMonths}
                onChange={(e) => setRemainingMonths(e.target.value)}
                className={INPUT_CLASS}
                placeholder="e.g. 180"
              />
            </div>
            <div>
              <label htmlFor="liability-currency" className={LABEL_CLASS}>
                Currency
              </label>
              <input
                id="liability-currency"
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
              <label htmlFor="liability-status" className={LABEL_CLASS}>
                Status
              </label>
              <select
                id="liability-status"
                value={status}
                onChange={(e) => setStatus(e.target.value as "active" | "closed")}
                className={INPUT_CLASS}
              >
                <option value="active">Active</option>
                <option value="closed">Closed</option>
              </select>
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
            {busy ? "Saving…" : isEdit ? "Save changes" : "Add liability"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function DeleteLiabilityModal({
  liability,
  onClose,
  onDeleted,
}: {
  liability: LiabilityOut;
  onClose: () => void;
  onDeleted: (message: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleDelete() {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await updateLiability(liability.id, { status: "closed" });
      onDeleted(`Closed liability "${liability.label}".`);
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open onClose={onClose} labelledBy="liability-delete-title" panelClassName="max-w-md">
      <div className="border-b border-slate-200 px-6 py-4 dark:border-slate-700">
        <h2 id="liability-delete-title" className="text-lg font-semibold text-slate-900 dark:text-slate-100">
          Close liability?
        </h2>
      </div>
      <div className="space-y-4 px-6 py-5 text-sm text-slate-700 dark:text-slate-300">
        <p>
          This marks the liability as closed:
          <span className="font-medium text-slate-900 dark:text-slate-100">
            {liability.label}
          </span>
          . This action cannot be undone.
        </p>
        {error ? (
          <p
            role="alert"
            className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-900 dark:bg-red-950/60 dark:text-red-200"
          >
            {error}
          </p>
        ) : null}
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
          type="button"
          onClick={() => void handleDelete()}
          disabled={busy}
          className="inline-flex min-h-11 items-center rounded-md bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {busy ? "Closing…" : "Close liability"}
        </button>
      </div>
    </Modal>
  );
}