"use client";

import { FreshnessBadge } from "@/components/provenance";
import type { EsopPinnedWidget } from "@/lib/types";
import { formatDateTime, formatDecimal, formatInr, humanize, trimTrailingZeros } from "@/lib/format";

interface EsopPinnedWidgetProps {
  widget: EsopPinnedWidget | null;
  loading: boolean;
  error: string | null;
  onRetry?: () => void;
}

function formatShares(value: string | null | undefined): string {
  if (value === null || value === undefined || value.trim() === "") return "—";
  return formatDecimal(trimTrailingZeros(value));
}

function formatInrOrDash(value: string | null | undefined): string {
  if (value === null || value === undefined || value.trim() === "") return "—";
  return formatInr(value);
}

/** Pinned ESOP widget on the dashboard Overview. Shows the recorded USD price
 * converted to INR at the recorded FX rate, the recorded freshness/timestamps,
 * and vested vs unvested share values. Vested shares contribute to Net Worth;
 * unvested shares are shown separately so Net Worth is never overstated. */
export function EsopPinnedWidgetCard({
  widget,
  loading,
  error,
  onRetry,
}: EsopPinnedWidgetProps) {
  const freshness = widget?.price_freshness?.trim() || null;
  const warnings = widget?.warnings ?? [];

  return (
    <section
      aria-labelledby="esop-widget-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3
            id="esop-widget-heading"
            className="text-sm font-semibold text-slate-900 dark:text-slate-100"
          >
            {widget ? `${widget.symbol} ESOP` : "ESOP"} · Pinned widget
          </h3>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            {widget
              ? `${widget.company_name} · Price from recorded market data (${humanize(freshness ?? "unknown")}), converted to INR at recorded USD/INR FX rate`
              : "Recorded ESOP price, FX and vested/unvested share summary."}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {freshness ? (
            <FreshnessBadge freshness={freshness} />
          ) : widget ? (
            <span className="text-xs text-slate-600 dark:text-slate-400">
              Freshness not recorded
            </span>
          ) : null}
        </div>
      </div>

      {loading ? (
        <div className="flex h-40 items-center justify-center">
          <span role="status" className="text-sm text-slate-600 dark:text-slate-400">
            Loading ESOP widget…
          </span>
        </div>
      ) : error ? (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900 dark:border-red-900 dark:bg-red-950/50 dark:text-red-200"
        >
          Unable to load the ESOP widget: {error}
          {onRetry ? (
            <button
              type="button"
              onClick={onRetry}
              className="ml-2 font-medium underline underline-offset-2"
            >
              Retry
            </button>
          ) : null}
        </div>
      ) : widget ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
                Price (USD)
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-slate-900 dark:text-slate-50">
                {widget.price_usd !== null ? `$${formatDecimal(widget.price_usd)}` : "—"}
              </p>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                {widget.price_as_of
                  ? `Price as of ${formatDateTime(widget.price_as_of)} (${humanize(freshness ?? "unknown")})`
                  : "Price timestamp not recorded"}
              </p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
                Price (INR)
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-slate-900 dark:text-slate-50">
                {formatInrOrDash(widget.price_inr)}
              </p>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                {widget.usd_inr_fx !== null
                  ? `USD/INR ${formatDecimal(widget.usd_inr_fx)}${
                      widget.fx_as_of ? ` · FX as of ${formatDateTime(widget.fx_as_of)}` : ""
                    }`
                  : "USD/INR FX rate not recorded"}
                <br />Converted from recorded USD price
              </p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
                Total Grant Value (INR)
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-slate-900 dark:text-slate-50">
                {formatInrOrDash(widget.total_grant_value_inr)}
              </p>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                All shares (vested + unvested)
              </p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
                Vested Value (INR)
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-slate-900 dark:text-slate-50">
                {formatInrOrDash(widget.vested_value_inr)}
              </p>
              <p className="mt-1 text-xs text-emerald-700 dark:text-emerald-400">
                Vested shares · contributes to Net Worth
              </p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
                Unvested Value (INR)
              </p>
              <p className="mt-1 font-mono text-2xl font-bold text-slate-900 dark:text-slate-50">
                {formatInrOrDash(widget.unvested_value_inr)}
              </p>
              <p className="mt-1 text-xs text-amber-700 dark:text-amber-400">
                Unvested shares · excluded from Net Worth
              </p>
            </div>
          </div>

          {warnings.length > 0 ? (
            <div className="mt-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
              <p className="font-semibold">Data warnings</p>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {warnings.map((warning, index) => (
                  <li key={`${index}-${warning}`}>{warning}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </>
      ) : (
        <div className="flex h-40 items-center justify-center">
          <span className="text-sm text-slate-600 dark:text-slate-400">
            No ESOP widget data available
          </span>
        </div>
      )}

      {widget ? (
        <div className="mt-5 border-t border-slate-200 pt-4 dark:border-slate-800">
          <h4 className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-400">
            Your ESOP Position
          </h4>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-800/50">
              <p className="text-xs font-medium text-slate-600 dark:text-slate-400">Total Shares</p>
              <p className="mt-1 font-mono text-lg font-bold text-slate-900 dark:text-slate-100">
                {formatShares(widget.total_shares)}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-800/50">
              <p className="text-xs font-medium text-slate-600 dark:text-slate-400">
                Vested Shares
              </p>
              <p className="mt-1 font-mono text-lg font-bold text-slate-900 dark:text-slate-100">
                {formatShares(widget.vested_shares)}
              </p>
              <p className="mt-1 text-xs text-emerald-700 dark:text-emerald-400">
                Contributes to Net Worth
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-800/50">
              <p className="text-xs font-medium text-slate-600 dark:text-slate-400">
                Unvested Shares
              </p>
              <p className="mt-1 font-mono text-lg font-bold text-slate-900 dark:text-slate-100">
                {formatShares(widget.unvested_shares)}
              </p>
              <p className="mt-1 text-xs text-amber-700 dark:text-amber-400">
                Excluded from Net Worth
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-800/50">
              <p className="text-xs font-medium text-slate-600 dark:text-slate-400">
                Est. Gain (INR)
              </p>
              <p className="mt-1 font-mono text-lg font-bold text-slate-900 dark:text-slate-100">
                {formatInrOrDash(widget.estimated_gain_inr)}
              </p>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                Vested shares × (price − exercise price)
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-800/50">
              <p className="text-xs font-medium text-slate-600 dark:text-slate-400">
                Exercise Price (USD)
              </p>
              <p className="mt-1 font-mono text-lg font-bold text-slate-900 dark:text-slate-100">
                {widget.exercise_price_usd !== null
                  ? `$${formatDecimal(widget.exercise_price_usd)}`
                  : "—"}
              </p>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                {widget.exercise_price_usd !== null ? "Per share" : "Not recorded"}
              </p>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
