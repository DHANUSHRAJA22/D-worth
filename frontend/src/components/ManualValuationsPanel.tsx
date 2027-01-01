"use client";

import { useState, type FormEvent } from "react";

import { StatusPill } from "@/components/ui/States";
import {
  ApiError,
  createManualValuation,
  supersedeManualValuation,
} from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { formatDate, formatDecimal } from "@/lib/format";
import type { AccountOut, ManualValuationOut } from "@/lib/types";

const AMOUNT_PATTERN = /^\d+(\.\d+)?$/;

interface ManualValuationsPanelProps {
  accounts: AccountOut[];
  manualValuations: ManualValuationOut[];
  defaultDate: string;
  onChanged: () => Promise<void>;
  onUnauthorized: () => void;
}

const INPUT_CLASS =
  "mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100";
const LABEL_CLASS = "block text-sm font-medium text-slate-800 dark:text-slate-200";
const PRIMARY_BUTTON_CLASS =
  "inline-flex min-h-11 items-center justify-center rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-900 disabled:cursor-not-allowed disabled:opacity-60 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white";
const SECONDARY_BUTTON_CLASS =
  "inline-flex min-h-9 items-center justify-center rounded-md border border-slate-400 bg-white px-3 py-1.5 text-sm font-medium text-slate-900 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700 disabled:cursor-not-allowed disabled:opacity-60 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700";

