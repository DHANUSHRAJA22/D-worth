// Display-only formatting helpers. These operate on decimal strings and never
// perform financial arithmetic or rounding in the browser.

const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

function groupIndianInteger(digits: string): string {
  if (digits.length <= 3) return digits;
  const lastThree = digits.slice(-3);
  const rest = digits.slice(0, -3);
  const groupedRest = rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",");
  return `${groupedRest},${lastThree}`;
}

/** Group a non-negative or negative decimal string using the Indian digit system. */
export function formatDecimal(value: string): string {
  const trimmed = value.trim();
  const match = /^(-)?(\d+)(?:\.(\d+))?$/.exec(trimmed);
  if (!match) return value;
  const [, sign, intPart, fracPart] = match;
  const grouped = groupIndianInteger(intPart);
  return `${sign ?? ""}${grouped}${fracPart !== undefined ? `.${fracPart}` : ""}`;
}

/** Format a backend decimal amount as INR without altering its precision. */
export function formatInr(value: string): string {
  const formatted = formatDecimal(value);
  return formatted.startsWith("-") ? `-₹${formatted.slice(1)}` : `₹${formatted}`;
}

function parseUtcDate(value: string): Date | null {
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value);
  const candidate = dateOnly ? `${value}T00:00:00Z` : value;
  const date = new Date(candidate);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** Deterministic UTC date formatting, e.g. "29 Dec 2026". */
export function formatDate(value: string): string {
  const date = parseUtcDate(value);
  if (date === null) return value;
  const day = String(date.getUTCDate()).padStart(2, "0");
  const month = MONTHS[date.getUTCMonth()];
  return `${day} ${month} ${date.getUTCFullYear()}`;
}

/** Deterministic UTC timestamp formatting, e.g. "29 Dec 2026, 10:00 UTC". */
export function formatDateTime(value: string): string {
  const date = parseUtcDate(value);
  if (date === null) return value;
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value);
  const datePart = formatDate(value);
  if (dateOnly) return datePart;
  const hours = String(date.getUTCHours()).padStart(2, "0");
  const minutes = String(date.getUTCMinutes()).padStart(2, "0");
  return `${datePart}, ${hours}:${minutes} UTC`;
}

/**
 * Removes insignificant trailing zeros from a decimal string for compact
 * display (e.g. "12.00000000" -> "12", "100.50000000" -> "100.5").
 * Pure string manipulation; no numeric conversion.
 */
export function trimTrailingZeros(value: string): string {
  if (!value.includes(".")) return value;
  const trimmed = value.replace(/0+$/, "").replace(/\.$/, "");
  return trimmed === "" || trimmed === "-0" ? "0" : trimmed;
}

/** Turn snake_case enum values into readable labels. */
export function humanize(value: string): string {
  const spaced = value.replace(/_/g, " ");
  return spaced.length > 0 ? spaced.charAt(0).toUpperCase() + spaced.slice(1) : spaced;
}

/** Returns a positive integer count from untrusted JSON, defaulting to 0. */
export function countValue(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) && value > 0 ? value : 0;
}

/**
 * True when a backend decimal string is negative. String inspection only —
 * never converts to a float, so sign colouring stays exact for large values.
 */
export function isNegativeDecimal(value: string): boolean {
  return value.trim().startsWith("-");
}

/** Today's UTC date as "YYYY-MM-DD" (the app stores UTC calendar dates). */
export function utcToday(): string {
  return new Date().toISOString().slice(0, 10);
}

/**
 * Appends a single percent sign when the backend value does not already carry
 * one. Some endpoints return percentage strings with "%" (e.g. analytics risk
 * metrics) while others return bare numbers, so this avoids rendering "%%".
 */
export function withPercentSuffix(value: string): string {
  const trimmed = value.trim();
  return trimmed.endsWith("%") ? trimmed : `${trimmed}%`;
}

/**
 * Null-safe percent display: returns null for missing/blank values so callers
 * can omit the metric, otherwise appends a single "%" when absent.
 */
export function percentDisplay(value: string | null | undefined): string | null {
  if (value === null || value === undefined) return null;
  const trimmed = value.trim();
  if (trimmed === "") return null;
  return withPercentSuffix(trimmed);
}

/** True when a decimal string is a simple signed decimal literal. */
export function isDecimalString(value: string): boolean {
  return /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(value.trim());
}

/** True when a decimal string represents zero (sign ignored). String-only. */
export function isZeroDecimal(value: string): boolean {
  return /^[+-]?0*(?:\.0*)?$/.test(value.trim());
}

/** True when a decimal string is strictly positive. String-only. */
export function isPositiveDecimal(value: string): boolean {
  const trimmed = value.trim();
  if (!/^\+?\d+(?:\.\d*)?$|^\+?\.\d+$/.test(trimmed)) return false;
  return !isZeroDecimal(trimmed);
}

