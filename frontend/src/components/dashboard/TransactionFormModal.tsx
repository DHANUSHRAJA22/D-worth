"use client";

import { useState, type FormEvent } from "react";

import { useDashboard } from "@/components/dashboard/DashboardContext";
import { Modal } from "@/components/ui/Modal";
import { createManualTransaction } from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { humanize, utcToday } from "@/lib/format";
import type { AccountOut } from "@/lib/types";

const DECIMAL_PATTERN = /^\d+(\.\d+)?$/;

const TRANSACTION_TYPES = [
  "sell",
  "dividend",
  "interest",
  "buy",
  "bonus",
  "transfer_in",
  "transfer_out",
] as const;

type TransactionType = (typeof TRANSACTION_TYPES)[number];

const ASSET_CLASSES = [
  "indian_equity",
  "indian_mutual_fund",
  "us_equity",
  "etf",
  "gold_etf",
  "sgb",
  "other",
];

const INPUT_CLASS =
  "mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100";
const LABEL_CLASS = "block text-sm font-medium text-slate-800 dark:text-slate-200";

interface TransactionFormModalProps {
  accounts: AccountOut[];
  onClose: () => void;
  onSaved: () => Promise<void> | void;
}

/** Records a manual sell / dividend / other transaction (D-021). */
export function TransactionFormModal({ accounts, onClose, onSaved }: TransactionFormModalProps) {
  const { bumpDataVersion } = useDashboard();
  const [transactionType, setTransactionType] = useState<TransactionType>("sell");
  const [accountId, setAccountId] = useState(accounts[0]?.id ?? "");
  const [symbol, setSymbol] = useState("");
  const [instrumentName, setInstrumentName] = useState("");
  const [assetClass, setAssetClass] = useState("indian_equity");
  const [exchange, setExchange] = useState("");
  const [tradeDate, setTradeDate] = useState(utcToday());
  const [quantity, setQuantity] = useState("");
  const [unitPrice, setUnitPrice] = useState("");
  const [grossAmount, setGrossAmount] = useState("");
  const [fees, setFees] = useState("0");
  const [taxes, setTaxes] = useState("0");
  const [currency, setCurrency] = useState(accounts[0]?.currency ?? "INR");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isIncome = transactionType === "dividend" || transactionType === "interest";
  const isTrade = transactionType === "buy" || transactionType === "sell";
  const account = accounts.find((item) => item.id === accountId);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setError(null);

    if (!accountId) {
      setError("Choose an account for this entry.");
      return;
    }
    if (!symbol.trim()) {
      setError("Enter the symbol or scheme code.");
      return;
    }
    if (!tradeDate) {
      setError("Enter the trade date.");
      return;
    }
    if (tradeDate > utcToday()) {
      setError("The trade date cannot be in the future.");
      return;
    }
    const normalizedCurrency = currency.trim().toUpperCase();
    if (!/^[A-Z]{3}$/.test(normalizedCurrency)) {
      setError("Enter a 3-letter currency code, for example INR or USD.");
      return;
    }
    const decimalInputs: Array<[string, string]> = [
      [quantity, quantity],
      [unitPrice, unitPrice],
      [grossAmount, grossAmount],
      [fees, fees],
      [taxes, taxes],
    ];
    for (const [value] of decimalInputs) {
      if (value.trim() && !DECIMAL_PATTERN.test(value.trim())) {
        setError("Amounts and quantities must use digits with an optional decimal part.");
        return;
      }
    }
    if (isTrade && (!quantity.trim() || !unitPrice.trim())) {
      setError("Enter both quantity and unit price for a buy or sell.");
      return;
    }
    if (isIncome && !grossAmount.trim()) {
      setError("Enter the gross income amount.");
      return;
    }

    setBusy(true);
    try {
      await createManualTransaction({
        account_id: accountId,
        symbol: symbol.trim().toUpperCase(),
        instrument_name: instrumentName.trim() || undefined,
        asset_class: assetClass,
        exchange: exchange.trim().toUpperCase() || undefined,
        transaction_type: transactionType,
        trade_date: tradeDate,
        quantity: quantity.trim() || undefined,
        unit_price: unitPrice.trim() || undefined,
        gross_amount: grossAmount.trim() || undefined,
        fees_amount: fees.trim() || "0",
        taxes_amount: taxes.trim() || "0",
        currency: normalizedCurrency,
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
    <Modal open onClose={onClose} labelledBy="manual-txn-title" panelClassName="max-w-xl">
      <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4 dark:border-slate-700">
        <h2 id="manual-txn-title" className="text-lg font-semibold text-slate-900 dark:text-slate-100">
          Record a transaction
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close record transaction dialog"
          className="rounded-md p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
        >
          <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
            <path d="M6.28 5.22a.75.75 0 0 0-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 1 0 1.06 1.06L10 11.06l3.72 3.72a.75.75 0 1 0 1.06-1.06L11.06 10l3.72-3.72a.75.75 0 0 0-1.06-1.06L10 8.94 6.28 5.22Z" />
          </svg>
        </button>
      </div>

      <form onSubmit={handleSubmit} className="flex min-h-0 flex-1 flex-col">
        <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Manual entries are labelled as user-entered cost basis and valued against recorded
            market prices. Corrections use supersede — history is never overwritten.
          </p>

          {error ? (
            <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-900 dark:bg-red-950/60 dark:text-red-200">
              {error}
            </p>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="txn-type" className={LABEL_CLASS}>Type</label>
              <select
                id="txn-type"
                value={transactionType}
                onChange={(event) => setTransactionType(event.target.value as TransactionType)}
                className={INPUT_CLASS}
              >
                {TRANSACTION_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {humanize(type)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="txn-account" className={LABEL_CLASS}>Account</label>
              <select
                id="txn-account"
                value={accountId}
                onChange={(event) => {
                  setAccountId(event.target.value);
                  const next = accounts.find((item) => item.id === event.target.value);
                  if (next) setCurrency(next.currency);
                }}
                disabled={accounts.length === 0}
                className={INPUT_CLASS}
              >
                {accounts.length === 0 ? <option value="">No accounts yet</option> : null}
                {accounts.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.label} ({item.currency})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="txn-symbol" className={LABEL_CLASS}>Symbol / scheme code</label>
              <input
                id="txn-symbol"
                type="text"
                required
                maxLength={64}
                value={symbol}
                onChange={(event) => setSymbol(event.target.value)}
                placeholder="e.g. RELIANCE"
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="txn-name" className={LABEL_CLASS}>Name (optional)</label>
              <input
                id="txn-name"
                type="text"
                maxLength={300}
                value={instrumentName}
                onChange={(event) => setInstrumentName(event.target.value)}
                className={INPUT_CLASS}
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="txn-asset" className={LABEL_CLASS}>Asset class</label>
              <select
                id="txn-asset"
                value={assetClass}
                onChange={(event) => setAssetClass(event.target.value)}
                className={INPUT_CLASS}
              >
                {ASSET_CLASSES.map((assetClassOption) => (
                  <option key={assetClassOption} value={assetClassOption}>
                    {humanize(assetClassOption)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="txn-exchange" className={LABEL_CLASS}>Exchange (optional)</label>
              <input
                id="txn-exchange"
                type="text"
                maxLength={32}
                value={exchange}
                onChange={(event) => setExchange(event.target.value)}
                placeholder="e.g. NSE"
                className={INPUT_CLASS}
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="txn-date" className={LABEL_CLASS}>Trade date</label>
              <input
                id="txn-date"
                type="date"
                required
                max={utcToday()}
                value={tradeDate}
                onChange={(event) => setTradeDate(event.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="txn-currency" className={LABEL_CLASS}>Currency</label>
              <input
                id="txn-currency"
                type="text"
                required
                maxLength={3}
                autoComplete="off"
                value={currency}
                onChange={(event) =>
                  setCurrency(event.target.value.toUpperCase().replace(/[^A-Z]/g, "").slice(0, 3))
                }
                className={`${INPUT_CLASS} uppercase`}
              />
            </div>
          </div>

          {isTrade || transactionType === "bonus" ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="txn-quantity" className={LABEL_CLASS}>Quantity</label>
                <input
                  id="txn-quantity"
                  type="text"
                  inputMode="decimal"
                  autoComplete="off"
                  required={isTrade}
                  value={quantity}
                  onChange={(event) => setQuantity(event.target.value)}
                  className={INPUT_CLASS}
                />
              </div>
              {isTrade ? (
                <div>
                  <label htmlFor="txn-price" className={LABEL_CLASS}>Unit price</label>
                  <input
                    id="txn-price"
                    type="text"
                    inputMode="decimal"
                    autoComplete="off"
                    required
                    value={unitPrice}
                    onChange={(event) => setUnitPrice(event.target.value)}
                    className={INPUT_CLASS}
                  />
                </div>
              ) : null}
            </div>
          ) : null}

          {isIncome ? (
            <div>
              <label htmlFor="txn-gross" className={LABEL_CLASS}>
                Gross amount ({normalizedCurrencyLabel(currency)})
              </label>
              <input
                id="txn-gross"
                type="text"
                inputMode="decimal"
                autoComplete="off"
                required
                value={grossAmount}
                onChange={(event) => setGrossAmount(event.target.value)}
                placeholder="e.g. 450.00"
                className={INPUT_CLASS}
              />
            </div>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="txn-fees" className={LABEL_CLASS}>Fees</label>
              <input
                id="txn-fees"
                type="text"
                inputMode="decimal"
                autoComplete="off"
                value={fees}
                onChange={(event) => setFees(event.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label htmlFor="txn-taxes" className={LABEL_CLASS}>Taxes</label>
              <input
                id="txn-taxes"
                type="text"
                inputMode="decimal"
                autoComplete="off"
                value={taxes}
                onChange={(event) => setTaxes(event.target.value)}
                className={INPUT_CLASS}
              />
            </div>
          </div>
          {account ? (
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Account currency is {account.currency}; change it above only if this entry is in
              another currency.
            </p>
          ) : null}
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
            disabled={busy || accounts.length === 0}
            className="min-h-11 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {busy ? "Saving…" : "Save transaction"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function normalizedCurrencyLabel(currency: string): string {
  return currency.trim().toUpperCase() || "INR";
}