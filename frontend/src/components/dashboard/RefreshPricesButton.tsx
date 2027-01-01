"use client";

import { useRef, useState } from "react";

import { useDashboard } from "@/components/dashboard/DashboardContext";
import { refreshMarket } from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

interface RefreshFeedback {
  tone: "success" | "warning" | "error";
  title: string;
  details: string[];
}

/**
 * Triggers POST /market/refresh, then bumps the shared data version so every
 * view refetches. Feedback is reported through a live region and is derived
 * strictly from the backend result — never a fabricated "live" claim.
 */
export function useMarketRefresh(bumpDataVersion: () => void) {
  const inFlight = useRef(false);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<RefreshFeedback | null>(null);

  async function refresh() {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setFeedback(null);
    try {
      const result = await refreshMarket();
      const summary = `${result.prices_created} prices created · ${result.prices_skipped} skipped · ${result.prices_failed} failed`;
      const fx = `FX: ${result.fx_created} created · ${result.fx_skipped} skipped`;
      const when = `Refreshed at ${formatDateTime(result.refreshed_at)}`;
      const failed = (result.failed_holdings ?? []).map(
        (holding) => `${holding.label}: ${holding.reason}`,
      );
      const issues = [...new Set([...failed, ...result.warnings])];
      if (result.status === "succeeded" && issues.length === 0) {
        setFeedback({ tone: "success", title: "Prices refreshed", details: [summary, fx, when] });
      } else if (result.status === "partial" || result.status === "succeeded") {
        setFeedback({
          tone: "warning",
          title: "Prices refreshed with issues",
          details: [...issues, summary, fx, when],
        });
      } else {
        setFeedback({
          tone: "error",
          title: "Price refresh failed",
          details: [...issues, summary, when],
        });
      }
      // Refetch valuation/transactions/status even on partial/failed runs so
      // the UI reflects whatever the backend actually recorded.
      bumpDataVersion();
    } catch (err) {
      setFeedback({ tone: "error", title: "Price refresh failed", details: [errorMessage(err)] });
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return { busy, refresh, feedback };
}

const TONE_CLASSES: Record<RefreshFeedback["tone"], string> = {
  success: "border-emerald-300 bg-emerald-50 text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-100",
  warning: "border-amber-300 bg-amber-50 text-amber-950 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-100",
  error: "border-red-300 bg-red-50 text-red-950 dark:border-red-800 dark:bg-red-950 dark:text-red-100",
};

function FeedbackPanel({ feedback }: { feedback: RefreshFeedback }) {
  return (
    <div
      role="status"
      className={`rounded-lg border px-3 py-2 text-xs shadow-sm ${TONE_CLASSES[feedback.tone]}`}
    >
      <p className="font-semibold">{feedback.title}</p>
      <ul className="mt-1 space-y-0.5">
        {feedback.details.map((detail) => (
          <li key={detail}>{detail}</li>
        ))}
      </ul>
    </div>
  );
}

interface RefreshPricesButtonProps {
  /** "header" renders a compact icon button with a dropdown result panel. */
  variant?: "header" | "panel";
  className?: string;
}

/** Refresh-prices control used in the app header and the Connections page. */
export function RefreshPricesButton({ variant = "panel", className = "" }: RefreshPricesButtonProps) {
  const { marketRefresh: { busy, refresh, feedback } } = useDashboard();
  const [panelOpen, setPanelOpen] = useState(false);

  if (variant === "panel") {
    return (
      <div className={className}>
        <button
          type="button"
          onClick={() => void refresh()}
          disabled={busy}
          className="inline-flex min-h-11 items-center justify-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-900 disabled:cursor-not-allowed disabled:opacity-60 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
        >
          {busy ? (
            <>
              <span
                aria-hidden="true"
                className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"
              />
              Refreshing…
            </>
          ) : (
            <>
              <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
                <path
                  fillRule="evenodd"
                  d="M15.312 11.424a5.5 5.5 0 0 1-9.201 2.466l-.312-.311h2.433a.75.75 0 0 0 0-1.5H3.989a.75.75 0 0 0-.75.75v4.242a.75.75 0 0 0 1.5 0v-2.43l.31.31a7 7 0 0 0 11.712-3.138.75.75 0 0 0-1.449-.39Zm1.23-3.723a.75.75 0 0 0 .219-.53V2.929a.75.75 0 0 0-1.5 0V5.36l-.31-.31A7 7 0 0 0 3.239 8.188a.75.75 0 1 0 1.448.389A5.5 5.5 0 0 1 13.89 6.11l.311.31h-2.432a.75.75 0 0 0 0 1.5h4.243a.75.75 0 0 0 .53-.219Z"
                  clipRule="evenodd"
                />
              </svg>
              Refresh prices
            </>
          )}
        </button>
        {feedback ? (
          <div className="mt-3">
            <FeedbackPanel feedback={feedback} />
          </div>
        ) : null}
      </div>
    );
  }

  return (
    <div className={`relative ${className}`}>
      <button
        type="button"
        onClick={() => {
          setPanelOpen(true);
          void refresh();
        }}
        disabled={busy}
        aria-label="Refresh market prices"
        title="Refresh market prices"
        className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-slate-300 bg-white text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-60 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
      >
        {busy ? (
          <span
            aria-hidden="true"
            className="h-4 w-4 animate-spin rounded-full border-2 border-slate-400 border-t-slate-800 dark:border-t-slate-200"
          />
        ) : (
          <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
            <path
              fillRule="evenodd"
              d="M15.312 11.424a5.5 5.5 0 0 1-9.201 2.466l-.312-.311h2.433a.75.75 0 0 0 0-1.5H3.989a.75.75 0 0 0-.75.75v4.242a.75.75 0 0 0 1.5 0v-2.43l.31.31a7 7 0 0 0 11.712-3.138.75.75 0 0 0-1.449-.39Zm1.23-3.723a.75.75 0 0 0 .219-.53V2.929a.75.75 0 0 0-1.5 0V5.36l-.31-.31A7 7 0 0 0 3.239 8.188a.75.75 0 1 0 1.448.389A5.5 5.5 0 0 1 13.89 6.11l.311.31h-2.432a.75.75 0 0 0 0 1.5h4.243a.75.75 0 0 0 .53-.219Z"
              clipRule="evenodd"
            />
          </svg>
        )}
      </button>
      <span aria-live="polite" className="sr-only">
        {busy ? "Refreshing market prices" : feedback ? `${feedback.title}. ${feedback.details.join(". ")}` : ""}
      </span>
      {feedback && panelOpen ? (
        <div className="absolute right-0 top-11 z-40 w-72">
          <FeedbackPanel feedback={feedback} />
          <button type="button" onClick={() => setPanelOpen(false)} className="mt-1 rounded bg-white px-3 py-1 text-xs text-slate-900 shadow">
            Dismiss refresh result
          </button>
        </div>
      ) : null}
    </div>
  );
}