"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { CalendarDayPanel } from "@/components/calendar/CalendarDayPanel";
import { CATEGORY_META, CategoryIcon, STATUS_META } from "@/components/calendar/CalendarIcons";
import {
  AddCalendarEventModal,
  CalendarSettingsModal,
} from "@/components/calendar/CalendarModals";
import { ErrorState, Skeleton } from "@/components/ui/States";
import { TiltSurface } from "@/components/ui/TiltSurface";
import { VaultSlab3D } from "@/components/ui/VaultSlab3D";
import { getCalendarPreferences, getCalendarView } from "@/lib/api";
import { formatInrAmount } from "@/lib/cardImages";
import type {
  BankDayStatusOut,
  CalendarEventOut,
  CalendarEventStatus,
  CalendarEventType,
  CalendarPreferenceOut,
  CalendarResponseOut,
} from "@/lib/types";

type ViewMode = "month" | "week" | "agenda" | "year";

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const MONTH_NAMES = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

function toIso(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function getDateWindow(cursor: Date, viewMode: ViewMode): { start: string; end: string } {
  const y = cursor.getFullYear();
  const m = cursor.getMonth();
  if (viewMode === "year") {
    return { start: `${y}-01-01`, end: `${y}-12-31` };
  }
  if (viewMode === "week") {
    const dow = (cursor.getDay() + 6) % 7; // Mon=0..Sun=6
    const start = new Date(y, m, cursor.getDate() - dow);
    const end = new Date(start.getFullYear(), start.getMonth(), start.getDate() + 6);
    return { start: toIso(start), end: toIso(end) };
  }
  if (viewMode === "agenda") {
    const start = new Date(y, m, 1);
    const end = new Date(y, m + 1, 0);
    return { start: toIso(start), end: toIso(end) };
  }
  // Month grid (padded to full Mon..Sun weeks)
  const first = new Date(y, m, 1);
  const startOffset = (first.getDay() + 6) % 7;
  const gridStart = new Date(y, m, 1 - startOffset);
  const gridEnd = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + 41);
  return { start: toIso(gridStart), end: toIso(gridEnd) };
}

