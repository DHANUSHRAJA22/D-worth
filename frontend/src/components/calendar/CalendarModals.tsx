"use client";

import { useState, type FormEvent } from "react";

import { Modal } from "@/components/ui/Modal";
import { createCalendarEvent, updateCalendarPreferences } from "@/lib/api";
import type {
  CalendarEventType,
  CalendarFrequency,
  CalendarPreferenceOut,
} from "@/lib/types";

const MANUAL_EVENT_TYPES: Array<{ value: CalendarEventType; label: string; isIncome?: boolean }> = [
  { value: "fd_maturity", label: "FD maturity / interest payout" },
  { value: "rd_installment", label: "RD installment" },
  { value: "salary_income", label: "Expected salary / rental / dividend income", isIncome: true },
  { value: "insurance", label: "Insurance premium / renewal" },
  { value: "tax", label: "Advance tax / ITR / GST deadline" },
  { value: "custom", label: "Custom financial commitment" },
];

export function AddCalendarEventModal({
  defaultDate,
  onClose,
  onSaved,
}: {
  defaultDate: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [eventType, setEventType] = useState<CalendarEventType>("fd_maturity");
  const [title, setTitle] = useState("");
  const [institution, setInstitution] = useState("");
  const [eventDate, setEventDate] = useState(defaultDate);
  const [amount, setAmount] = useState("");
  const [frequency, setFrequency] = useState<CalendarFrequency>("once");
  const [reminderDays, setReminderDays] = useState("7, 1");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!title.trim() || !eventDate) {
      setError("Title and date are required.");
      return;
    }
    const parsedDays = reminderDays
      .split(",")
      .map((s) => Number(s.trim()))
      .filter((n) => Number.isInteger(n) && n >= 0 && n <= 60);

    setSaving(true);
    try {
      await createCalendarEvent({
        event_type: eventType,
        title: title.trim(),
        institution: institution.trim() || null,
        event_date: eventDate,
        amount: amount.trim() || null,
        is_income: eventType === "salary_income",
        frequency,
        reminder_days_before: parsedDays,
        notes: notes.trim() || null,
      });
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save event.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal open labelledBy="add-cal-event-title" onClose={onClose} panelClassName="max-w-lg max-h-[90dvh]">
      <div className="flex shrink-0 items-center justify-between border-b border-[var(--dw-border-color)] px-6 py-4">
        <h2 id="add-cal-event-title" className="dw-display text-lg font-semibold text-[var(--dw-ink)]">
          Add financial event
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close modal"
          className="rounded-lg p-1.5 text-slate-500 hover:bg-black/5 dark:hover:bg-white/5"
        >
          ✕
        </button>
      </div>
      <form onSubmit={(e) => void handleSubmit(e)} className="flex min-h-0 flex-1 flex-col overflow-hidden">
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-4">
          {error ? (
            <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300">
              {error}
            </p>
          ) : null}

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Category
            </label>
            <select
              value={eventType}
              onChange={(e) => setEventType(e.target.value as CalendarEventType)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            >
              {MANUAL_EVENT_TYPES.map((t) => (
                <option key={t.value} value={t.value}>
                  {t.label}
                </option>
              ))}
            </select>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                Title *
              </label>
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
                placeholder="e.g. Health policy renewal"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                Institution / product
              </label>
              <input
                value={institution}
                onChange={(e) => setInstitution(e.target.value)}
                placeholder="e.g. HDFC ERGO, SBI FD"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                Date *
              </label>
              <input
                type="date"
                value={eventDate}
                onChange={(e) => setEventDate(e.target.value)}
                required
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                Amount (₹)
              </label>
              <input
                type="number"
                min="0"
                step="0.01"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                placeholder="Optional"
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm tabular-nums text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                Recurrence
              </label>
              <select
                value={frequency}
                onChange={(e) => setFrequency(e.target.value as CalendarFrequency)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              >
                <option value="once">One-time</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
                <option value="quarterly">Quarterly</option>
                <option value="yearly">Yearly</option>
              </select>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              In-app reminders (days before, comma-separated)
            </label>
            <input
              value={reminderDays}
              onChange={(e) => setReminderDays(e.target.value)}
              placeholder="e.g. 7, 3, 1"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Notes
            </label>
            <textarea
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder={
                eventType === "salary_income"
                  ? "Expected income only — confirm receipt when credited"
                  : eventType === "tax"
                    ? "Confirm official due date before filing"
                    : "Optional details"
              }
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
        </div>

        <div className="flex shrink-0 justify-end gap-2.5 border-t border-[var(--dw-border-color)] px-6 py-4">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-[var(--dw-accent)] px-5 py-2 text-sm font-semibold text-white hover:bg-[var(--dw-accent-hover)] disabled:opacity-60"
          >
            {saving ? "Saving…" : "Add event"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function CalendarSettingsModal({
  preferences,
  onClose,
  onSaved,
}: {
  preferences: CalendarPreferenceOut;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [bankingState, setBankingState] = useState(preferences.banking_state);
  const [cardDueDays, setCardDueDays] = useState(
    (preferences.reminder_defaults.card_due ?? [3, 1]).join(", "),
  );
  const [emiDays, setEmiDays] = useState(
    (preferences.reminder_defaults.emi ?? [3]).join(", "),
  );
  const [sipDays, setSipDays] = useState(
    (preferences.reminder_defaults.sip ?? [1]).join(", "),
  );
  const [insuranceDays, setInsuranceDays] = useState(
    (preferences.reminder_defaults.insurance ?? [7]).join(", "),
  );
  const [fdDays, setFdDays] = useState(
    (preferences.reminder_defaults.fd_maturity ?? [15]).join(", "),
  );
  const [saving, setSaving] = useState(false);

  function parseList(raw: string): number[] {
    return raw
      .split(",")
      .map((s) => Number(s.trim()))
      .filter((n) => Number.isInteger(n) && n >= 0 && n <= 60);
  }

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await updateCalendarPreferences({
        banking_state: bankingState,
        reminder_defaults: {
          card_due: parseList(cardDueDays),
          emi: parseList(emiDays),
          sip: parseList(sipDays),
          insurance: parseList(insuranceDays),
          fd_maturity: parseList(fdDays),
        },
      });
      onSaved();
      onClose();
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal open labelledBy="cal-settings-title" onClose={onClose} panelClassName="max-w-lg max-h-[90dvh]">
      <div className="flex shrink-0 items-center justify-between border-b border-[var(--dw-border-color)] px-6 py-4">
        <h2 id="cal-settings-title" className="dw-display text-lg font-semibold text-[var(--dw-ink)]">
          Calendar &amp; banking settings
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close modal"
          className="rounded-lg p-1.5 text-slate-500 hover:bg-black/5 dark:hover:bg-white/5"
        >
          ✕
        </button>
      </div>
      <form onSubmit={(e) => void handleSave(e)} className="flex min-h-0 flex-1 flex-col overflow-hidden">
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Banking state / Union Territory (RBI holidays)
            </label>
            <select
              value={bankingState}
              onChange={(e) => setBankingState(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            >
              {preferences.available_states.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
            <p className="mt-1 text-[11px] text-slate-500">
              1st, 3rd, and 5th Saturdays are working days unless a regional RBI holiday falls on that date. 2nd &amp; 4th Saturdays and Sundays are non-working.
            </p>
          </div>

          <div className="space-y-3 border-t border-[var(--dw-border-color)] pt-3">
            <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">
              In-app reminder defaults (days before due date)
            </p>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs text-slate-500">Credit card due</label>
                <input
                  value={cardDueDays}
                  onChange={(e) => setCardDueDays(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-500">Loan EMI</label>
                <input
                  value={emiDays}
                  onChange={(e) => setEmiDays(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-500">SIP installment</label>
                <input
                  value={sipDays}
                  onChange={(e) => setSipDays(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-500">Insurance renewal</label>
                <input
                  value={insuranceDays}
                  onChange={(e) => setInsuranceDays(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-500">FD maturity</label>
                <input
                  value={fdDays}
                  onChange={(e) => setFdDays(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
            </div>
            <p className="text-[11px] text-slate-500">
              Reminders appear in the top calendar badge and daily agenda inside D-worth. Browser/email push notifications are not active.
            </p>
          </div>
        </div>

        <div className="flex shrink-0 justify-end gap-2.5 border-t border-[var(--dw-border-color)] px-6 py-4">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-[var(--dw-accent)] px-5 py-2 text-sm font-semibold text-white hover:bg-[var(--dw-accent-hover)] disabled:opacity-60"
          >
            {saving ? "Saving…" : "Save preferences"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
