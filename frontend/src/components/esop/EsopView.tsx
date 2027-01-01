"use client";

import { useCallback, useState, type FormEvent } from "react";

import { useDashboard } from "@/components/dashboard/DashboardContext";
import { Modal } from "@/components/ui/Modal";
import { EmptyState, ErrorState, LoadingState, Notice } from "@/components/ui/States";
import {
  createEsopGrant,
  deleteEsopGrant,
  listEsopGrants,
  updateEsopGrant,
} from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import {
  compareDecimalStrings,
  formatDate,
  formatDecimal,
  humanize,
  isDecimalString,
  isNegativeDecimal,
  isPositiveDecimal,
  trimTrailingZeros,
  utcToday,
} from "@/lib/format";
import { useApiResource } from "@/lib/hooks";
import type { EsopGrantCreate, EsopGrantOut, EsopGrantUpdate } from "@/lib/types";

const INPUT_CLASS =
  "mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100";
const LABEL_CLASS = "block text-sm font-medium text-slate-800 dark:text-slate-200";

const GRANT_TYPES = ["rsu", "option"] as const;
type GrantType = (typeof GRANT_TYPES)[number];

function formatShares(value: string): string {
  return formatDecimal(trimTrailingZeros(value));
}

function normalizeDecimal(value: string): string {
  return value.trim().replace(/^\+/, "");
}

/** ESOP grant management: list, create, update and delete grants. Values are
 * sent as decimal strings; the backend computes all valuations. */
