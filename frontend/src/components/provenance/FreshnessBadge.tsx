import { humanize } from "@/lib/format";

interface FreshnessBadgeProps {
  freshness: string;
  className?: string;
}

const STYLES: Record<string, string> = {
  live: "bg-emerald-100 text-emerald-900 ring-emerald-700/20",
  delayed: "bg-amber-100 text-amber-900 ring-amber-700/20",
  eod: "bg-sky-100 text-sky-900 ring-sky-700/20",
  manual: "bg-violet-100 text-violet-900 ring-violet-700/20",
};

const LABELS: Record<string, string> = {
  live: "Live",
  delayed: "Delayed",
  eod: "EOD",
  manual: "Manual",
};

/**
 * Displays the recorded freshness of a data point exactly as stored.
 * A non-live value is never labelled "Live".
 */
export function FreshnessBadge({ freshness, className = "" }: FreshnessBadgeProps) {
  const key = freshness.toLowerCase();
  const label = LABELS[key] ?? humanize(freshness);
  const styles = STYLES[key] ?? "bg-slate-100 text-slate-800 ring-slate-700/20";
  const description =
    key === "eod"
      ? "End-of-day data, not live"
      : key === "live"
        ? "Live data"
        : key === "delayed"
          ? "Delayed data"
          : key === "manual"
            ? "Manually entered data"
            : `Data freshness: ${humanize(freshness)}`;
  return (
    <span
      data-freshness={key}
      title={description}
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ring-inset ${styles} ${className}`}
    >
      {label}
    </span>
  );
}
