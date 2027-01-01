"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { AllocationChart } from "@/components/AllocationChart";
import { EsopPinnedWidgetCard } from "@/components/dashboard/EsopPinnedWidget";
import { NetWorthHistoryChart } from "@/components/NetWorthHistoryChart";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { HoldingsPnlChart } from "@/components/dashboard/HoldingsPnlChart";
import {
  formatSignedInr,
  pnlColorClasses,
  TransactionTypeBadge,
} from "@/components/dashboard/TransactionTypeBadge";
import { EmptyState, ErrorState, Notice, Skeleton } from "@/components/ui/States";
import {
  getEsopPinnedWidget,
  getLiabilitySummary,
  getMarketStatus,
  getNetWorth,
  getValuation,
  getValuationHistory,
  listTransactions,
} from "@/lib/api";
import {
  compareDecimalStrings,
  formatDate,
  formatDateTime,
  formatDecimal,
  formatInr,
  formatShares,
  humanize,
  isZeroDecimal,
  percentDisplay,
  trimTrailingZeros,
  withPercentSuffix,
} from "@/lib/format";
import { useApiResource } from "@/lib/hooks";
import type { PositionValuationOut } from "@/lib/types";

type HistoryRange = "1M" | "3M" | "6M" | "1Y";

const RANGE_DAYS: Record<HistoryRange, number> = { "1M": 30, "3M": 90, "6M": 180, "1Y": 365 };

function topByValue(positions: PositionValuationOut[], limit: number): PositionValuationOut[] {
  return positions
    .filter(
      (position): position is PositionValuationOut & { value_inr: string } =>
        position.value_inr !== null,
    )
    .sort((a, b) => compareDecimalStrings(b.value_inr, a.value_inr))
    .slice(0, limit);
}

