import type { ReactNode } from "react";

interface LoadingStateProps {
  label?: string;
}

/** Accessible loading indicator for any data region. */
export function LoadingState({ label = "Loading…" }: LoadingStateProps) {
  return (
    <div role="status" aria-live="polite" className="flex items-center gap-3 py-6 text-sm text-slate-700">
      <span
        aria-hidden="true"
        className="h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-slate-800"
      />
      <span>{label}</span>
    </div>
  );
}

interface SkeletonProps {
  className?: string;
}

/** Decorative loading placeholder; hidden from assistive technology. */
export function Skeleton({ className = "" }: SkeletonProps) {
  return (
    <div
      aria-hidden="true"
      className={`animate-pulse rounded-md bg-slate-200 dark:bg-slate-800 ${className}`}
    />
  );
}

interface EmptyStateProps {
  title: string;
  description?: string;
  action?: ReactNode;
}

/** Empty state with a clear explanation and optional next step. */
export function EmptyState({ title, description, action }: EmptyStateProps) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-5 py-7 text-sm dark:border-slate-700 dark:bg-slate-900/60">
      <p className="font-semibold text-slate-900 dark:text-slate-100">{title}</p>
      {description ? (
        <p className="mt-1 max-w-prose text-slate-600 dark:text-slate-400">{description}</p>
      ) : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

interface ErrorStateProps {
  title?: string;
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
}

/** Error state announced to assistive technology, with an optional retry. */
export function ErrorState({
  title = "Something went wrong",
  message,
  onRetry,
  retryLabel = "Try again",
}: ErrorStateProps) {
  return (
    <div role="alert" className="rounded-lg border border-red-300 bg-red-50 px-4 py-4 text-sm text-red-900">
      <p className="font-semibold">{title}</p>
      <p className="mt-1">{message}</p>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 rounded-md border border-red-400 bg-white px-3 py-1.5 text-sm font-medium text-red-900 hover:bg-red-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-700"
        >
          {retryLabel}
        </button>
      ) : null}
    </div>
  );
}

type NoticeTone = "info" | "warning" | "success" | "error";

interface NoticeProps {
  tone?: NoticeTone;
  title?: string;
  children?: ReactNode;
  className?: string;
}

const NOTICE_STYLES: Record<NoticeTone, string> = {
  info: "border-sky-300 bg-sky-50 text-sky-950",
  warning: "border-amber-300 bg-amber-50 text-amber-950",
  success: "border-emerald-300 bg-emerald-50 text-emerald-950",
  error: "border-red-300 bg-red-50 text-red-950",
};

/** Inline banner for fixture warnings, partial-total notices and action feedback. */
export function Notice({ tone = "info", title, children, className = "" }: NoticeProps) {
  const role = tone === "error" ? "alert" : "status";
  return (
    <div
      role={role}
      data-tone={tone}
      className={`rounded-lg border px-4 py-3 text-sm ${NOTICE_STYLES[tone]} ${className}`}
    >
      {title ? <p className="font-semibold">{title}</p> : null}
      {children ? <div className={title ? "mt-1" : ""}>{children}</div> : null}
    </div>
  );
}

interface StatusPillProps {
  status: string;
}

const STATUS_STYLES: Record<string, string> = {
  succeeded: "bg-emerald-100 text-emerald-900",
  completed: "bg-emerald-100 text-emerald-900",
  active: "bg-emerald-100 text-emerald-900",
  partial: "bg-amber-100 text-amber-900",
  running: "bg-sky-100 text-sky-900",
  failed: "bg-red-100 text-red-900",
  error: "bg-red-100 text-red-900",
  superseded: "bg-slate-200 text-slate-800",
};

/** Small status label used for sync runs and manual-valuation statuses. */
export function StatusPill({ status }: StatusPillProps) {
  const key = status.toLowerCase();
  const styles = STATUS_STYLES[key] ?? "bg-slate-100 text-slate-800";
  return (
    <span
      data-status={key}
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold ${styles}`}
    >
      {status.charAt(0).toUpperCase() + status.slice(1)}
    </span>
  );
}
