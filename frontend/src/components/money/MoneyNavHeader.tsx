"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import type { MMPeriodInfo } from "@/lib/types";

const TABS = [
  { href: "/dashboard/money", label: "Overview" },
  { href: "/dashboard/money/expenses", label: "Expenses" },
  { href: "/dashboard/money/transactions", label: "Transactions" },
  { href: "/dashboard/money/income", label: "Income" },
  { href: "/dashboard/money/budget", label: "Budget & Plan" },
  { href: "/dashboard/money/goals", label: "Goals" },
  { href: "/dashboard/money/companion", label: "Companion" },
  { href: "/dashboard/money/reports", label: "Reports" },
];

export function shiftPeriodKey(periodKey: string, deltaMonths: number): string {
  const [yStr, mStr] = periodKey.split("-");
  const date = new Date(Date.UTC(Number(yStr), Number(mStr) - 1 + deltaMonths, 1));
  return `${date.getUTCFullYear()}-${String(date.getUTCMonth() + 1).padStart(2, "0")}`;
}

export function MoneyNavHeader({
  title,
  subtitle,
  period,
  onPeriodChange,
  onQuickExpense,
  onAddTransaction,
  onSync,
  syncing = false,
  onOpenSettings,
}: {
  title: string;
  subtitle?: string;
  period?: MMPeriodInfo;
  onPeriodChange?: (nextKey: string) => void;
  onQuickExpense: () => void;
  onAddTransaction: () => void;
  onSync?: () => void;
  syncing?: boolean;
  onOpenSettings?: () => void;
}) {
  const pathname = usePathname();

  return (
    <div className="mb-6 space-y-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <h1 className="dw-display text-3xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">
            {title}
          </h1>
          {subtitle ? (
            <p className="mt-1 text-sm text-[var(--dw-muted)]">{subtitle}</p>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {period && onPeriodChange ? (
            <div className="inline-flex items-center rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface)]">
              <button
                type="button"
                aria-label="Previous period"
                onClick={() => onPeriodChange(shiftPeriodKey(period.period_key, -1))}
                className="px-2.5 py-2 text-sm text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)] hover:text-[var(--dw-ink)]"
              >
                ‹
              </button>
              <span className="min-w-[130px] px-2 text-center text-xs font-medium tabular-nums text-[var(--dw-ink)]">
                {period.label}
              </span>
              <button
                type="button"
                aria-label="Next period"
                onClick={() => onPeriodChange(shiftPeriodKey(period.period_key, 1))}
                className="px-2.5 py-2 text-sm text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)] hover:text-[var(--dw-ink)]"
              >
                ›
              </button>
            </div>
          ) : null}

          {onSync ? (
            <button
              type="button"
              onClick={onSync}
              disabled={syncing}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface)] px-3 text-xs font-medium text-[var(--dw-ink)] hover:bg-[var(--dw-surface-subtle)] disabled:opacity-60"
            >
              <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`}>
                <path d="M15.5 8A5.5 5.5 0 0 0 6 5.5L4.5 7M4.5 12A5.5 5.5 0 0 0 14 14.5l1.5-1.5" />
                <path d="M4.5 3.5V7H8M15.5 16.5V13H12" />
              </svg>
              {syncing ? "Syncing…" : "Sync"}
            </button>
          ) : null}

          {onOpenSettings ? (
            <button
              type="button"
              onClick={onOpenSettings}
              aria-label="Money Manager settings"
              className="inline-flex min-h-9 items-center rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface)] px-2.5 text-xs font-medium text-[var(--dw-ink)] hover:bg-[var(--dw-surface-subtle)]"
            >
              <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4">
                <circle cx="10" cy="10" r="3" />
                <path d="M10 3v2M10 15v2M3 10h2M15 10h2M5 5l1.5 1.5M13.5 13.5 15 15M15 5l-1.5 1.5M6.5 13.5 5 15" />
              </svg>
            </button>
          ) : null}

          <button
            type="button"
            onClick={onAddTransaction}
            className="inline-flex min-h-9 items-center rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface)] px-3 text-xs font-medium text-[var(--dw-ink)] hover:bg-[var(--dw-surface-subtle)]"
          >
            + Transaction
          </button>

          <button
            type="button"
            onClick={onQuickExpense}
            className="inline-flex min-h-9 items-center gap-1 rounded-lg bg-[var(--dw-accent)] px-3.5 text-xs font-semibold text-white shadow-sm hover:bg-[var(--dw-accent-hover)]"
          >
            + Add expense
          </button>
        </div>
      </div>

      {/* Sub-navigation tabs */}
      <nav
        aria-label="Money Manager sections"
        className="flex gap-1 overflow-x-auto rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-1"
      >
        {TABS.map((tab) => {
          const active =
            tab.href === "/dashboard/money"
              ? pathname === "/dashboard/money"
              : pathname.startsWith(tab.href);
          return (
            <Link
              key={tab.href}
              href={tab.href}
              aria-current={active ? "page" : undefined}
              className={`shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                active
                  ? "bg-[var(--dw-accent-soft)] text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
                  : "text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)] hover:text-[var(--dw-ink)]"
              }`}
            >
              {tab.label}
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