function KpiCard({
  label,
  value,
  valueClassName = "text-slate-900 dark:text-slate-50",
  hint,
}: {
  label: string;
  value: string;
  valueClassName?: string;
  hint?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
        {label}
      </p>
      <p className={`mt-1.5 font-mono text-lg font-bold tracking-tight ${valueClassName}`}>{value}</p>
      {hint ? <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">{hint}</p> : null}
    </div>
  );
}

/** Overview: net-worth hero, KPI cards, charts, top holdings and recent activity. */
export function OverviewView() {
  const { user, dataVersion, openAddInvestment } = useDashboard();
  const [greeting, setGreeting] = useState<string | null>(null);
  const { amountsHidden, setAmountsHidden } = useDashboard();
  const [historyRange, setHistoryRange] = useState<HistoryRange>("1M");

  // Time-of-day greeting is client-local; compute after mount to avoid any
  // server/client mismatch during prerender.
  useEffect(() => {
    const hour = new Date().getHours();
    setGreeting(hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening");
  }, []);

  // The fetchers close over nothing that changes (historyRange excepted);
  // useApiResource refetches whenever its deps change.
  const valuationRes = useApiResource(
    useCallback((signal: AbortSignal) => getValuation({ signal }), []),
    [dataVersion],
  );
  const transactionsRes = useApiResource(
    useCallback((signal: AbortSignal) => listTransactions({ signal }), []),
    [dataVersion],
  );
  const historyRes = useApiResource(
    useCallback(
      (signal: AbortSignal) => {
        const days = RANGE_DAYS[historyRange];
        const to = new Date();
        const from = new Date(to.getTime() - days * 86_400_000);
        return getValuationHistory({
          fromDate: from.toISOString().slice(0, 10),
          toDate: to.toISOString().slice(0, 10),
          signal,
        });
      },
      [historyRange],
    ),
    [dataVersion, historyRange],
  );
  const marketRes = useApiResource(
    useCallback((signal: AbortSignal) => getMarketStatus(signal), []),
    [dataVersion],
  );

  const valuation = valuationRes.data;
  const positions = valuation?.positions ?? [];
  const transactions = transactionsRes.data ?? [];
  const recentTransactions = transactions.slice(0, 6);
  const topHoldings = topByValue(positions, 5);
  const market = marketRes.data;
  const firstName = user.email.split("@")[0];

  // ESOP pinned widget
  const esopRes = useApiResource(
    useCallback((signal: AbortSignal) => getEsopPinnedWidget({ signal }), []),
    [dataVersion],
  );
  const esopWidget = esopRes.data;

  // Server-computed Assets, Liabilities and True Net Worth.
  const netWorthRes = useApiResource(
    useCallback((signal: AbortSignal) => getNetWorth({ signal }), []),
    [dataVersion],
  );
  const netWorth = netWorthRes.data;
  const totalAssets = netWorth ? netWorth.total_assets_inr : null;
  const portfolioAssets = netWorth ? netWorth.portfolio_assets_inr : null;
  const esopVestedValue = netWorth ? netWorth.esop_vested_value_inr : null;
  const totalLiabilities = netWorth ? netWorth.total_liabilities_inr : null;
  const trueNetWorth = netWorth ? netWorth.net_worth_inr : null;
  const esopUnvestedShares = netWorth ? netWorth.esop_unvested_shares : null;
  const esopUnvestedValue = netWorth ? netWorth.esop_unvested_value_inr : null;

  // Liability summary (monthly EMI and debt-to-asset are computed there).
  const liabilitySummaryRes = useApiResource(
    useCallback((signal: AbortSignal) => getLiabilitySummary({ signal }), []),
    [dataVersion],
  );
  const liabilitySummary = liabilitySummaryRes.data;
  const netWorthWarnings = netWorth?.warnings ?? [];
  const allWarnings = [...(valuation?.warnings ?? []), ...netWorthWarnings];
  const unrealizedPnlPct = percentDisplay(valuation?.unrealized_pnl_pct);

  const isEmpty =
    valuationRes.status === "ready" &&
    transactionsRes.status !== "error" &&
    positions.length === 0 &&
    transactions.length === 0;

  return (
    <div className="space-y-8">
      {/* Greeting */}
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          {greeting ?? "Welcome"}
          {firstName ? <span className="text-slate-700 dark:text-slate-300">, {firstName}</span> : null}
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Your portfolio at a glance — all figures are computed by the backend from recorded data.
        </p>
      </div>

      {/* Pinned ESOP widget */}
      {!amountsHidden && <EsopPinnedWidgetCard
        widget={esopWidget}
        loading={esopRes.status === "loading" && !esopRes.data}
        error={esopRes.error ?? null}
        onRetry={esopRes.reload}
      />}

      {/* Valuation error blocks the hero and KPIs */}
      {valuationRes.status === "error" && !valuation ? (
        <ErrorState
          title="Unable to load your valuation"
          message={valuationRes.error ?? "The valuation could not be loaded."}
          onRetry={valuationRes.reload}
        />
      ) : null}

      {valuationRes.status === "loading" && !valuation ? (
        <div className="space-y-4" aria-busy="true">
          <Skeleton className="h-40 w-full rounded-xl" />
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
            <Skeleton className="h-24" />
          </div>
        </div>
      ) : null}

      {valuation ? (
        <>
          {/* Hero net worth */}
          <section
            aria-labelledby="net-worth-heading"
            className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="min-w-0">
                <h2
                  id="net-worth-heading"
                  className="text-sm font-medium text-slate-600 dark:text-slate-400"
                >
                  Net worth (INR)
                </h2>
                <div className="mt-2 flex flex-wrap items-start gap-x-8 gap-y-4">
                  <div>
                    <h3 className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
                      True Net Worth
                    </h3>
                    {netWorthRes.status === "loading" && !netWorth ? (
                      <Skeleton className="mt-2 h-10 w-48" />
                    ) : (
                      <p
                        data-testid="total-value"
                        className="mt-1 font-mono text-3xl font-bold tracking-tight text-emerald-700 dark:text-emerald-400 sm:text-4xl"
                      >
                        {amountsHidden
                          ? "₹ ••••••••"
                          : trueNetWorth !== null
                            ? formatInr(trueNetWorth)
                            : "—"}
                      </p>
                    )}
                    <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                      Assets − Liabilities
                    </p>
                  </div>
                  <div className="sm:border-l sm:border-slate-200 sm:pl-8 dark:border-slate-800">
                    <h3 className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
                      Total Assets
                    </h3>
                    <p className="mt-1 font-mono text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
                      {amountsHidden
                        ? "₹ ••••••••"
                        : totalAssets !== null
                          ? formatInr(totalAssets)
                          : "—"}
                    </p>
                    {!amountsHidden && portfolioAssets !== null && (
                      <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
                        Portfolio: {formatInr(portfolioAssets)}
                      </p>
                    )}
                    {!amountsHidden && esopVestedValue !== null && (
                      <p className="mt-0.5 text-xs text-emerald-700 dark:text-emerald-400">
                        ESOP vested: {formatInr(esopVestedValue)}
                      </p>
                    )}
                  </div>
                  <div className="sm:border-l sm:border-slate-200 sm:pl-8 dark:border-slate-800">
                    <h3 className="text-xs font-medium uppercase tracking-wide text-slate-600 dark:text-slate-400">
                      Total Liabilities
                    </h3>
                    <p className="mt-1 font-mono text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
                      {amountsHidden
                        ? "₹ ••••••••"
                        : totalLiabilities !== null
                          ? formatInr(totalLiabilities)
                          : "—"}
                    </p>
                    {!amountsHidden && esopUnvestedShares !== null && esopUnvestedValue !== null && !isZeroDecimal(esopUnvestedShares) && (
                      <p className="mt-0.5 text-xs text-amber-700 dark:text-amber-400">
                        ESOP unvested: {formatShares(esopUnvestedShares)} · {formatInr(esopUnvestedValue)} (excluded from Net Worth)
                      </p>
                    )}
                  </div>
                </div>
                <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
                  {netWorth?.as_of ? (
                    <>
                      Net worth as of{" "}
                      <time dateTime={netWorth.as_of} className="font-medium text-slate-800 dark:text-slate-200">
                        {formatDate(netWorth.as_of)}
                      </time>
                      {" · "}
                    </>
                  ) : null}
                  Valuation as of{" "}
                  <time dateTime={valuation.valuation_date} className="font-medium text-slate-800 dark:text-slate-200">
                    {formatDate(valuation.valuation_date)}
                  </time>{" "}
                  · computed {formatDateTime(valuation.generated_at)}
                  {valuationRes.refreshing || netWorthRes.refreshing ? " · refreshing…" : ""}
                </p>
                {/* Freshness summary — only facts the backend recorded */}
                <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600 dark:text-slate-400">
                  {market?.last_refresh_at ? (
                    <span>Last price refresh {formatDateTime(market.last_refresh_at)}</span>
                  ) : null}
                  {market?.catalog.in_as_of ? (
                    <span>Indian catalog as of {formatDate(market.catalog.in_as_of)}</span>
                  ) : null}
                  {market?.catalog.mf_as_of ? (
                    <span>MF NAV as of {formatDate(market.catalog.mf_as_of)}</span>
                  ) : null}
                  <span className="font-medium text-slate-700 dark:text-slate-300">
                    Indian prices are EOD, not live
                  </span>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setAmountsHidden((value) => !value)}
                aria-pressed={amountsHidden}
                className="inline-flex min-h-11 items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
                  {amountsHidden ? (
                    <path
                      fillRule="evenodd"
                      d="M3.28 2.22a.75.75 0 0 0-1.06 1.06l14.5 14.5a.75.75 0 1 0 1.06-1.06l-1.743-1.743a10 10 0 0 0 2.927-4.625 10.04 10.04 0 0 0-3.376-4.844 9.96 9.96 0 0 0-4.346-1.966l1.06 1.06a.75.75 0 0 1-.795 1.226 8.46 8.46 0 0 0-6.14 1.472L6.1 5.03a9.96 9.96 0 0 1 2.14-.615L7.03 3.206a10 10 0 0 0-3.75-.986Zm3.4 6.513a4.5 4.5 0 0 0 5.586 5.586L6.68 8.733Z"
                      clipRule="evenodd"
                    />
                  ) : (
                    <path d="M10 4c-3.9 0-7.1 2.6-8.5 5.6a1 1 0 0 0 0 .8C2.9 13.4 6.1 16 10 16s7.1-2.6 8.5-5.6a1 1 0 0 0 0-.8C17.1 6.6 13.9 4 10 4Zm0 9a3.5 3.5 0 1 1 0-7 3.5 3.5 0 0 1 0 7Z" />
                  )}
                </svg>
                {amountsHidden ? "Show amounts" : "Hide amounts"}
              </button>
            </div>

            {netWorthRes.status === "error" && !netWorth ? (
              <Notice tone="error" className="mt-4">
                Net worth summary could not be loaded: {netWorthRes.error ?? "request failed"}.{" "}
                <button
                  type="button"
                  onClick={netWorthRes.reload}
                  className="font-medium underline underline-offset-2"
                >
                  Retry
                </button>
              </Notice>
            ) : null}
            {netWorth?.is_partial ? (
              <Notice tone="warning" title="Partial net worth" className="mt-4">
                Some assets could not be valued, so Assets, Liabilities and True Net Worth may be
                incomplete. See the warnings below.
              </Notice>
            ) : null}
            {valuation.total_is_partial ? (
              <Notice tone="warning" title="Partial valuation" className="mt-4">
                Some positions are unpriced, unconvertible or excluded (mixed-feed account). They
                are not included in the valuation total; see the warnings below.
              </Notice>
            ) : null}
            {valuation.return_is_partial && (
              <Notice tone="warning" title="Partial investment return" className="mt-4">
                The INR return includes only amounts with a recorded exchange rate.
                {!amountsHidden && valuation.unconverted_returns?.length ? (
                  <ul className="mt-1 list-disc pl-5">
                    {valuation.unconverted_returns.map((item) => (
                      <li key={`${item.account_id}-${item.instrument_id}-${item.currency}`}>
                        {item.currency} realized P&amp;L {formatDecimal(item.realized_pnl_native)}
                        {" ? "}dividends {formatDecimal(item.dividends_native)}
                      </li>
                    ))}
                  </ul>
                ) : null}
              </Notice>
            )}
            {valuation.stale_count > 0 ? (
              <Notice
                tone="warning"
                title={`Includes ${valuation.stale_count} stale ${valuation.stale_count === 1 ? "value" : "values"}`}
                className="mt-3"
              >
                Stale prices or FX rates are still included in the total and are flagged per
                position. They are never shown as live.
              </Notice>
            ) : null}
            {!amountsHidden && allWarnings.length > 0 ? (
              <div className="mt-4">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Warnings</h3>
                <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-amber-900 dark:text-amber-200">
                  {allWarnings.map((warning, index) => (
                    <li key={`${index}-${warning}`}>{warning}</li>
                  ))}
                </ul>
              </div>
            ) : null}

            {/* KPI cards */}
            <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <KpiCard
                label="Invested (FIFO)"
                value={amountsHidden ? "••••" : valuation.invested_inr ? formatInr(valuation.invested_inr) : "—"}
                hint="Cost basis of current holdings"
              />
              <KpiCard
                label="Investment P&L"
                value={
                  amountsHidden
                    ? "••••"
                    : valuation.unrealized_pnl_inr
                      ? `${formatSignedInr(valuation.unrealized_pnl_inr)}${
                          unrealizedPnlPct !== null ? ` (${unrealizedPnlPct})` : ""
                        }`
                      : "—"
                }
                valueClassName={amountsHidden ? undefined : pnlColorClasses(valuation.unrealized_pnl_inr)}
                hint="Unrealized · FIFO cost basis vs recorded market prices"
              />
              <KpiCard
                label={valuation.return_is_partial ? "Total return (partial)" : "Total return"}
                value={amountsHidden ? "••••" : valuation.total_return_inr ? formatInr(valuation.total_return_inr) : "—"}
                valueClassName={amountsHidden ? undefined : pnlColorClasses(valuation.total_return_inr)}
                hint="Unrealized + realized + dividends"
              />
              <KpiCard
                label={valuation.return_is_partial ? "Realized & dividends (partial)" : "Realized & dividends"}
                value={
                  amountsHidden
                    ? "••••"
                    : `${valuation.realized_pnl_inr ? formatSignedInr(valuation.realized_pnl_inr) : "—"} · ${
                        valuation.dividends_inr ? formatInr(valuation.dividends_inr) : "—"
                      }`
                }
                valueClassName={amountsHidden ? undefined : pnlColorClasses(valuation.realized_pnl_inr)}
                hint="Realized P&L · dividends received"
              />
              <KpiCard
                label="Total Liabilities"
                value={
                  amountsHidden
                    ? "••••"
                    : totalLiabilities !== null
                      ? formatInr(totalLiabilities)
                      : liabilitySummary
                        ? formatInr(liabilitySummary.total_liabilities_inr)
                        : "—"
                }
                hint="All active liabilities"
              />
              <KpiCard
                label="Monthly EMI Outflow"
                value={
                  amountsHidden
                    ? "••••"
                    : liabilitySummary
                      ? formatInr(liabilitySummary.monthly_emi_outflow_inr)
                      : "—"
                }
                hint="Total EMI per month"
              />
              <KpiCard
                label="Debt-to-Asset"
                value={
                  amountsHidden
                    ? "••••"
                    : liabilitySummary &&
                        percentDisplay(liabilitySummary.debt_to_asset_ratio) !== null
                      ? withPercentSuffix(liabilitySummary.debt_to_asset_ratio ?? "")
                      : "—"
                }
                hint="Liabilities ÷ Assets"
              />
            </div>
          </section>

          {/* Omit charts from the DOM, including tooltips and accessible labels. */}
          {!amountsHidden && <div className="grid gap-4 lg:grid-cols-2">
            <AllocationChart rows={valuation.by_asset_class ?? []} />
            <div>
              <NetWorthHistoryChart
                points={historyRes.data?.points ?? []}
                range={historyRange}
                onRangeChange={setHistoryRange}
                loading={historyRes.status === "loading" && !historyRes.data}
              />
              {historyRes.status === "error" && !historyRes.data ? (
                <p className="mt-2 text-xs text-red-800 dark:text-red-300" role="alert">
                  History unavailable: {historyRes.error}{" "}
                  <button
                    type="button"
                    onClick={historyRes.reload}
                    className="font-medium underline underline-offset-2"
                  >
                    Retry
                  </button>
                </p>
              ) : null}
            </div>
          </div>}

          {!amountsHidden && positions.length > 0 ? (
            <HoldingsPnlChart positions={positions} />
          ) : null}

          {/* Top holdings + recent activity */}
          <div className="grid gap-4 lg:grid-cols-2">
            <section
              aria-labelledby="top-holdings-heading"
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-center justify-between gap-3">
                <h3 id="top-holdings-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Top holdings
                </h3>
                <Link
                  href="/dashboard/holdings"
                  className="text-xs font-medium text-blue-700 underline-offset-2 hover:underline dark:text-blue-300"
                >
                  View all holdings
                </Link>
              </div>
              {topHoldings.length === 0 ? (
                <p className="mt-3 text-sm text-slate-600 dark:text-slate-400">
                  Priced positions will appear here once recorded.
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-100 dark:divide-slate-800">
                  {topHoldings.map((position) => (
                    <li key={`${position.account_id}-${position.instrument_id ?? "manual"}`} className="flex items-center justify-between gap-3 py-2.5">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                          {position.symbol ?? position.instrument_name ?? "Manual balance"}
                        </p>
                        <p className="truncate text-xs text-slate-600 dark:text-slate-400">
                          {position.instrument_name && position.symbol
                            ? position.instrument_name
                            : position.asset_class
                              ? humanize(position.asset_class)
                              : position.account_label}
                          {!amountsHidden && position.quantity !== null
                            ? ` · ${formatDecimal(trimTrailingZeros(position.quantity))} @ ${position.currency}`
                            : ""}
                        </p>
                      </div>
                      <div className="shrink-0 text-right">
                        <p className="font-mono text-sm font-semibold text-slate-900 dark:text-slate-100">
                          {amountsHidden ? "••••" : position.value_inr ? formatInr(position.value_inr) : "—"}
                        </p>
                        {!amountsHidden && percentDisplay(position.unrealized_pnl_pct) !== null ? (
                          <p className={`font-mono text-xs ${pnlColorClasses(position.unrealized_pnl_inr)}`}>
                            {withPercentSuffix(position.unrealized_pnl_pct ?? "")}
                          </p>
                        ) : null}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section
              aria-labelledby="recent-activity-heading"
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-center justify-between gap-3">
                <h3 id="recent-activity-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Recent activity
                </h3>
                <Link
                  href="/dashboard/activity"
                  className="text-xs font-medium text-blue-700 underline-offset-2 hover:underline dark:text-blue-300"
                >
                  View all activity
                </Link>
              </div>
              {transactionsRes.status === "loading" && !transactionsRes.data ? (
                <div className="mt-3 space-y-2">
                  <Skeleton className="h-10" />
                  <Skeleton className="h-10" />
                  <Skeleton className="h-10" />
                </div>
              ) : transactionsRes.status === "error" && !transactionsRes.data ? (
                <p className="mt-3 text-sm text-red-800 dark:text-red-300" role="alert">
                  Activity unavailable: {transactionsRes.error}{" "}
                  <button
                    type="button"
                    onClick={transactionsRes.reload}
                    className="font-medium underline underline-offset-2"
                  >
                    Retry
                  </button>
                </p>
              ) : recentTransactions.length === 0 ? (
                <p className="mt-3 text-sm text-slate-600 dark:text-slate-400">
                  No transactions recorded yet.
                </p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-100 dark:divide-slate-800">
                  {recentTransactions.map((transaction) => (
                    <li key={transaction.id} className="flex items-center justify-between gap-3 py-2.5">
                      <div className="flex min-w-0 items-center gap-2.5">
                        <TransactionTypeBadge type={transaction.transaction_type} />
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                            {transaction.symbol ?? transaction.instrument_name ?? "—"}
                          </p>
                          <p className="text-xs text-slate-600 dark:text-slate-400">
                            {formatDate(transaction.trade_date)}
                          </p>
                        </div>
                      </div>
                      <p className="shrink-0 font-mono text-sm font-semibold text-slate-900 dark:text-slate-100">
                        {amountsHidden
                          ? "••••"
                          : transaction.net_amount !== null
                            ? `${formatDecimal(transaction.net_amount)} ${transaction.currency}`
                            : "—"}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </>
      ) : null}

      {/* Onboarding empty state */}
      {isEmpty ? (
        <EmptyState
          title="No positions to value yet"
          description="Add your first investment and D-worth will start tracking value, P&L and allocation from recorded market data."
          action={
            <button
              type="button"
              onClick={openAddInvestment}
              className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
            >
              <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
                <path d="M10.75 4.75a.75.75 0 0 0-1.5 0v4.5h-4.5a.75.75 0 0 0 0 1.5h4.5v4.5a.75.75 0 0 0 1.5 0v-4.5h4.5a.75.75 0 0 0 0-1.5h-4.5v-4.5Z" />
              </svg>
              Add your first investment
            </button>
          }
        />
      ) : null}

      {isEmpty ? (
        <section
          aria-labelledby="onboarding-heading"
          className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <h2 id="onboarding-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            How D-worth works
          </h2>
          <ol className="mt-3 grid gap-4 text-sm sm:grid-cols-3">
            <li className="rounded-lg bg-slate-50 p-4 dark:bg-slate-800">
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-blue-600 text-xs font-bold text-white">1</span>
              <p className="mt-2 font-medium text-slate-900 dark:text-slate-100">Search the catalog</p>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                Indian stocks & ETFs (EOD), US stocks & ETFs, or AMFI mutual funds — no broker
                connection needed.
              </p>
            </li>
            <li className="rounded-lg bg-slate-50 p-4 dark:bg-slate-800">
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-blue-600 text-xs font-bold text-white">2</span>
              <p className="mt-2 font-medium text-slate-900 dark:text-slate-100">Confirm quantity & date</p>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                Prices come from recorded market data with the actual price date shown — holidays
                use the prior session. Enter your own price any time.
              </p>
            </li>
            <li className="rounded-lg bg-slate-50 p-4 dark:bg-slate-800">
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-blue-600 text-xs font-bold text-white">3</span>
              <p className="mt-2 font-medium text-slate-900 dark:text-slate-100">Track here</p>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                Value, P&L, allocation and history update on this dashboard. Cash, gold and FDs fit
                under Connections → Manual valuations.
              </p>
            </li>
          </ol>
        </section>
      ) : null}
    </div>
  );
}