export function EsopView() {
  const { bumpDataVersion } = useDashboard();
  const grantsRes = useApiResource(
    useCallback((signal: AbortSignal) => listEsopGrants(signal), []),
    [],
  );
  const [formTarget, setFormTarget] = useState<EsopGrantOut | "new" | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<EsopGrantOut | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const closeForm = useCallback(() => setFormTarget(null), []);
  const closeDelete = useCallback(() => setDeleteTarget(null), []);

  const handleSaved = useCallback(
    (message: string) => {
      setNotice(message);
      grantsRes.reload();
      bumpDataVersion();
    },
    // reload is a stable useCallback; bumpDataVersion is stable from context.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [grantsRes.reload, bumpDataVersion],
  );

  const grants = grantsRes.data ?? [];

  return (
    <div className="space-y-6">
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

      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => setFormTarget("new")}
          className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700"
        >
          <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
            <path d="M10.75 4.75a.75.75 0 0 0-1.5 0v4.5h-4.5a.75.75 0 0 0 0 1.5h4.5v4.5a.75.75 0 0 0 1.5 0v-4.5h4.5a.75.75 0 0 0 0-1.5h-4.5v-4.5Z" />
          </svg>
          Add grant
        </button>
        <p className="text-xs text-slate-600 dark:text-slate-400" role="status">
          {grants.length} grant{grants.length === 1 ? "" : "s"}
          {grantsRes.refreshing ? " · refreshing…" : ""}
        </p>
      </div>

      {grantsRes.status === "error" && !grantsRes.data ? (
        <ErrorState
          title="Unable to load ESOP grants"
          message={grantsRes.error ?? "Your ESOP grants could not be loaded."}
          onRetry={grantsRes.reload}
        />
      ) : grantsRes.status === "loading" && !grantsRes.data ? (
        <LoadingState label="Loading ESOP grants…" />
      ) : (
        <section
          aria-labelledby="esop-grants-heading"
          className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <h2
            id="esop-grants-heading"
            className="border-b border-slate-200 p-5 text-sm font-semibold text-slate-900 dark:border-slate-800 dark:text-slate-100"
          >
            Your ESOP grants
          </h2>
          {grants.length === 0 ? (
            <div className="p-5">
              <EmptyState
                title="No ESOP grants yet"
                description="Add your first RSU or option grant to track vested and unvested shares."
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
                <caption className="sr-only">Recorded ESOP grants</caption>
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
                  <tr>
                    <th scope="col" className="px-4 py-3 text-left">
                      Company
                    </th>
                    <th scope="col" className="px-4 py-3 text-left">
                      Type
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Total shares
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Vested shares
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Exercise price (USD)
                    </th>
                    <th scope="col" className="px-4 py-3 text-left">
                      Grant date
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      Actions
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {grants.map((grant) => (
                    <tr key={grant.id} className="align-top">
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-900 dark:text-slate-100">
                          {grant.symbol}
                        </p>
                        <p className="text-xs text-slate-600 dark:text-slate-400">
                          {grant.company_name}
                        </p>
                        {grant.vest_schedule_note ? (
                          <p className="mt-1 max-w-xs whitespace-pre-line break-words text-xs text-slate-600 dark:text-slate-400">
                            {grant.vest_schedule_note}
                          </p>
                        ) : null}
                      </td>
                      <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                        {humanize(grant.grant_type)}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                        {formatShares(grant.total_shares)}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                        {formatShares(grant.vested_shares)}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                        {grant.exercise_price_usd !== null
                          ? `$${formatDecimal(grant.exercise_price_usd)}`
                          : "—"}
                      </td>
                      <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                        {formatDate(grant.grant_date)}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex flex-wrap justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => setFormTarget(grant)}
                            aria-label={`Edit ${grant.symbol} grant`}
                            className="min-h-9 rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700 dark:border-slate-600 dark:text-slate-300 dark:hover:bg-slate-800"
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            onClick={() => setDeleteTarget(grant)}
                            aria-label={`Delete ${grant.symbol} grant`}
                            className="min-h-9 rounded-md border border-red-300 px-2.5 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-700 dark:border-red-800 dark:text-red-400 dark:hover:bg-red-950/30"
                          >
                            Delete
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {formTarget !== null ? (
        <GrantFormModal
          grant={formTarget === "new" ? null : formTarget}
          onClose={closeForm}
          onSaved={handleSaved}
        />
      ) : null}

      {deleteTarget !== null ? (
        <DeleteGrantModal
          grant={deleteTarget}
          onClose={closeDelete}
          onDeleted={handleSaved}
        />
      ) : null}
    </div>
  );
}

function GrantFormModal({
  grant,
  onClose,
  onSaved,
}: {
  grant: EsopGrantOut | null;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const isEdit = grant !== null;
  const [companyName, setCompanyName] = useState(grant?.company_name ?? "");
  const [symbol, setSymbol] = useState(grant?.symbol ?? "");
  const [grantType, setGrantType] = useState<GrantType>(
    grant?.grant_type === "option" ? "option" : "rsu",
  );
  const [totalShares, setTotalShares] = useState(grant?.total_shares ?? "");
  const [vestedShares, setVestedShares] = useState(grant?.vested_shares ?? "");
  const [exercisePrice, setExercisePrice] = useState(grant?.exercise_price_usd ?? "");
  const [grantDate, setGrantDate] = useState(grant?.grant_date ?? utcToday());
  const [note, setNote] = useState(grant?.vest_schedule_note ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setError(null);

    if (!isEdit && !companyName.trim()) {
      setError("Enter the company name.");
      return;
    }
    if (!isEdit && !symbol.trim()) {
      setError("Enter the ticker symbol.");
      return;
    }
    if (!grantDate) {
      setError("Enter the grant date.");
      return;
    }
    const total = normalizeDecimal(totalShares);
    if (!isPositiveDecimal(total)) {
      setError("Total shares must be a positive decimal number.");
      return;
    }
    const vested = vestedShares.trim() === "" ? "0" : normalizeDecimal(vestedShares);
    if (!isDecimalString(vested) || isNegativeDecimal(vested)) {
      setError("Vested shares must be zero or a positive decimal number.");
      return;
    }
    if (compareDecimalStrings(vested, total) > 0) {
      setError("Vested shares cannot exceed total shares.");
      return;
    }
    const exercise = normalizeDecimal(exercisePrice);
    if (exercise !== "" && (!isDecimalString(exercise) || isNegativeDecimal(exercise))) {
      setError("Exercise price must be a non-negative decimal number, or blank for RSUs.");
      return;
    }
    const normalizedNote = note.trim() === "" ? null : note.trim();

    setBusy(true);
    try {
      if (grant) {
        const update: EsopGrantUpdate = {
          total_shares: total,
          vested_shares: vested,
          exercise_price_usd: exercise === "" ? null : exercise,
          grant_date: grantDate,
          vest_schedule_note: normalizedNote,
        };
        await updateEsopGrant(grant.id, update);
        onSaved(`Updated ESOP grant for ${grant.symbol}.`);
      } else {
        const create: EsopGrantCreate = {
          company_name: companyName.trim(),
          symbol: symbol.trim().toUpperCase(),
          grant_type: grantType,
          total_shares: total,
          vested_shares: vested,
          exercise_price_usd: exercise === "" ? null : exercise,
          grant_date: grantDate,
          vest_schedule_note: normalizedNote,
        };
        await createEsopGrant(create);
        onSaved(`Added ESOP grant for ${create.symbol}.`);
      }
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open onClose={onClose} labelledBy="esop-grant-form-title" panelClassName="max-w-xl">
      <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4 dark:border-slate-700">
        <h2
          id="esop-grant-form-title"
          className="text-lg font-semibold text-slate-900 dark:text-slate-100"
        >
          {isEdit ? `Edit ${grant.symbol} grant` : "Add ESOP grant"}
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close ESOP grant dialog"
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
              {grant.company_name} · {grant.symbol} · {humanize(grant.grant_type)}
            </p>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="esop-company" className={LABEL_CLASS}>
                  Company name
                </label>
                <input
                  id="esop-company"
                  type="text"
                  required
                  maxLength={200}
                  value={companyName}
                  onChange={(event) => setCompanyName(event.target.value)}
                  className={INPUT_CLASS}
                  placeholder="e.g. Qualcomm Inc."
                />
              </div>
              <div>
                <label htmlFor="esop-symbol" className={LABEL_CLASS}>
                  Ticker symbol
                </label>
                <input
                  id="esop-symbol"
                  type="text"
                  required
                  maxLength={20}
                  value={symbol}
                  onChange={(event) => setSymbol(event.target.value)}
                  className={`${INPUT_CLASS} uppercase`}
                  placeholder="e.g. QCOM"
                />
              </div>
              <div>
                <label htmlFor="esop-grant-type" className={LABEL_CLASS}>
                  Grant type
                </label>
                <select
                  id="esop-grant-type"
                  value={grantType}
                  onChange={(event) => setGrantType(event.target.value as GrantType)}
                  className={INPUT_CLASS}
                >
                  {GRANT_TYPES.map((type) => (
                    <option key={type} value={type}>
                      {type === "rsu" ? "RSU" : "Option"}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="esop-total-shares" className={LABEL_CLASS}>
                Total shares
              </label>
              <input
                id="esop-total-shares"
                type="text"
                inputMode="decimal"
                required
                value={totalShares}
                onChange={(event) => setTotalShares(event.target.value)}
                className={`${INPUT_CLASS} font-mono`}
                placeholder="e.g. 1000"
              />
            </div>
            <div>
              <label htmlFor="esop-vested-shares" className={LABEL_CLASS}>
                Vested shares
              </label>
              <input
                id="esop-vested-shares"
                type="text"
                inputMode="decimal"
                value={vestedShares}
                onChange={(event) => setVestedShares(event.target.value)}
                className={`${INPUT_CLASS} font-mono`}
                placeholder="e.g. 250 (default 0)"
              />
            </div>
            <div>
              <label htmlFor="esop-exercise-price" className={LABEL_CLASS}>
                Exercise price (USD, optional)
              </label>
              <input
                id="esop-exercise-price"
                type="text"
                inputMode="decimal"
                value={exercisePrice}
                onChange={(event) => setExercisePrice(event.target.value)}
                className={`${INPUT_CLASS} font-mono`}
                placeholder="Leave blank for RSUs"
              />
            </div>
            <div>
              <label htmlFor="esop-grant-date" className={LABEL_CLASS}>
                Grant date
              </label>
              <input
                id="esop-grant-date"
                type="date"
                required
                value={grantDate}
                onChange={(event) => setGrantDate(event.target.value)}
                className={INPUT_CLASS}
              />
            </div>
          </div>

          <div>
            <label htmlFor="esop-vest-note" className={LABEL_CLASS}>
              Vest schedule note (optional)
            </label>
            <textarea
              id="esop-vest-note"
              rows={3}
              maxLength={500}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              className={INPUT_CLASS}
              placeholder="e.g. 25% cliff after 1 year, then quarterly"
            />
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
            {busy ? "Saving…" : isEdit ? "Save changes" : "Add grant"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function DeleteGrantModal({
  grant,
  onClose,
  onDeleted,
}: {
  grant: EsopGrantOut;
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
      await deleteEsopGrant(grant.id);
      onDeleted(`Deleted ESOP grant for ${grant.symbol}.`);
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open onClose={onClose} labelledBy="esop-delete-title" panelClassName="max-w-md">
      <div className="border-b border-slate-200 px-6 py-4 dark:border-slate-700">
        <h2
          id="esop-delete-title"
          className="text-lg font-semibold text-slate-900 dark:text-slate-100"
        >
          Delete ESOP grant?
        </h2>
      </div>
      <div className="space-y-4 px-6 py-5 text-sm text-slate-700 dark:text-slate-300">
        <p>
          This permanently removes the {humanize(grant.grant_type)} grant for{" "}
          <span className="font-medium text-slate-900 dark:text-slate-100">
            {grant.symbol}
          </span>{" "}
          ({grant.company_name}). This cannot be undone.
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
          {busy ? "Deleting…" : "Delete grant"}
        </button>
      </div>
    </Modal>
  );
}
