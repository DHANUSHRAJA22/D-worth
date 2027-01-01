"use client";

import { useCallback } from "react";

import { EmptyState, ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { getAnalyticsSummary } from "@/lib/api";
import { percentDisplay } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";

/** Risk analytics: volatility, max drawdown, Sharpe ratio, concentration, Herfindahl.
 * All figures are backend-computed estimates. */
export function RiskView() {
  const fetchSummary = useCallback(
    (signal: AbortSignal) => getAnalyticsSummary({ signal }),
    [],
  );

  const result = useApiResource(fetchSummary, []);

  const data = result.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Risk analytics
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Portfolio risk figures computed by the backend from recorded prices and returns.
          All values are estimates and should not be treated as live or authoritative.
        </p>
      </div>

      {result.status === "error" && !result.data ? (
        <ErrorState
          title="Unable to load risk analytics"
          message={result.error ?? "Risk figures could not be loaded."}
          onRetry={result.reload}
        />
      ) : result.status === "loading" ? (
        <div className="space-y-2" aria-busy="true">
          <LoadingState label="Loading risk analytics…" />
        </div>
      ) : data ? (
        <>
          <Notice
            tone="warning"
            title="Estimates only"
            className="mb-4"
          >
            Volatility, drawdown, Sharpe ratio, concentration and Herfindahl are backend
            estimates based on available price history. They are not investment advice.
          </Notice>

          {data.warnings.length > 0 ? (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
              <p className="font-semibold">Data warnings</p>
              <ul className="mt-1 list-disc space-y-1 pl-4">
                {data.warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            </div>
          ) : null}

          <section
            aria-labelledby="risk-metrics-heading"
            className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <h3 id="risk-metrics-heading" className="sr-only">Risk metrics</h3>
            <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-5">
              <RiskCard
                label="Volatility"
                value={percentDisplay(data.volatility_pct) ?? "—"}
                insufficient={data.volatility_pct === null}
              />
              <RiskCard
                label="Max drawdown"
                value={percentDisplay(data.max_drawdown_pct) ?? "—"}
                insufficient={data.max_drawdown_pct === null}
              />
              <RiskCard
                label="Sharpe ratio"
                value={data.sharpe_ratio ?? "—"}
                insufficient={data.sharpe_ratio === null}
              />
              <RiskCard
                label="Concentration"
                value={percentDisplay(data.concentration_pct) ?? "—"}
                insufficient={data.concentration_pct === null}
              />
              <RiskCard
                label="Herfindahl"
                value={data.herfindahl ?? "—"}
                insufficient={data.herfindahl === null}
              />
            </div>
            <p className="mt-4 text-xs text-slate-600 dark:text-slate-400">
              {data.volatility_pct === null ||
              data.max_drawdown_pct === null ||
              data.sharpe_ratio === null ||
              data.concentration_pct === null ||
              data.herfindahl === null
                ? "Some metrics show “—” because there is insufficient price history to compute them."
                : "All metrics are computed from the backend's recorded price and return series."}
            </p>
          </section>
        </>
      ) : (
        <EmptyState
          title="No risk data"
          description="Record prices and valuations over multiple dates to enable risk analytics."
        />
      )}
    </div>
  );
}

function RiskCard({
  label,
  value,
  insufficient,
}: {
  label: string;
  value: string;
  insufficient: boolean;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
        {label}
      </p>
      <div className="mt-1.5">
        {insufficient ? (
          <span className="font-mono text-lg font-semibold text-slate-500 dark:text-slate-400">
            —
          </span>
        ) : (
          <span className="font-mono text-lg font-semibold text-slate-900 dark:text-slate-100">
            {value}
          </span>
        )}
      </div>
      {insufficient ? (
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          Insufficient data
        </p>
      ) : null}
    </div>
  );
}