/** Normalize a decimal string by removing leading + sign. Pure string operation. */
export function normalizeDecimal(value: string): string {
  return value.trim().replace(/^\+/, "");
}

/** Format shares using decimal formatting with trailing zeros trimmed. */
export function formatShares(value: string): string {
  return formatDecimal(value);
}

/**
 * Exact numeric ordering of two decimal strings without floating-point
 * conversion. Used only for display ordering (e.g. sorting holdings by value).
 * Returns a negative number when a < b, zero when equal, positive when a > b.
 * Non-decimal input falls back to locale comparison.
 */
export function compareDecimalStrings(a: string, b: string): number {
  const parse = (raw: string) => {
    const match = /^([+-]?)(\d*)(?:\.(\d*))?$/.exec(raw.trim());
    if (!match || (match[2] === "" && (match[3] ?? "") === "")) return null;
    const intPart = (match[2] || "0").replace(/^0+(?=\d)/, "");
    const fracPart = (match[3] ?? "").replace(/0+$/, "");
    const isZero = /^0+$/.test(intPart) && fracPart === "";
    return { negative: match[1] === "-" && !isZero, intPart, fracPart };
  };
  const left = parse(a);
  const right = parse(b);
  if (left === null || right === null) return a.localeCompare(b);
  if (left.negative !== right.negative) return left.negative ? -1 : 1;
  const direction = left.negative ? -1 : 1;
  let magnitude: number;
  if (left.intPart.length !== right.intPart.length) {
    magnitude = left.intPart.length - right.intPart.length;
  } else if (left.intPart !== right.intPart) {
    magnitude = left.intPart < right.intPart ? -1 : 1;
  } else {
    const width = Math.max(left.fracPart.length, right.fracPart.length);
    const leftFrac = left.fracPart.padEnd(width, "0");
    const rightFrac = right.fracPart.padEnd(width, "0");
    magnitude = leftFrac === rightFrac ? 0 : leftFrac < rightFrac ? -1 : 1;
  }
  return magnitude * direction;
}

/**
 * Converts a percentage string to its decimal-fraction equivalent using pure
 * string manipulation, e.g. "12.5" -> "0.125", "-4.2" -> "-0.042", "100" -> "1".
 * Returns null for non-decimal input so callers can show a validation error
 * instead of sending a malformed value to the backend.
 */
export function percentToDecimalFraction(value: string): string | null {
  const trimmed = value.trim();
  const match = /^([+-]?)(?:(\d+)(?:\.(\d*))?|\.(\d+))$/.exec(trimmed);
  if (!match) return null;
  const sign = match[1] === "-" ? "-" : "";
  const rawInt = (match[2] ?? "0").replace(/^0+(?=\d)/, "");
  const frac = match[3] ?? match[4] ?? "";
  const digits = rawInt + frac;
  const decimalIndex = rawInt.length - 2;
  let intPart: string;
  let fracPart: string;
  if (decimalIndex > 0) {
    intPart = digits.slice(0, decimalIndex);
    fracPart = digits.slice(decimalIndex);
  } else {
    intPart = "0";
    fracPart = "0".repeat(-decimalIndex) + digits;
  }
  intPart = intPart.replace(/^0+(?=\d)/, "") || "0";
  fracPart = fracPart.replace(/0+$/, "");
  const isZero = /^0+$/.test(intPart) && fracPart === "";
  return `${isZero ? "" : sign}${intPart}${fracPart ? `.${fracPart}` : ""}`;
}

/** Formats a backend decimal amount with its recorded currency code. */
export function formatCurrency(value: string, currency: string): string {
  const code = currency.trim().toUpperCase();
  if (code === "INR" || code === "₹") return formatInr(value);
  return `${code || "?"} ${formatDecimal(value)}`;
}

/**
 * Display-only compact Indian-unit formatting for chart axes and sparkline
 * labels (e.g. "₹1.2L", "₹4.5Cr"). Uses numeric scaling for the label only;
 * authoritative totals and P&L are always rendered from the backend decimal
 * strings with formatInr/formatDecimal.
 */
export function formatCompactInr(value: string): string {
  const match = /^(-?)(\d+(?:\.\d+)?)$/.exec(value.trim());
  if (!match) return value;
  const sign = match[1];
  const amount = Number(match[2]);
  if (!Number.isFinite(amount)) return value;
  const abs = Math.abs(amount);
  let scaled: string;
  if (abs >= 1e7) {
    scaled = `${trimTrailingZeros((abs / 1e7).toFixed(2))}Cr`;
  } else if (abs >= 1e5) {
    scaled = `${trimTrailingZeros((abs / 1e5).toFixed(2))}L`;
  } else if (abs >= 1e3) {
    scaled = `${trimTrailingZeros((abs / 1e3).toFixed(1))}K`;
  } else {
    scaled = trimTrailingZeros(abs.toFixed(2));
  }
  return `${sign}₹${scaled}`;
}
