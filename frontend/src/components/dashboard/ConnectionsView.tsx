"use client";

import { useCallback } from "react";

import { useDashboard } from "@/components/dashboard/DashboardContext";
import { ImportCsvPanel } from "@/components/dashboard/ImportCsvPanel";
import { RefreshPricesButton } from "@/components/dashboard/RefreshPricesButton";
import { AccountsPanel } from "@/components/AccountsPanel";
import { ManualValuationsPanel } from "@/components/ManualValuationsPanel";
import { SyncPanel } from "@/components/SyncPanel";
import { AsOfTimestamp, FreshnessBadge } from "@/components/provenance";
import { ErrorState, Notice, Skeleton } from "@/components/ui/States";
import {
  getMarketStatus,
  listAccounts,
  listManualValuations,
  listPortfolios,
  listProviderAccountLinks,
  listSyncRuns,
} from "@/lib/api";
import { formatDateTime, humanize, utcToday } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";
import type { MarketProviderStatusOut } from "@/lib/types";

const PROVIDER_STATUS_STYLES: Record<string, string> = {
  available:
    "bg-emerald-100 text-emerald-900 ring-emerald-700/20 dark:bg-emerald-900 dark:text-emerald-200 dark:ring-emerald-700/40",
  keyless:
    "bg-sky-100 text-sky-900 ring-sky-700/20 dark:bg-sky-900 dark:text-sky-200 dark:ring-sky-700/40",
  unconfigured:
    "bg-slate-100 text-slate-700 ring-slate-700/20 dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-600/40",
  error: "bg-red-100 text-red-900 ring-red-700/20 dark:bg-red-900 dark:text-red-200 dark:ring-red-700/40",
};

function ProviderStatusCard({ provider }: { provider: MarketProviderStatusOut }) {
  const styles =
    PROVIDER_STATUS_STYLES[provider.status] ??
    "bg-slate-100 text-slate-800 ring-slate-700/20 dark:bg-slate-800 dark:text-slate-200";
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{provider.name}</h3>
        <span
          className={`inline-flex shrink-0 items-center rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ring-inset ${styles}`}
        >
          {humanize(provider.status)}
        </span>
      </div>
      <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
        {provider.markets.length > 0 ? provider.markets.map(humanize).join(" · ") : "Markets not reported"}
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {provider.freshness ? <FreshnessBadge freshness={provider.freshness} /> : null}
        {provider.data_as_of ? (
          <AsOfTimestamp asOf={provider.data_as_of} label="Data as of" />
        ) : null}
      </div>
      {provider.detail ? (
        <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">{provider.detail}</p>
      ) : null}
    </div>
  );
}

