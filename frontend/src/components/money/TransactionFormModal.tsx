"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Modal } from "@/components/ui/Modal";
import {
  createMMTransaction,
  listCards,
  updateMMTransaction,
  uploadMMReceipt,
} from "@/lib/api";
import { utcToday } from "@/lib/format";
import type {
  CardOut,
  MMCategoryOut,
  MMCommitmentKind,
  MMIncomeStatus,
  MMPaymentMethod,
  MMSavingsKind,
  MMTransactionOut,
  MMTxType,
} from "@/lib/types";

const TX_TYPE_LABELS: { value: MMTxType; label: string }[] = [
  { value: "expense", label: "Expense" },
  { value: "income", label: "Income" },
  { value: "savings", label: "Savings" },
  { value: "commitment", label: "Commitment" },
  { value: "transfer", label: "Transfer" },
];

const PAYMENT_METHODS: { value: MMPaymentMethod; label: string }[] = [
  { value: "upi", label: "UPI" },
  { value: "credit_card", label: "Credit card" },
  { value: "debit_card", label: "Debit card" },
  { value: "cash", label: "Cash" },
  { value: "bank_transfer", label: "Bank transfer" },
  { value: "other", label: "Other" },
];

export function TransactionFormModal({
  open,
  onClose,
  categories,
  initialType = "expense",
  quickExpenseMode = false,
  editing,
  onSaved,
}: {
  open: boolean;
  onClose: () => void;
  categories: MMCategoryOut[];
  initialType?: MMTxType;
  quickExpenseMode?: boolean;
  editing?: MMTransactionOut | null;
  onSaved: () => void;
}) {
  const [txType, setTxType] = useState<MMTxType>(initialType);
  const [amount, setAmount] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [txDate, setTxDate] = useState(utcToday());
  const [merchant, setMerchant] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<MMPaymentMethod>("upi");
  const [accountLabel, setAccountLabel] = useState("");
  const [cardId, setCardId] = useState("");
  const [description, setDescription] = useState("");
  const [notes, setNotes] = useState("");
  const [isRecurring, setIsRecurring] = useState(false);
  const [frequency, setFrequency] = useState<"weekly" | "monthly" | "quarterly" | "yearly">("monthly");
  const [incomeStatus, setIncomeStatus] = useState<MMIncomeStatus>("received");
  const [savingsKind, setSavingsKind] = useState<MMSavingsKind>("sip");
  const [commitmentKind, setCommitmentKind] = useState<MMCommitmentKind>("none");
  const [principalPart, setPrincipalPart] = useState("");
  const [interestPart, setInterestPart] = useState("");
  const [receiptFile, setReceiptFile] = useState<File | null>(null);
  const [showDetails, setShowDetails] = useState(!quickExpenseMode);
  const [cards, setCards] = useState<CardOut[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setReceiptFile(null);
    void listCards()
      .then((res) => setCards(res))
      .catch(() => setCards([]));

    if (editing) {
      setTxType(editing.tx_type);
      setAmount(editing.amount);
      setCategoryId(editing.category_id ?? "");
      setTxDate(editing.tx_date);
      setMerchant(editing.merchant ?? "");
      setPaymentMethod(editing.payment_method);
      setAccountLabel(editing.account_label ?? "");
      setCardId(editing.card_id ?? "");
      setDescription(editing.description ?? "");
      setNotes(editing.notes ?? "");
      setIsRecurring(editing.is_recurring);
      setIncomeStatus(editing.income_status ?? "received");
      setSavingsKind(editing.savings_kind ?? "general");
      setCommitmentKind(editing.commitment_kind ?? "none");
      setPrincipalPart(editing.principal_component ?? "");
      setInterestPart(editing.interest_component ?? "");
      setShowDetails(true);
    } else {
      setTxType(initialType);
      setAmount("");
      setCategoryId("");
      setTxDate(utcToday());
      setMerchant("");
      setPaymentMethod("upi");
      setAccountLabel("");
      setCardId("");
      setDescription("");
      setNotes("");
      setIsRecurring(false);
      setIncomeStatus("received");
      setSavingsKind("sip");
      setCommitmentKind(initialType === "commitment" ? "insurance" : "none");
      setPrincipalPart("");
      setInterestPart("");
      setShowDetails(!quickExpenseMode);
    }
  }, [open, editing, initialType, quickExpenseMode]);

  const filteredCategories = categories.filter(
    (c) => c.tx_type === txType && c.parent_id === null,
  );

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!amount || Number(amount) <= 0) {
      setError("Enter a valid positive amount.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const payload = {
        tx_type: txType,
        amount,
        category_id: categoryId || null,
        tx_date: txDate,
        merchant: merchant.trim() || null,
        payment_method: paymentMethod,
        account_label: accountLabel.trim() || null,
        card_id: cardId || null,
        description: description.trim() || null,
        notes: notes.trim() || null,
        is_recurring: isRecurring,
        recurring_frequency: isRecurring ? frequency : null,
        income_status: txType === "income" ? incomeStatus : null,
        savings_kind: txType === "savings" ? savingsKind : null,
        commitment_kind: (
          txType === "commitment"
            ? commitmentKind === "none"
              ? "other"
              : commitmentKind
            : txType === "transfer" && commitmentKind === "card_bill_payment"
              ? "card_bill_payment"
              : "none"
        ) as MMCommitmentKind,
        principal_component: principalPart || null,
        interest_component: interestPart || null,
      };
      const saved = editing
        ? await updateMMTransaction(editing.id, payload)
        : await createMMTransaction(payload);
      if (receiptFile) {
        await uploadMMReceipt(saved.id, receiptFile);
      }
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save transaction.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      labelledBy="mm-tx-modal-title"
      panelClassName="max-w-2xl"
    >
      <div className="flex items-center justify-between border-b border-[var(--dw-border-color)] px-6 py-4">
        <div>
          <h2 id="mm-tx-modal-title" className="dw-display text-xl font-semibold text-slate-900 dark:text-slate-50">
            {editing
              ? "Edit transaction"
              : quickExpenseMode
                ? "Quick add expense"
                : "Add transaction"}
          </h2>
          <p className="text-xs text-[var(--dw-muted)]">
            {quickExpenseMode && !editing
              ? "Amount and category are all you need to log fast."
              : "Transfers and card bill payments never double-count as expenses."}
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="rounded-lg p-1.5 text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)]"
        >
          ✕
        </button>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-1 flex-col overflow-hidden">
        <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
          {!quickExpenseMode || editing ? (
            <div className="flex flex-wrap gap-1.5">
              {TX_TYPE_LABELS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => {
                    setTxType(opt.value);
                    setCategoryId("");
                    if (opt.value === "commitment") setCommitmentKind("insurance");
                    else if (opt.value === "transfer") setCommitmentKind("none");
                    else setCommitmentKind("none");
                  }}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                    txType === opt.value
                      ? "border-[var(--dw-accent)] bg-[var(--dw-accent-soft)] text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
                      : "border-[var(--dw-border-color)] text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)]"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
                Amount (₹) *
              </label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                autoFocus
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                placeholder="0.00"
                className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm tabular-nums text-[var(--dw-ink)]"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
                Category
              </label>
              <select
                value={categoryId}
                onChange={(e) => setCategoryId(e.target.value)}
                className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm text-[var(--dw-ink)]"
              >
                <option value="">Select category…</option>
                {filteredCategories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Contextual subtype pickers */}
          {txType === "income" ? (
            <div className="flex items-center gap-3 rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] p-3 text-xs">
              <span className="font-medium text-[var(--dw-ink)]">Status:</span>
              <label className="inline-flex items-center gap-1.5">
                <input
                  type="radio"
                  checked={incomeStatus === "received"}
                  onChange={() => setIncomeStatus("received")}
                />
                Received (counts in balance)
              </label>
              <label className="inline-flex items-center gap-1.5">
                <input
                  type="radio"
                  checked={incomeStatus === "expected"}
                  onChange={() => setIncomeStatus("expected")}
                />
                Expected (tracked separately)
              </label>
            </div>
          ) : null}

          {txType === "savings" ? (
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
                Savings classification
              </label>
              <select
                value={savingsKind}
                onChange={(e) => setSavingsKind(e.target.value as MMSavingsKind)}
                className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm text-[var(--dw-ink)]"
              >
                <option value="sip">Mutual fund SIP</option>
                <option value="direct_investment">Direct investment</option>
                <option value="fd">Fixed deposit (FD)</option>
                <option value="rd">Recurring deposit (RD)</option>
                <option value="emergency_fund">Emergency fund</option>
                <option value="general">General savings</option>
                <option value="other">Other</option>
              </select>
            </div>
          ) : null}

          {txType === "commitment" ? (
            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
                  Commitment type
                </label>
                <select
                  value={commitmentKind}
                  onChange={(e) => setCommitmentKind(e.target.value as MMCommitmentKind)}
                  className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm text-[var(--dw-ink)]"
                >
                  <option value="insurance">Insurance premium</option>
                  <option value="loan_emi">Loan EMI</option>
                  <option value="tax">Tax & government payment</option>
                  <option value="other">Other commitment</option>
                </select>
              </div>
              {commitmentKind === "loan_emi" ? (
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs text-[var(--dw-muted)]">
                      Principal component (optional)
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      value={principalPart}
                      onChange={(e) => setPrincipalPart(e.target.value)}
                      className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm tabular-nums"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs text-[var(--dw-muted)]">
                      Interest component (optional)
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      value={interestPart}
                      onChange={(e) => setInterestPart(e.target.value)}
                      className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm tabular-nums"
                    />
                  </div>
                </div>
              ) : null}
            </div>
          ) : null}

          {txType === "transfer" ? (
            <label className="flex items-center gap-2 rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] p-3 text-xs text-[var(--dw-ink)]">
              <input
                type="checkbox"
                checked={commitmentKind === "card_bill_payment"}
                onChange={(e) =>
                  setCommitmentKind(e.target.checked ? "card_bill_payment" : "none")
                }
              />
              This is a credit card bill payment (prevents double-counting card purchases as expenses)
            </label>
          ) : null}

          {!showDetails ? (
            <button
              type="button"
              onClick={() => setShowDetails(true)}
              className="text-xs font-medium text-[var(--dw-accent)] hover:underline dark:text-[var(--dw-accent-ink)]"
            >
              + Add date, merchant, payment method, card, notes or receipt
            </button>
          ) : (
            <div className="space-y-4 border-t border-[var(--dw-border-color)] pt-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
                    Date *
                  </label>
                  <input
                    type="date"
                    required
                    value={txDate}
                    onChange={(e) => setTxDate(e.target.value)}
                    className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm text-[var(--dw-ink)]"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
                    Payment method
                  </label>
                  <select
                    value={paymentMethod}
                    onChange={(e) => setPaymentMethod(e.target.value as MMPaymentMethod)}
                    className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm text-[var(--dw-ink)]"
                  >
                    {PAYMENT_METHODS.map((pm) => (
                      <option key={pm.value} value={pm.value}>
                        {pm.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
                    Merchant / recipient
                  </label>
                  <input
                    type="text"
                    value={merchant}
                    onChange={(e) => setMerchant(e.target.value)}
                    placeholder="e.g. Swiggy, Amazon, Landlord"
                    className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm text-[var(--dw-ink)]"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
                    Account / card
                  </label>
                  {cards.length > 0 ? (
                    <select
                      value={cardId}
                      onChange={(e) => setCardId(e.target.value)}
                      className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm text-[var(--dw-ink)]"
                    >
                      <option value="">Manual account label…</option>
                      {cards.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.bank_name} {c.card_name}
                          {c.last_four ? ` ••${c.last_four}` : ""}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <input
                      type="text"
                      value={accountLabel}
                      onChange={(e) => setAccountLabel(e.target.value)}
                      placeholder="e.g. HDFC Savings"
                      className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm text-[var(--dw-ink)]"
                    />
                  )}
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
                  Description
                </label>
                <input
                  type="text"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Short note about this entry"
                  className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm text-[var(--dw-ink)]"
                />
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
                  Notes
                </label>
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm text-[var(--dw-ink)]"
                />
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
                    Receipt (optional, max 5 MB)
                  </label>
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp,application/pdf"
                    onChange={(e) => setReceiptFile(e.target.files?.[0] ?? null)}
                    className="w-full text-xs text-[var(--dw-muted)]"
                  />
                </div>
                <div className="flex flex-col justify-center gap-2">
                  <label className="inline-flex items-center gap-2 text-xs font-medium text-[var(--dw-ink)]">
                    <input
                      type="checkbox"
                      checked={isRecurring}
                      onChange={(e) => setIsRecurring(e.target.checked)}
                    />
                    Recurring entry
                  </label>
                  {isRecurring ? (
                    <select
                      value={frequency}
                      onChange={(e) =>
                        setFrequency(e.target.value as "weekly" | "monthly" | "quarterly" | "yearly")
                      }
                      className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-2.5 py-1.5 text-xs"
                    >
                      <option value="weekly">Weekly</option>
                      <option value="monthly">Monthly</option>
                      <option value="quarterly">Quarterly</option>
                      <option value="yearly">Yearly</option>
                    </select>
                  ) : null}
                </div>
              </div>
            </div>
          )}

          {error ? (
            <p role="alert" className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300">
              {error}
            </p>
          ) : null}
        </div>

        <div className="flex items-center justify-end gap-2 border-t border-[var(--dw-border-color)] bg-[var(--dw-surface)] px-6 py-4">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-[var(--dw-border-color)] px-4 py-2 text-xs font-medium text-[var(--dw-ink)] hover:bg-[var(--dw-surface-subtle)]"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-[var(--dw-accent)] px-5 py-2 text-xs font-semibold text-white hover:bg-[var(--dw-accent-hover)] disabled:opacity-60"
          >
            {saving ? "Saving…" : editing ? "Save changes" : "Save entry"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
