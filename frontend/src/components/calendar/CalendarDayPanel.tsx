"use client";

import Link from "next/link";
import { useState } from "react";

import { CATEGORY_META, CategoryIcon, STATUS_META } from "@/components/calendar/CalendarIcons";
import { deleteCalendarEvent, updateOccurrenceStatus } from "@/lib/api";
import { formatInrAmount } from "@/lib/cardImages";
import type { BankDayStatusOut, CalendarEventOut } from "@/lib/types";

export function CalendarDayPanel({
  selectedDate,
  events,
  bankStatus,
  bankingState,
  onAddEventForDate,
  onMutated,
}: {
  selectedDate: string;
  events: CalendarEventOut[];
  bankStatus: BankDayStatusOut | null;
  bankingState: string;
  onAddEventForDate: (dateStr: string) => void;
  onMutated: () => void;
}) {
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [expandedKey, setExpandedKey] = useState<string | null>(null);

  const dayOutflow = events
    .filter((e) => !e.is_income && e.event_type !== "card_statement" && e.status !== "cancelled" && e.status !== "skipped")
    .reduce((sum, e) => sum + Number(e.amount ?? 0), 0);

  const dayInflow = events
    .filter((e) => e.is_income && e.status !== "cancelled" && e.status !== "skipped")
    .reduce((sum, e) => sum + Number(e.amount ?? 0), 0);

  async function handleStatus(
    ev: CalendarEventOut,
    nextStatus: "paid" | "skipped" | "cancelled" | "upcoming",
  ) {
    setBusyKey(ev.occurrence_key);
    try {
      await updateOccurrenceStatus({
        source_type: ev.source_type,
        source_record_id: ev.source_record_id,
        event_type: ev.event_type,
        title: ev.title,
        institution: ev.institution,
        event_date: ev.event_date,
        amount: ev.amount,
        currency: ev.currency,
        is_income: ev.is_income,
        status: nextStatus,
        notes: ev.notes,
      });
      onMutated();
    } finally {
      setBusyKey(null);
    }
  }

  async function handleDeleteManual(ev: CalendarEventOut) {
    if (!ev.stored_event_id) return;
    if (!window.confirm(`Delete "${ev.title}"?`)) return;
    setBusyKey(ev.occurrence_key);
    try {
      await deleteCalendarEvent(ev.stored_event_id);
      onMutated();
    } finally {
      setBusyKey(null);
    }
  }

  const formattedDate = new Date(`${selectedDate}T00:00:00`).toLocaleDateString("en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  });

  return (
    <aside
      aria-label="Selected date details"
      className="flex flex-col rounded-2xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 shadow-sm"
    >
      <div className="flex items-start justify-between gap-3 border-b border-[var(--dw-border-color)] pb-4">
        <div>
          <h2 className="dw-display text-lg font-semibold text-[var(--dw-ink)]">
            {formattedDate}
          </h2>
          {bankStatus ? (
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs">
              <span
                className={`rounded-md px-2 py-0.5 font-medium ${
                  bankStatus.is_bank_working
                    ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                    : "bg-amber-50 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                }`}
              >
                {bankStatus.label}
              </span>
              <span className="rounded-md bg-slate-100 px-2 py-0.5 text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                {bankStatus.is_trading_day ? "Markets open" : "Markets closed"}
              </span>
            </div>
          ) : null}
          {bankStatus && (bankStatus.holiday_names.length > 0 || bankStatus.trading_holiday_names.length > 0) ? (
            <p className="mt-1 text-[11px] text-[var(--dw-muted)]">
              {[...bankStatus.holiday_names, ...bankStatus.trading_holiday_names].join(", ")} ({bankingState})
            </p>
          ) : null}
        </div>
        <button
          type="button"
          onClick={() => onAddEventForDate(selectedDate)}
          className="shrink-0 rounded-lg bg-[var(--dw-accent)] px-3 py-1.5 text-xs font-medium text-white hover:bg-[var(--dw-accent-hover)]"
        >
          Add event
        </button>
      </div>

      {/* Day totals */}
      <dl className="mt-4 grid grid-cols-2 gap-3 rounded-xl bg-[var(--dw-surface-subtle)] p-3 text-xs">
        <div>
          <dt className="text-[var(--dw-muted)]">Scheduled outflow</dt>
          <dd className="mt-0.5 text-base font-semibold tabular-nums text-[var(--dw-ink)]">
            {formatInrAmount(dayOutflow)}
          </dd>
        </div>
        <div>
          <dt className="text-[var(--dw-muted)]">Expected inflow</dt>
          <dd className="mt-0.5 text-base font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
            {formatInrAmount(dayInflow)}
          </dd>
        </div>
      </dl>

      {/* Event list */}
      <div className="mt-4 flex-1 space-y-3">
        {events.length === 0 ? (
          <p className="rounded-xl border border-dashed border-[var(--dw-border-color)] px-4 py-6 text-center text-xs text-[var(--dw-muted)]">
            No financial events scheduled on this date.
          </p>
        ) : (
          events.map((ev) => {
            const cat = CATEGORY_META[ev.event_type];
            const st = STATUS_META[ev.status];
            const expanded = expandedKey === ev.occurrence_key;
            const isBusy = busyKey === ev.occurrence_key;

            return (
              <article
                key={ev.occurrence_key}
                className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-3.5 transition-shadow hover:shadow-md"
              >
                <div className="flex items-start justify-between gap-2.5">
                  <div className="flex items-start gap-2.5 min-w-0">
                    <span className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${cat.badge}`}>
                      <CategoryIcon type={ev.event_type} className="h-4 w-4" />
                    </span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${st.className}`}>
                          {st.label}
                        </span>
                        <span className="text-[11px] text-[var(--dw-muted)]">
                          {cat.label}
                        </span>
                      </div>
                      <h3 className="mt-1 truncate text-sm font-semibold text-[var(--dw-ink)]">
                        {ev.title}
                      </h3>
                      {ev.institution ? (
                        <p className="truncate text-xs text-[var(--dw-muted)]">
                          {ev.institution}
                        </p>
                      ) : null}
                    </div>
                  </div>
                  {ev.amount !== null ? (
                    <span
                      className={`shrink-0 text-sm font-semibold tabular-nums ${
                        ev.is_income
                          ? "text-emerald-700 dark:text-emerald-400"
                          : "text-[var(--dw-ink)]"
                      }`}
                    >
                      {ev.is_income ? "+" : ""}
                      {formatInrAmount(ev.amount)}
                    </span>
                  ) : null}
                </div>

                {expanded ? (
                  <div className="mt-3 space-y-1.5 border-t border-[var(--dw-border-color)] pt-2.5 text-xs text-[var(--dw-muted)]">
                    {ev.is_income ? (
                      <p className="text-amber-700 dark:text-amber-300">
                        Expected income — confirm when credited to your account.
                      </p>
                    ) : null}
                    {ev.frequency ? <p>Schedule: {ev.frequency}</p> : null}
                    {ev.reminder_days_before.length > 0 ? (
                      <p>
                        Reminders: {ev.reminder_days_before.map((d) => `${d}d`).join(", ")} before
                      </p>
                    ) : null}
                    {ev.metadata.last_four ? <p>Card ending •••• {String(ev.metadata.last_four)}</p> : null}
                    {ev.metadata.remaining_months ? (
                      <p>Remaining tenure: {String(ev.metadata.remaining_months)} months</p>
                    ) : null}
                    {ev.notes ? <p>{ev.notes}</p> : null}
                  </div>
                ) : null}

                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--dw-border-color)] pt-2.5 text-xs">
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedKey(expanded ? null : ev.occurrence_key)
                    }
                    className="font-medium text-[var(--dw-accent)] hover:underline dark:text-[var(--dw-accent-ink)]"
                  >
                    {expanded ? "Less" : "Details"}
                  </button>

                  <div className="flex flex-wrap items-center gap-2">
                    {ev.source_route ? (
                      <Link
                        href={ev.source_route}
                        className="rounded border border-[var(--dw-border-color)] px-2 py-0.5 text-[11px] font-medium text-[var(--dw-ink)] hover:bg-black/5 dark:hover:bg-white/5"
                      >
                        Source record
                      </Link>
                    ) : null}

                    {ev.event_type !== "card_statement" ? (
                      ev.status === "paid" ? (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => void handleStatus(ev, "upcoming")}
                          className="rounded border border-[var(--dw-border-color)] px-2 py-0.5 text-[11px] font-medium text-[var(--dw-muted)] hover:text-[var(--dw-ink)]"
                        >
                          Reopen
                        </button>
                      ) : (
                        <>
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => void handleStatus(ev, "paid")}
                            className="rounded bg-emerald-600 px-2 py-0.5 text-[11px] font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
                          >
                            Mark paid
                          </button>
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => void handleStatus(ev, "skipped")}
                            className="rounded border border-[var(--dw-border-color)] px-2 py-0.5 text-[11px] font-medium text-[var(--dw-muted)] hover:text-[var(--dw-ink)]"
                          >
                            Skip
                          </button>
                        </>
                      )
                    ) : null}

                    {!ev.is_auto_generated && ev.stored_event_id ? (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleDeleteManual(ev)}
                        className="text-[11px] font-medium text-red-600 hover:underline dark:text-red-400"
                      >
                        Delete
                      </button>
                    ) : null}
                  </div>
                </div>
              </article>
            );
          })
        )}
      </div>
    </aside>
  );
}