/** Connections & data: market-data providers, accounts, manual valuations, sync. */
export function ConnectionsView() {
  const { dataVersion, bumpDataVersion, handleUnauthorized, fixtureMode } = useDashboard();

  // The fetchers close over nothing that changes; useApiResource refetches
  // whenever its deps ([dataVersion]) change.
  const marketRes = useApiResource(
    useCallback((signal: AbortSignal) => getMarketStatus(signal), []),
    [dataVersion],
  );
  const portfoliosRes = useApiResource(
    useCallback((signal: AbortSignal) => listPortfolios(signal), []),
    [dataVersion],
  );
  const accountsRes = useApiResource(
    useCallback((signal: AbortSignal) => listAccounts(signal), []),
    [dataVersion],
  );
  const linksRes = useApiResource(
    useCallback((signal: AbortSignal) => listProviderAccountLinks(signal), []),
    [dataVersion],
  );
  const valuationsRes = useApiResource(
    useCallback((signal: AbortSignal) => listManualValuations({ status: "all", signal }), []),
    [dataVersion],
  );
  const syncRunsRes = useApiResource(
    useCallback((signal: AbortSignal) => listSyncRuns(signal), []),
    [dataVersion],
  );

  const refreshReference = useCallback(async () => {
    bumpDataVersion();
  }, [bumpDataVersion]);

  const referenceResources = [portfoliosRes, accountsRes, linksRes, valuationsRes, syncRunsRes];
  const referenceLoading = referenceResources.some(
    (resource) => resource.status === "loading" && !resource.data,
  );
  const referenceError = referenceResources.find(
    (resource) => resource.status === "error" && !resource.data,
  );
  const market = marketRes.data;

  return (
    <div className="space-y-10">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Connections &amp; data
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Market-data sources, portfolios, accounts and manual valuations. API keys live only in
          server configuration and are never shown here.
        </p>
      </div>

      {/* Market data providers */}
      <section aria-labelledby="market-data-heading" className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 id="market-data-heading" className="text-lg font-semibold text-slate-900 dark:text-slate-100">
              Market data providers
            </h2>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              Indian prices are end-of-day (EOD) and never live. Refreshing fetches the latest
              recorded prices and FX rates from the configured providers.
            </p>
          </div>
          <RefreshPricesButton />
        </div>

        {marketRes.status === "error" && !market ? (
          <ErrorState
            title="Unable to load market data status"
            message={marketRes.error ?? "The market status could not be loaded."}
            onRetry={marketRes.reload}
          />
        ) : null}

        {marketRes.status === "loading" && !market ? (
          <div className="grid gap-4 sm:grid-cols-2" aria-busy="true">
            <Skeleton className="h-32" />
            <Skeleton className="h-32" />
            <Skeleton className="h-32" />
            <Skeleton className="h-32" />
          </div>
        ) : null}

        {market ? (
          <>
            {market.warnings.length > 0 ? (
              <Notice tone="warning" title="Market data warnings">
                <ul className="list-disc space-y-0.5 pl-4">
                  {market.warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              </Notice>
            ) : null}

            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {market.providers.map((provider) => (
                <ProviderStatusCard key={provider.code} provider={provider} />
              ))}
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Indian instrument catalog
                </h3>
                <p className="mt-1 text-sm text-slate-700 dark:text-slate-300">
                  {market.catalog.in_count.toLocaleString("en-IN")} stocks &amp; ETFs
                </p>
                {market.catalog.in_as_of ? (
                  <AsOfTimestamp asOf={market.catalog.in_as_of} label="Catalog as of" className="mt-1 block" />
                ) : (
                  <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">Catalog date not reported</p>
                )}
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Mutual fund catalog (AMFI)
                </h3>
                <p className="mt-1 text-sm text-slate-700 dark:text-slate-300">
                  {market.catalog.mf_count.toLocaleString("en-IN")} schemes
                </p>
                {market.catalog.mf_as_of ? (
                  <AsOfTimestamp asOf={market.catalog.mf_as_of} label="NAV as of" className="mt-1 block" />
                ) : (
                  <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">NAV date not reported</p>
                )}
              </div>
            </div>

            <p className="text-xs text-slate-600 dark:text-slate-400">
              Status generated {formatDateTime(market.generated_at)}
              {market.last_refresh_at
                ? ` · last refresh ${formatDateTime(market.last_refresh_at)}`
                : " · no refresh run yet"}
            </p>
          </>
        ) : null}
      </section>

      {/* Bulk CSV portfolio import (Zerodha, Groww, INDmoney, Binance, Generic) */}
      <ImportCsvPanel />

      {/* Portfolios & accounts */}
      <section aria-labelledby="accounts-section-heading" className="space-y-4">
        <h2 id="accounts-section-heading" className="sr-only">
          Portfolios and accounts
        </h2>
        {referenceLoading ? (
          <div className="space-y-3" aria-busy="true">
            <Skeleton className="h-10 w-64" />
            <Skeleton className="h-64" />
          </div>
        ) : null}
        {referenceError ? (
          <ErrorState
            title="Unable to load portfolios and accounts"
            message={referenceError.error ?? "Request failed. Please try again."}
            onRetry={() => {
              for (const resource of referenceResources) resource.reload();
              marketRes.reload();
            }}
          />
        ) : null}
        {portfoliosRes.data && accountsRes.data && linksRes.data ? (
          <AccountsPanel
            portfolios={portfoliosRes.data}
            accounts={accountsRes.data}
            providerLinks={linksRes.data}
            onChanged={refreshReference}
            onUnauthorized={handleUnauthorized}
          />
        ) : null}
      </section>

      {/* Manual valuations */}
      {valuationsRes.data ? (
        <ManualValuationsPanel
          accounts={accountsRes.data ?? []}
          manualValuations={valuationsRes.data}
          defaultDate={utcToday()}
          onChanged={refreshReference}
          onUnauthorized={handleUnauthorized}
        />
      ) : null}

      {/* Fixture sync — development tooling, de-emphasized */}
      {syncRunsRes.data ? (
        <SyncPanel
          fixtureMode={fixtureMode}
          syncRuns={syncRunsRes.data}
          onChanged={refreshReference}
          onUnauthorized={handleUnauthorized}
        />
      ) : null}
    </div>
  );
}