export default function FinancialCalendarPage() {
  const today = useMemo(() => new Date(), []);
  const todayIso = useMemo(() => toIso(today), [today]);

  const [cursor, setCursor] = useState<Date>(() => new Date());
  const [selectedDate, setSelectedDate] = useState<string>(todayIso);
  const [viewMode, setViewMode] = useState<ViewMode>("month");
  const [horizonDays, setHorizonDays] = useState<7 | 15 | 30>(30);

  // Filters
  const [search, setSearch] = useState("");
  const [selectedTypes, setSelectedTypes] = useState<CalendarEventType[]>([]);
  const [selectedStatus, setSelectedStatus] = useState<CalendarEventStatus | "">("");
  const [minAmount, setMinAmount] = useState("");
  const [maxAmount, setMaxAmount] = useState("");

  // Data
  const [data, setData] = useState<CalendarResponseOut | null>(null);
  const [prefs, setPrefs] = useState<CalendarPreferenceOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Modals
  const [addOpen, setAddOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);

  const windowRange = useMemo(() => getDateWindow(cursor, viewMode), [cursor, viewMode]);

  const loadCalendar = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [cal, pref] = await Promise.all([
        getCalendarView({
          start_date: windowRange.start,
          end_date: windowRange.end,
          horizon_days: horizonDays,
          event_types: selectedTypes.length > 0 ? selectedTypes : undefined,
          statuses: selectedStatus ? [selectedStatus] : undefined,
          search: search.trim() || undefined,
          min_amount: minAmount.trim() || undefined,
          max_amount: maxAmount.trim() || undefined,
        }),
        getCalendarPreferences(),
      ]);
      setData(cal);
      setPrefs(pref);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load Financial Command Calendar.");
    } finally {
      setLoading(false);
    }
  }, [windowRange, horizonDays, selectedTypes, selectedStatus, search, minAmount, maxAmount]);

  useEffect(() => {
    void loadCalendar();
  }, [loadCalendar]);

  const eventsByDate = useMemo(() => {
    const map: Record<string, CalendarEventOut[]> = {};
    for (const ev of data?.events ?? []) {
      (map[ev.event_date] ??= []).push(ev);
    }
    return map;
  }, [data]);

  const bankDaysByDate = useMemo(() => {
    const map: Record<string, BankDayStatusOut> = {};
    for (const bd of data?.bank_days ?? []) {
      map[bd.date] = bd;
    }
    return map;
  }, [data]);

  const calendarCells = useMemo(() => {
    const cells: Date[] = [];
    const s = new Date(`${windowRange.start}T00:00:00`);
    const e = new Date(`${windowRange.end}T00:00:00`);
    for (let cur = new Date(s); cur <= e; cur.setDate(cur.getDate() + 1)) {
      cells.push(new Date(cur));
    }
    return cells;
  }, [windowRange]);

  function stepPeriod(delta: number) {
    setCursor((prev) => {
      if (viewMode === "year") return new Date(prev.getFullYear() + delta, 0, 1);
      if (viewMode === "week") return new Date(prev.getFullYear(), prev.getMonth(), prev.getDate() + delta * 7);
      return new Date(prev.getFullYear(), prev.getMonth() + delta, 1);
    });
  }

  function jumpToday() {
    const now = new Date();
    setCursor(now);
    setSelectedDate(toIso(now));
  }

  function toggleType(t: CalendarEventType) {
    setSelectedTypes((prev) =>
      prev.includes(t) ? prev.filter((x) => x !== t) : [...prev, t],
    );
  }

  const hasFilters = Boolean(search || selectedTypes.length > 0 || selectedStatus || minAmount || maxAmount);
  const summary = data?.summary;
  const selectedEvents = eventsByDate[selectedDate] ?? [];
  const selectedBank = bankDaysByDate[selectedDate] ?? null;

  return (
    <div className="space-y-6">
      {/* Command Header */}
      <header className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <h1 className="dw-display text-2xl font-semibold tracking-tight text-[var(--dw-ink)] sm:text-3xl">
            Financial Command Calendar
          </h1>
          <p className="mt-1 text-sm text-[var(--dw-muted)]">
            SIPs, loan EMIs, credit card cycles, maturities, and {data?.banking_state ?? "India"} banking holidays in one timeline.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={jumpToday}
            className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface)] px-3.5 py-2 text-xs font-medium text-[var(--dw-ink)] hover:bg-black/5 dark:hover:bg-white/5"
          >
            Today
          </button>
          <button
            type="button"
            onClick={() => setSettingsOpen(true)}
            className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface)] px-3.5 py-2 text-xs font-medium text-[var(--dw-ink)] hover:bg-black/5 dark:hover:bg-white/5"
          >
            Settings ({data?.banking_state ?? "Tamil Nadu"})
          </button>
          <button
            type="button"
            onClick={() => setAddOpen(true)}
            className="rounded-lg bg-[var(--dw-accent)] px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-[var(--dw-accent-hover)]"
          >
            Add event
          </button>
        </div>
      </header>

      {/* 3D Financial Overview Slab */}
      <VaultSlab3D
        intensity={3.5}
        className="rounded-2xl border border-[#2A2E31] bg-[#111416] p-5 text-[#EDEBE4] shadow-[0_20px_48px_-20px_rgba(0,0,0,0.75)] sm:p-6"
      >
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 pb-3.5">
          <p className="text-xs font-medium text-[#D4AC54]">
            Upcoming payment intelligence
          </p>
          <div className="flex gap-1 rounded-lg border border-white/15 p-0.5">
            {([7, 15, 30] as const).map((days) => (
              <button
                key={days}
                type="button"
                onClick={() => setHorizonDays(days)}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                  horizonDays === days
                    ? "bg-[var(--dw-accent)] text-white"
                    : "text-[#939A95] hover:text-white"
                }`}
              >
                Next {days}d
              </button>
            ))}
          </div>
        </div>

        <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
          <div>
            <dt className="text-xs text-[#939A95]">Upcoming items</dt>
            <dd className="mt-1 text-xl font-semibold tabular-nums text-white">
              {summary ? summary.upcoming_payments_count : <Skeleton className="h-6 w-10 bg-white/10" />}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-[#939A95]">Total outflow</dt>
            <dd className="mt-1 text-xl font-semibold tabular-nums text-white">
              {summary ? formatInrAmount(summary.total_upcoming_outflow) : "—"}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-[#939A95]">SIP investments</dt>
            <dd className="mt-1 text-xl font-semibold tabular-nums text-[#4CD4A4]">
              {summary ? formatInrAmount(summary.upcoming_sip_investments) : "—"}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-[#939A95]">Loan EMIs</dt>
            <dd className="mt-1 text-xl font-semibold tabular-nums text-white">
              {summary ? formatInrAmount(summary.upcoming_emis) : "—"}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-[#939A95]">Card bills due</dt>
            <dd className="mt-1 text-xl font-semibold tabular-nums text-[#D4AC54]">
              {summary ? formatInrAmount(summary.credit_card_bills_due) : "—"}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-[#939A95]">Expected income</dt>
            <dd className="mt-1 text-xl font-semibold tabular-nums text-emerald-300">
              {summary ? formatInrAmount(summary.upcoming_income) : "—"}
            </dd>
          </div>
        </dl>
      </VaultSlab3D>

      {/* Deterministic Smart Insights */}
      {data && data.insights.length > 0 ? (
        <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          {data.insights.map((ins) => (
            <TiltSurface
              key={ins.id}
              intensity={2.5}
              className={`rounded-xl border px-4 py-3 text-xs leading-relaxed ${
                ins.tone === "alert"
                  ? "border-red-300 bg-red-50/90 text-red-900 dark:border-red-900/70 dark:bg-red-950/40 dark:text-red-200"
                  : ins.tone === "warning"
                    ? "border-amber-300 bg-amber-50/90 text-amber-900 dark:border-amber-900/70 dark:bg-amber-950/40 dark:text-amber-200"
                    : "border-[var(--dw-border-color)] bg-[var(--dw-surface)] text-[var(--dw-ink)]"
              }`}
            >
              {ins.message}
            </TiltSurface>
          ))}
        </div>
      ) : null}

      {/* Controls & Filters */}
      <div className="space-y-3 rounded-2xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => stepPeriod(-1)}
              aria-label="Previous period"
              className="rounded-lg border border-[var(--dw-border-color)] px-2.5 py-1.5 text-sm hover:bg-black/5 dark:hover:bg-white/5"
            >
              ‹
            </button>
            <h2 className="dw-display min-w-44 text-center text-lg font-semibold text-[var(--dw-ink)]">
              {viewMode === "year"
                ? cursor.getFullYear()
                : `${MONTH_NAMES[cursor.getMonth()]} ${cursor.getFullYear()}`}
            </h2>
            <button
              type="button"
              onClick={() => stepPeriod(1)}
              aria-label="Next period"
              className="rounded-lg border border-[var(--dw-border-color)] px-2.5 py-1.5 text-sm hover:bg-black/5 dark:hover:bg-white/5"
            >
              ›
            </button>
          </div>

          <div className="flex gap-1 rounded-lg border border-[var(--dw-border-color)] p-0.5">
            {(["month", "week", "agenda", "year"] as const).map((vm) => (
              <button
                key={vm}
                type="button"
                onClick={() => setViewMode(vm)}
                className={`rounded-md px-3 py-1 text-xs font-medium capitalize transition-colors ${
                  viewMode === vm
                    ? "bg-[var(--dw-accent)] text-white"
                    : "text-[var(--dw-muted)] hover:text-[var(--dw-ink)]"
                }`}
              >
                {vm}
              </button>
            ))}
          </div>
        </div>

        <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search events or institution"
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 lg:col-span-2"
          />
          <select
            value={selectedStatus}
            onChange={(e) => setSelectedStatus(e.target.value as CalendarEventStatus | "")}
            aria-label="Filter by status"
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
          >
            <option value="">All statuses</option>
            {Object.entries(STATUS_META).map(([k, v]) => (
              <option key={k} value={k}>
                {v.label}
              </option>
            ))}
          </select>
          <input
            type="number"
            min="0"
            value={minAmount}
            onChange={(e) => setMinAmount(e.target.value)}
            placeholder="Min ₹"
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
          />
          <input
            type="number"
            min="0"
            value={maxAmount}
            onChange={(e) => setMaxAmount(e.target.value)}
            placeholder="Max ₹"
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
          />
        </div>

        {/* Category Filter Pills & Legend */}
        <div className="flex flex-wrap items-center gap-1.5">
          {(Object.keys(CATEGORY_META) as CalendarEventType[]).map((t) => {
            const active = selectedTypes.includes(t);
            const meta = CATEGORY_META[t];
            return (
              <button
                key={t}
                type="button"
                onClick={() => toggleType(t)}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                  active
                    ? "border-[var(--dw-accent)] bg-[var(--dw-accent-soft)] text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
                    : "border-[var(--dw-border-color)] text-[var(--dw-muted)] hover:text-[var(--dw-ink)]"
                }`}
              >
                <span className={`h-2 w-2 rounded-full ${meta.dot}`} />
                {meta.label}
              </button>
            );
          })}
          {hasFilters ? (
            <button
              type="button"
              onClick={() => {
                setSearch("");
                setSelectedTypes([]);
                setSelectedStatus("");
                setMinAmount("");
                setMaxAmount("");
              }}
              className="ml-auto text-xs font-medium text-[var(--dw-accent)] hover:underline dark:text-[var(--dw-accent-ink)]"
            >
              Clear filters
            </button>
          ) : null}
        </div>
      </div>

      {error ? (
        <ErrorState
          title="Calendar unavailable"
          message={error}
          onRetry={() => void loadCalendar()}
        />
      ) : null}

      {/* Main Split: 3D Calendar Stage (left 8 cols) + Date Intelligence Side Panel (right 4 cols) */}
      <div className="grid gap-6 xl:grid-cols-12">
        <div className="min-w-0 xl:col-span-8">
          {viewMode === "month" || viewMode === "week" ? (
            <div className="dw-perspective min-w-0 overflow-hidden rounded-2xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] shadow-sm">
              <div className="grid grid-cols-[repeat(7,minmax(0,1fr))] border-b border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] text-center text-[11px] font-medium text-[var(--dw-muted)] sm:text-xs">
                {WEEKDAYS.map((w) => (
                  <div key={w} className="py-2 sm:py-2.5">
                    {w}
                  </div>
                ))}
              </div>

              {loading && !data ? (
                <div className="grid grid-cols-7 gap-2 p-4">
                  {Array.from({ length: 14 }).map((_, i) => (
                    <Skeleton key={i} className="h-20 rounded-lg" />
                  ))}
                </div>
              ) : (
                <div className="grid grid-cols-[repeat(7,minmax(0,1fr))] divide-x divide-y divide-[var(--dw-border-color)]">
                  {calendarCells.map((cellDate) => {
                    const iso = toIso(cellDate);
                    const inMonth = cellDate.getMonth() === cursor.getMonth();
                    const isToday = iso === todayIso;
                    const isSelected = iso === selectedDate;
                    const dayEvents = eventsByDate[iso] ?? [];
                    const bank = bankDaysByDate[iso];
                    const isBankHoliday = bank && !bank.is_bank_working && bank.kind !== "sunday";

                    return (
                      <button
                        key={iso}
                        type="button"
                        onClick={() => setSelectedDate(iso)}
                        className={`dw-vault-slab group relative flex min-h-14 min-w-0 flex-col justify-between p-1 text-left transition-all sm:min-h-24 sm:p-2 ${
                          isSelected
                            ? "z-10 bg-[var(--dw-accent-soft)] ring-2 ring-inset ring-[var(--dw-accent)] shadow-md"
                            : inMonth || viewMode === "week"
                              ? "bg-[var(--dw-surface)] hover:bg-black/3 dark:hover:bg-white/3"
                              : "bg-[var(--dw-surface-subtle)]/50 text-[var(--dw-muted)]"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-1">
                          <span
                            className={`inline-flex h-6 w-6 items-center justify-center rounded-full text-xs font-semibold tabular-nums ${
                              isToday
                                ? "bg-[var(--dw-accent)] text-white"
                                : isSelected
                                  ? "text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
                                  : "text-[var(--dw-ink)]"
                            }`}
                          >
                            {cellDate.getDate()}
                          </span>
                          {isBankHoliday ? (
                            <span
                              title={bank.label}
                              className="h-2 w-2 rounded-full bg-amber-500"
                              aria-label={bank.label}
                            />
                          ) : null}
                        </div>

                        {/* Event dot indicators + compact preview */}
                        <div className="mt-1 space-y-1">
                          {dayEvents.slice(0, 2).map((ev) => (
                            <div
                              key={ev.occurrence_key}
                              className="hidden items-center gap-1 truncate rounded px-1 py-0.5 text-[10px] font-medium sm:flex bg-[var(--dw-surface-subtle)] text-[var(--dw-ink)]"
                            >
                              <span
                                className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                                  CATEGORY_META[ev.event_type].dot
                                }`}
                              />
                              <span className="truncate">{ev.title}</span>
                            </div>
                          ))}
                          {dayEvents.length > 0 ? (
                            <div className="flex items-center gap-1 sm:hidden">
                              {dayEvents.slice(0, 4).map((ev) => (
                                <span
                                  key={ev.occurrence_key}
                                  className={`h-1.5 w-1.5 rounded-full ${
                                    CATEGORY_META[ev.event_type].dot
                                  }`}
                                />
                              ))}
                            </div>
                          ) : null}
                          {dayEvents.length > 2 ? (
                            <p className="hidden text-[10px] text-[var(--dw-muted)] sm:block">
                              +{dayEvents.length - 2} more
                            </p>
                          ) : null}
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          ) : viewMode === "agenda" ? (
            <div className="space-y-3 rounded-2xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
              {(data?.events ?? []).length === 0 ? (
                <p className="py-8 text-center text-sm text-[var(--dw-muted)]">
                  No financial events match your filters in {MONTH_NAMES[cursor.getMonth()]}.
                </p>
              ) : (
                (data?.events ?? []).map((ev) => (
                  <button
                    key={ev.occurrence_key}
                    type="button"
                    onClick={() => setSelectedDate(ev.event_date)}
                    className={`flex w-full items-center justify-between gap-3 rounded-xl border p-3.5 text-left transition-colors ${
                      ev.event_date === selectedDate
                        ? "border-[var(--dw-accent)] bg-[var(--dw-accent-soft)]"
                        : "border-[var(--dw-border-color)] hover:bg-black/3 dark:hover:bg-white/3"
                    }`}
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${CATEGORY_META[ev.event_type].badge}`}>
                        <CategoryIcon type={ev.event_type} className="h-4 w-4" />
                      </span>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-[var(--dw-ink)]">
                          {ev.title}
                        </p>
                        <p className="text-xs text-[var(--dw-muted)]">
                          {ev.event_date} · {CATEGORY_META[ev.event_type].label}
                          {ev.institution ? ` · ${ev.institution}` : ""}
                        </p>
                      </div>
                    </div>
                    <div className="shrink-0 text-right">
                      {ev.amount !== null ? (
                        <p className="text-sm font-semibold tabular-nums text-[var(--dw-ink)]">
                          {formatInrAmount(ev.amount)}
                        </p>
                      ) : null}
                      <span className={`mt-0.5 inline-block rounded px-1.5 py-0.5 text-[10px] font-medium ${STATUS_META[ev.status].className}`}>
                        {STATUS_META[ev.status].label}
                      </span>
                    </div>
                  </button>
                ))
              )}
            </div>
          ) : (
            /* Year Overview Grid */
            <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-4">
              {MONTH_NAMES.map((mName, mIdx) => {
                const count = (data?.events ?? []).filter(
                  (e) => new Date(`${e.event_date}T00:00:00`).getMonth() === mIdx,
                ).length;
                return (
                  <TiltSurface key={mName} intensity={4}>
                    <button
                      type="button"
                      onClick={() => {
                        setCursor(new Date(cursor.getFullYear(), mIdx, 1));
                        setViewMode("month");
                      }}
                      className="w-full rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4 text-left transition-shadow hover:shadow-md"
                    >
                      <p className="dw-display text-base font-semibold text-[var(--dw-ink)]">
                        {mName}
                      </p>
                      <p className="mt-1 text-xs tabular-nums text-[var(--dw-muted)]">
                        {count} scheduled {count === 1 ? "event" : "events"}
                      </p>
                    </button>
                  </TiltSurface>
                );
              })}
            </div>
          )}
        </div>

        <div className="min-w-0 xl:col-span-4">
          <CalendarDayPanel
            selectedDate={selectedDate}
            events={selectedEvents}
            bankStatus={selectedBank}
            bankingState={data?.banking_state ?? "Tamil Nadu"}
            onAddEventForDate={(d) => {
              setSelectedDate(d);
              setAddOpen(true);
            }}
            onMutated={() => void loadCalendar()}
          />
        </div>
      </div>

      {addOpen ? (
        <AddCalendarEventModal
          defaultDate={selectedDate}
          onClose={() => setAddOpen(false)}
          onSaved={() => void loadCalendar()}
        />
      ) : null}

      {settingsOpen && prefs ? (
        <CalendarSettingsModal
          preferences={prefs}
          onClose={() => setSettingsOpen(false)}
          onSaved={() => void loadCalendar()}
        />
      ) : null}
    </div>
  );
}
