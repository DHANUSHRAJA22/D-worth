import { formatDateTime } from "@/lib/format";

interface AsOfTimestampProps {
  /** ISO date ("2026-12-29") or ISO datetime ("2026-12-29T10:00:00Z"). */
  asOf: string;
  /** Text prefix, e.g. "As of" or "Fetched". */
  label?: string;
  className?: string;
}

/** Displays when a data point was effective, in UTC, with the raw value in title. */
export function AsOfTimestamp({ asOf, label = "As of", className = "" }: AsOfTimestampProps) {
  return (
    <span className={`text-xs text-slate-600 ${className}`}>
      {label}{" "}
      <time dateTime={asOf} title={asOf} className="font-medium text-slate-800">
        {formatDateTime(asOf)}
      </time>
    </span>
  );
}
