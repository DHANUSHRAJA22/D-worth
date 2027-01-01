import { humanize } from "@/lib/format";

interface UnpricedWarningProps {
  /** Position status: priced | unpriced | unconvertible. */
  status: string;
  /** Warning text reported by the backend. */
  warning?: string | null;
  /** Set when a priced value is stale (still included in totals, O-20 / D-019). */
  stale?: boolean;
  className?: string;
}

const FALLBACK: Record<string, string> = {
  unpriced: "No market price is available; this position is excluded from the total.",
  unconvertible: "No FX rate is available; this position is excluded from the total.",
};

/**
 * Renders an explicit warning for unpriced, unconvertible or stale positions.
 * Missing data is surfaced, never shown as zero, and stale values are never
 * relabelled as live.
 */
export function UnpricedWarning({
  status,
  warning,
  stale = false,
  className = "",
}: UnpricedWarningProps) {
  if (status === "priced" && !warning && !stale) return null;

  let label: string;
  let tone: string;
  let text = warning?.trim() ?? "";

  if (status === "unpriced") {
    label = "Unpriced";
    tone = "text-red-800";
    text = text || FALLBACK.unpriced;
  } else if (status === "unconvertible") {
    label = "Unconvertible";
    tone = "text-red-800";
    text = text || FALLBACK.unconvertible;
  } else if (stale) {
    label = "Stale";
    tone = "text-amber-800";
    text = text || "This value is stale but is still included in the total.";
  } else {
    label = status === "priced" ? "Warning" : humanize(status);
    tone = "text-amber-800";
    text = text || "This value has a data-quality warning.";
  }

  return (
    <p
      role="note"
      data-status={status}
      data-stale={stale ? "true" : "false"}
      className={`text-xs ${tone} ${className}`}
    >
      <strong className="font-semibold">{label}:</strong> {text}
    </p>
  );
}
