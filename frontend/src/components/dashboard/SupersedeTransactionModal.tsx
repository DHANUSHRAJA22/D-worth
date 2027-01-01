"use client";

import { useState, type FormEvent } from "react";

import { useDashboard } from "@/components/dashboard/DashboardContext";
import { Modal } from "@/components/ui/Modal";
import { supersedeTransaction } from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { formatDate, formatDecimal, humanize, utcToday } from "@/lib/format";
import type { TransactionOut } from "@/lib/types";

const DECIMAL_PATTERN = /^\d+(\.\d+)?$/;

const INPUT_CLASS =
  "mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100";
const LABEL_CLASS = "block text-sm font-medium text-slate-800 dark:text-slate-200";

interface SupersedeTransactionModalProps {
  transaction: TransactionOut;
  onClose: () => void;
  onSaved: () => Promise<void> | void;
}

/**
 * Correction flow (D-021): records a superseding transaction. The original
 * entry stays in history marked "superseded"; nothing is overwritten.
 */
export function SupersedeTransactionModal({
  transaction,
  onClose,
  onSaved,
}: SupersedeTransactionModalProps) {
  const { bumpDataVersion } = useDashboard();
  const [tradeDate, setTradeDate] = useState(transaction.trade_date);
  const [quantity, setQuantity] = useState(transaction.quantity ?? "");
  const [unitPrice, setUnitPrice] = useState(transaction.unit_price ?? "");
  const [grossAmount, setGrossAmount] = useState(transaction.gross_amount ?? "");
  const [fees, setFees] = useState(transaction.fees_amount);
  const [taxes, setTaxes] = useState(transaction.taxes_amount);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isIncome = transaction.transaction_type === "dividend" || transaction.transaction_type === "interest";

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setError(null);

    if (!tradeDate) {
      setError("Enter the trade date.");
      return;
    }
    if (tradeDate > utcToday()) {
      setError("The trade date cannot be in the future.");
      return;
    }
    const values = [quantity, unitPrice, grossAmount, fees, taxes];
    for (const value of values) {
      if (value.trim() && !DECIMAL_PATTERN.test(value.trim())) {
        setError("Amounts and quantities must use digits with an optional decimal part.");
        return;
      }
    }

    setBusy(true);
    try {
      await supersedeTransaction(transaction.id, {
        trade_date: tradeDate,
        quantity: quantity.trim() || undefined,
        unit_price: unitPrice.trim() || undefined,
        gross_amount: grossAmount.trim() || undefined,
        fees_amount: fees.trim() || "0",
        taxes_amount: taxes.trim() || "0",
      });
      bumpDataVersion();
      await onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal open onClose={onClose} labelledBy="supersede-txn-title" panelClassName="max-w-xl">
      <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4 dark:border-slate-700">
        <h2 id="supersede-txn-title" className="text-lg font-semibold text-slate-900 dark:text-slate-100">
          Correct transaction
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close correct transaction dialog"
          className="rounded-md p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
        >
          <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
            <path d="M6.28 5.22a.75.75 0 0 0-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 1 0 1.06 1.06L10 11.06l3.72 3.72a.75.75 0 1 0 1.06-1.06L11.06 10l3.72-3.72a.75.75 0 0 0-1.06-1.06L10 8.94 6.28 5.22Z" />
          </svg>
        </button>
      </div>

      <form onSubmit={handleSubmit} className="flex min-h-0 flex-1 flex-col">
        <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
          <div className="rounded-md bg-slate-50 px-4 py-3 text-sm dark:bg-slate-800">
            <p className="font-medium text-slate-900 dark:text-slate-100">
              Original: {humanize(transaction.transaction_type)}{" "}
              {transaction.symbol ?? transaction.instrument_name ?? ""} ·{" "}
              {formatDate(transaction.trade_date)}
            </p>
            <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
              {transaction.quantity !== null ? `${formatDecimal(transaction.quantity)} units` : "—"}
              {transaction.unit_price !== null ? ` @ ${formatDecimal(transaction.unit_price)}` : ""}
              {transaction.net_amount !== null ? ` · net ${formatDecimal(transaction.net_amount)} ${transaction.currency}` : ""}
            </p>
            <p className="mt-2 text-xs text-amber-900 dark:text-amber-200">
              Saving records a corrected replacement and marks the original as superseded. History
              is kept and audited; nothing is overwritten.
            </p>
          </div>

          {error ? (
            <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-900 dark:bg-red-950/60 dark:text-red-200">
              {error}
            </p>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="supersede-date" className={LABEL_CLASS}>Trade date</label>
              <input
                id="supersede-date"
                type="date"
                required
                value={tradeDate}
                onChange={(event) => setTradeDate(event.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            {!isIncome ? (
              <div>
                <label htmlFor="supersede-quantity" className={LABEL_CLASS}>Quantity</label>
                <input
                  id="supersede-quantity"
                  type="text"
                  inputMode="decimal"
                  autoComplete="off"
                  value={quantity}
                  onChange={(event) => setQuantity(event.target.value)}
                  className={INPUT_CLASS}
                />
              </div>
            ) : null}
          </div>

          {!isIncome ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="supersede-price" className={LABEL_CLASS}>Unit price</label>
                <input
                  id="supersede-price"
                  type="text"
                  inputMode="decimal"
                  autoComplete="off"
                  value={unitPrice}
                  onChange={(event) => setUnitPrice(event.target.value)}
                  className={INPUT_CLASS}
                />
              </div>
              <div className="hidden sm:block" aria-hidden="true" />
            </div>
          ) : null}

          {isIncome ? (
            <div>
              <label htmlFor="supersede-gross" className={LABEL_CLASS}>
                Gross amount ({transaction.currency})
              </label>
              <input
                id="supersede-gross"
                type="text"
                inputMode="decimal"
                autoComplete="off"
                value={grossAmount}
                onChange={(event) => setGrossAmount(event.target.value)}
                className={INPUT_CLASS}
              />
            </div>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="supersede-fees" className={LABEL_CLASS}>Fees</label>
              <input
                id="supersede-fees"
                type="text"
                inputMode="decimal"
                autoComplete="off"
                value={fees}
                onChange={(event) => setFees(event.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="supersede-taxes" className={LABEL_CLASS}>Taxes</label>
              <input
                id="supersede-taxes"
                type="text"
                inputMode="decimal"
                autoComplete="off"
                value={taxes}
                onChange={(event) => setTaxes(event.target.value)}
                className={INPUT_CLASS}
              />
            </div>
          </div>
        </div>

        <div className="flex justify-end gap-2 border-t border-slate-200 px-6 py-4 dark:border-slate-700">
          <button
            type="button"
            onClick={onClose}
            className="min-h-11 rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy}
            className="min-h-11 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {busy ? "Saving…" : "Save correction"}
          </button>
        </div>
      </form>
    </Modal>
  );
}