/** Create, list and supersede manual valuations for manual-entry accounts. */
export function ManualValuationsPanel({
  accounts,
  manualValuations,
  defaultDate,
  onChanged,
  onUnauthorized,
}: ManualValuationsPanelProps) {
  const manualAccounts = accounts.filter(
    (account) => account.entry_mode === "manual" && account.is_active,
  );
  const accountLabelById = new Map(accounts.map((account) => [account.id, account.label]));

  const [accountId, setAccountId] = useState("");
  const [valuationDate, setValuationDate] = useState("");
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [superseding, setSuperseding] = useState<ManualValuationOut | null>(null);
  const [supersedeDate, setSupersedeDate] = useState("");
  const [supersedeAmount, setSupersedeAmount] = useState("");
  const [supersedeNote, setSupersedeNote] = useState("");
  const [supersedeBusy, setSupersedeBusy] = useState(false);
  const [supersedeError, setSupersedeError] = useState<string | null>(null);

  const effectiveAccountId =
    accountId && manualAccounts.some((account) => account.id === accountId)
      ? accountId
      : (manualAccounts[0]?.id ?? "");
  const effectiveValuationDate = valuationDate || defaultDate;

  const selectedAccount =
    manualAccounts.find((account) => account.id === effectiveAccountId) ?? null;

  async function handleCreateSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setError(null);
    setNotice(null);
    if (!selectedAccount) {
      setError("Create a manual account before recording a valuation.");
      return;
    }
    if (!effectiveValuationDate) {
      setError("Enter a valuation date.");
      return;
    }
    const trimmedAmount = amount.trim();
    if (!AMOUNT_PATTERN.test(trimmedAmount)) {
      setError(
        "Enter a valid amount using digits and an optional decimal part (for example 12500.50).",
      );
      return;
    }
    setBusy(true);
    try {
      await createManualValuation({
        account_id: selectedAccount.id,
        valuation_date: effectiveValuationDate,
        value_amount: trimmedAmount,
        currency: selectedAccount.currency,
        note: note.trim() || null,
      });
      setAmount("");
      setNote("");
      setNotice(`Manual valuation recorded for ${selectedAccount.label}.`);
      await onChanged();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function startSupersede(valuation: ManualValuationOut) {
    setSuperseding(valuation);
    setSupersedeDate(valuation.valuation_date);
    setSupersedeAmount(valuation.value_amount);
    setSupersedeNote(valuation.note ?? "");
    setSupersedeError(null);
    setNotice(null);
  }

  async function handleSupersedeSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!superseding || supersedeBusy) return;
    setSupersedeError(null);
    if (!supersedeDate) {
      setSupersedeError("Enter a valuation date.");
      return;
    }
    const trimmedAmount = supersedeAmount.trim();
    if (!AMOUNT_PATTERN.test(trimmedAmount)) {
      setSupersedeError(
        "Enter a valid amount using digits and an optional decimal part (for example 12500.50).",
      );
      return;
    }
    setSupersedeBusy(true);
    try {
      await supersedeManualValuation(superseding.id, {
        valuation_date: supersedeDate,
        value_amount: trimmedAmount,
        currency: superseding.currency,
        note: supersedeNote.trim() || null,
      });
      setSuperseding(null);
      setNotice("Manual valuation superseded with a corrected entry.");
      await onChanged();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      setSupersedeError(errorMessage(err));
    } finally {
      setSupersedeBusy(false);
    }
  }

  return (
    <section aria-labelledby="manual-valuations-heading" className="space-y-4">
      <div>
        <h2 id="manual-valuations-heading" className="text-lg font-semibold text-slate-900 dark:text-slate-100">
          Manual valuations
        </h2>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Record or correct a value for a manual account. Corrections supersede the previous
          entry; history is never overwritten.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">Record a valuation</h3>
          {manualAccounts.length === 0 ? (
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
              Create a manual account (cash, gold, fixed deposit or other) to record a manual
              valuation.
            </p>
          ) : null}
          <form
            onSubmit={handleCreateSubmit}
            noValidate
            aria-label="Record manual valuation"
            className="mt-4 space-y-3"
          >
            {error ? (
              <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-900 dark:bg-red-950/60 dark:text-red-200">
                {error}
              </p>
            ) : null}
            {notice ? (
              <p role="status" className="rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
                {notice}
              </p>
            ) : null}
            <div>
              <label htmlFor="mv-account" className={LABEL_CLASS}>
                Manual account
              </label>
              <select
                id="mv-account"
                name="mv-account"
                value={effectiveAccountId}
                onChange={(event) => setAccountId(event.target.value)}
                disabled={manualAccounts.length === 0}
                className={INPUT_CLASS}
              >
                {manualAccounts.length === 0 ? (
                  <option value="">No manual accounts</option>
                ) : null}
                {manualAccounts.map((account) => (
                  <option key={account.id} value={account.id}>
                    {account.label} ({account.currency})
                  </option>
                ))}
              </select>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="mv-date" className={LABEL_CLASS}>
                  Valuation date
                </label>
                <input
                  id="mv-date"
                  name="mv-date"
                  type="date"
                  value={effectiveValuationDate}
                  onChange={(event) => setValuationDate(event.target.value)}
                  className={INPUT_CLASS}
                />
              </div>
              <div>
                <label htmlFor="mv-amount" className={LABEL_CLASS}>
                  Value amount{selectedAccount ? ` (${selectedAccount.currency})` : ""}
                </label>
                <input
                  id="mv-amount"
                  name="mv-amount"
                  type="text"
                  inputMode="decimal"
                  autoComplete="off"
                  placeholder="e.g. 12500.50"
                  value={amount}
                  onChange={(event) => setAmount(event.target.value)}
                  className={INPUT_CLASS}
                />
              </div>
            </div>
            <div>
              <label htmlFor="mv-note" className={LABEL_CLASS}>
                Note (optional)
              </label>
              <textarea
                id="mv-note"
                name="mv-note"
                rows={2}
                maxLength={1000}
                value={note}
                onChange={(event) => setNote(event.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <button
              type="submit"
              disabled={busy || manualAccounts.length === 0}
              className={PRIMARY_BUTTON_CLASS}
            >
              {busy ? "Saving…" : "Save manual valuation"}
            </button>
          </form>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">Valuation history</h3>
          {manualValuations.length === 0 ? (
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">No manual valuations recorded yet.</p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-700">
                <caption className="sr-only">Manual valuation history</caption>
                <thead className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-400">
                  <tr>
                    <th scope="col" className="py-2 pr-3">
                      Date
                    </th>
                    <th scope="col" className="py-2 pr-3">
                      Account
                    </th>
                    <th scope="col" className="py-2 pr-3">
                      Value
                    </th>
                    <th scope="col" className="py-2 pr-3">
                      Status
                    </th>
                    <th scope="col" className="py-2">
                      Action
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {manualValuations.map((valuation) => {
                    const accountLabel =
                      accountLabelById.get(valuation.account_id) ?? "Unknown account";
                    return (
                      <tr key={valuation.id} className="align-top">
                        <td className="whitespace-nowrap py-2 pr-3 text-slate-900 dark:text-slate-100">
                          {formatDate(valuation.valuation_date)}
                        </td>
                        <td className="py-2 pr-3 text-slate-900 dark:text-slate-100">
                          {accountLabel}
                          {valuation.note ? (
                            <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">{valuation.note}</p>
                          ) : null}
                        </td>
                        <td className="whitespace-nowrap py-2 pr-3 text-slate-900 dark:text-slate-100">
                          {formatDecimal(valuation.value_amount)}{" "}
                          <span className="text-xs text-slate-600 dark:text-slate-400">{valuation.currency}</span>
                        </td>
                        <td className="py-2 pr-3">
                          <StatusPill status={valuation.status} />
                        </td>
                        <td className="py-2">
                          {valuation.status === "active" ? (
                            <button
                              type="button"
                              onClick={() => startSupersede(valuation)}
                              aria-label={`Supersede valuation for ${accountLabel} on ${valuation.valuation_date}`}
                              className={SECONDARY_BUTTON_CLASS}
                            >
                              Supersede
                            </button>
                          ) : (
                            <span className="text-xs text-slate-500 dark:text-slate-400">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {superseding ? (
            <form
              onSubmit={handleSupersedeSubmit}
              noValidate
              aria-label="Supersede manual valuation"
              className="mt-4 space-y-3 rounded-md border border-slate-300 bg-slate-50 p-4 dark:border-slate-700 dark:bg-slate-800"
            >
              <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Supersede valuation for {accountLabelById.get(superseding.account_id) ?? "account"}{" "}
                dated {formatDate(superseding.valuation_date)}
              </h4>
              {supersedeError ? (
                <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-900 dark:bg-red-950/60 dark:text-red-200">
                  {supersedeError}
                </p>
              ) : null}
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="supersede-date" className={LABEL_CLASS}>
                    Valuation date
                  </label>
                  <input
                    id="supersede-date"
                    name="supersede-date"
                    type="date"
                    value={supersedeDate}
                    onChange={(event) => setSupersedeDate(event.target.value)}
                    className={INPUT_CLASS}
                  />
                </div>
                <div>
                  <label htmlFor="supersede-amount" className={LABEL_CLASS}>
                    Corrected value ({superseding.currency})
                  </label>
                  <input
                    id="supersede-amount"
                    name="supersede-amount"
                    type="text"
                    inputMode="decimal"
                    autoComplete="off"
                    value={supersedeAmount}
                    onChange={(event) => setSupersedeAmount(event.target.value)}
                    className={INPUT_CLASS}
                  />
                </div>
              </div>
              <div>
                <label htmlFor="supersede-note" className={LABEL_CLASS}>
                  Note (optional)
                </label>
                <textarea
                  id="supersede-note"
                  name="supersede-note"
                  rows={2}
                  maxLength={1000}
                  value={supersedeNote}
                  onChange={(event) => setSupersedeNote(event.target.value)}
                  className={INPUT_CLASS}
                />
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="submit" disabled={supersedeBusy} className={PRIMARY_BUTTON_CLASS}>
                  {supersedeBusy ? "Saving…" : "Save correction"}
                </button>
                <button
                  type="button"
                  onClick={() => setSuperseding(null)}
                  disabled={supersedeBusy}
                  className={SECONDARY_BUTTON_CLASS}
                >
                  Cancel
                </button>
              </div>
            </form>
          ) : null}
        </div>
      </div>
    </section>
  );
}
