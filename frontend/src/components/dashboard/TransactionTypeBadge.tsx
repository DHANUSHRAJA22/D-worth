import { formatDecimal, humanize, isNegativeDecimal } from "@/lib/format";

const TYPE_STYLES: Record<string, string> = {
  buy: "bg-emerald-100 text-emerald-900 ring-emerald-700/20 dark:bg-emerald-900 dark:text-emerald-200",
  sell: "bg-red-100 text-red-900 ring-red-700/20 dark:bg-red-900 dark:text-red-200",
  dividend: "bg-violet-100 text-violet-900 ring-violet-700/20 dark:bg-violet-900 dark:text-violet-200",
  interest: "bg-violet-100 text-violet-900 ring-violet-700/20 dark:bg-violet-900 dark:text-violet-200",
  bonus: "bg-sky-100 text-sky-900 ring-sky-700/20 dark:bg-sky-900 dark:text-sky-200",
  transfer_in: "bg-slate-100 text-slate-800 ring-slate-700/20 dark:bg-slate-800 dark:text-slate-200",
  transfer_out: "bg-slate-100 text-slate-800 ring-slate-700/20 dark:bg-slate-800 dark:text-slate-200",
};

/** Coloured label for a transaction type (buy/sell/dividend/…). */
export function TransactionTypeBadge({ type }: { type: string }) {
  const styles =
    TYPE_STYLES[type] ??
    "bg-slate-100 text-slate-800 ring-slate-700/20 dark:bg-slate-800 dark:text-slate-200";
  return (
    <span
      data-txn-type={type}
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold capitalize ring-1 ring-inset ${styles}`}
    >
      {humanize(type)}
    </span>
  );
}

/**
 * Formats a backend P&L decimal string as an explicit signed INR display
 * string with Indian digit grouping. String-only transformation — the value
 * is never parsed, rounded or recomputed.
 */
export function formatSignedInr(value: string): string {
  const trimmed = value.trim();
  const negative = isNegativeDecimal(trimmed);
  const body = formatDecimal(negative ? trimmed.slice(1) : trimmed);
  if (/^0+(\.0*)?$/.test(body)) return `₹${body}`;
  return negative ? `-₹${body}` : `+₹${body}`;
}

/** Tailwind colour classes for a P&L decimal string (null-safe). */
export function pnlColorClasses(value: string | null | undefined): string {
  if (value === null || value === undefined) return "text-slate-500 dark:text-slate-400";
  return isNegativeDecimal(value)
    ? "text-red-700 dark:text-red-400"
    : "text-emerald-700 dark:text-emerald-400";
}