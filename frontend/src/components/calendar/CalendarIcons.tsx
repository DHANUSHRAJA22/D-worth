"use client";

import type { CalendarEventStatus, CalendarEventType } from "@/lib/types";

export const CATEGORY_META: Record<
  CalendarEventType,
  { label: string; dot: string; badge: string }
> = {
  sip: {
    label: "Mutual fund SIP",
    dot: "bg-emerald-500",
    badge: "bg-emerald-50 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300",
  },
  emi: {
    label: "Loan EMI",
    dot: "bg-rose-500",
    badge: "bg-rose-50 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300",
  },
  card_due: {
    label: "Card bill due",
    dot: "bg-amber-500",
    badge: "bg-amber-50 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300",
  },
  card_statement: {
    label: "Card statement",
    dot: "bg-sky-500",
    badge: "bg-sky-50 text-sky-800 dark:bg-sky-950/70 dark:text-sky-300",
  },
  fd_maturity: {
    label: "FD maturity",
    dot: "bg-teal-500",
    badge: "bg-teal-50 text-teal-800 dark:bg-teal-950/70 dark:text-teal-300",
  },
  rd_installment: {
    label: "RD installment",
    dot: "bg-cyan-500",
    badge: "bg-cyan-50 text-cyan-800 dark:bg-cyan-950/70 dark:text-cyan-300",
  },
  salary_income: {
    label: "Salary / income",
    dot: "bg-lime-500",
    badge: "bg-lime-50 text-lime-800 dark:bg-lime-950/70 dark:text-lime-300",
  },
  insurance: {
    label: "Insurance",
    dot: "bg-violet-500",
    badge: "bg-violet-50 text-violet-800 dark:bg-violet-950/70 dark:text-violet-300",
  },
  tax: {
    label: "Tax & govt",
    dot: "bg-orange-500",
    badge: "bg-orange-50 text-orange-800 dark:bg-orange-950/70 dark:text-orange-300",
  },
  custom: {
    label: "Custom commitment",
    dot: "bg-slate-400",
    badge: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
  },
};

export const STATUS_META: Record<
  CalendarEventStatus,
  { label: string; className: string }
> = {
  upcoming: {
    label: "Upcoming",
    className: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
  },
  due_today: {
    label: "Due today",
    className: "bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-300",
  },
  due_soon: {
    label: "Due soon",
    className: "bg-amber-50 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300",
  },
  overdue: {
    label: "Overdue",
    className: "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300",
  },
  paid: {
    label: "Completed",
    className: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300",
  },
  skipped: {
    label: "Skipped",
    className: "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400",
  },
  cancelled: {
    label: "Cancelled",
    className: "bg-slate-200 text-slate-500 dark:bg-slate-800 dark:text-slate-500",
  },
};

export function CategoryIcon({
  type,
  className = "h-4 w-4",
}: {
  type: CalendarEventType;
  className?: string;
}) {
  switch (type) {
    case "sip":
      return (
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className={className}>
          <polyline points="22 7 13.5 15.5 8.5 10.5 2 17" />
          <polyline points="16 7 22 7 22 13" />
        </svg>
      );
    case "emi":
      return (
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className={className}>
          <line x1="3" y1="22" x2="21" y2="22" />
          <line x1="6" y1="18" x2="6" y2="11" />
          <line x1="10" y1="18" x2="10" y2="11" />
          <line x1="14" y1="18" x2="14" y2="11" />
          <line x1="18" y1="18" x2="18" y2="11" />
          <polygon points="12 2 20 7 4 7" />
        </svg>
      );
    case "card_due":
      return (
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className={className}>
          <rect width="20" height="14" x="2" y="5" rx="2" />
          <line x1="2" x2="22" y1="10" y2="10" />
        </svg>
      );
    case "card_statement":
      return (
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className={className}>
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
          <polyline points="14 2 14 8 20 8" />
          <line x1="16" y1="13" x2="8" y2="13" />
          <line x1="16" y1="17" x2="8" y2="17" />
        </svg>
      );
    case "fd_maturity":
    case "rd_installment":
      return (
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className={className}>
          <path d="M19 5c-1.5 0-2.8 1.4-3 2-3.5-1.5-11-.3-11 5 0 1.8 0 3 2 4.5V20h4v-2h3v2h4v-4c1-.5 1.7-1 2-2h2v-4h-2c0-1-.5-1.5-1-2V5z" />
        </svg>
      );
    case "salary_income":
      return (
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className={className}>
          <path d="M21 12V7H5a2 2 0 0 1 0-4h14v4" />
          <path d="M3 5v14a2 2 0 0 0 2 2h16v-5" />
          <path d="M18 12a2 2 0 0 0 0 4h4v-4Z" />
        </svg>
      );
    case "insurance":
      return (
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className={className}>
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
          <path d="m9 12 2 2 4-4" />
        </svg>
      );
    case "tax":
      return (
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className={className}>
          <path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z" />
          <path d="M8 7h8M8 11h8M8 15h5" />
        </svg>
      );
    default:
      return (
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className={className}>
          <rect x="3" y="4" width="18" height="18" rx="2" />
          <path d="M16 2v4M8 2v4M3 10h18" />
        </svg>
      );
  }
}
