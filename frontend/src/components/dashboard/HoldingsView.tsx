"use client";

import { useCallback, useMemo, useState } from "react";

import { AllocationChart } from "@/components/AllocationChart";
import { useDashboard } from "@/components/dashboard/DashboardContext";
import { ValuationBreakdown } from "@/components/ValuationBreakdown";
import { PositionList } from "@/components/PositionList";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/States";
import { getValuation } from "@/lib/api";
import { formatInr, humanize } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";
import type { PositionValuationOut } from "@/lib/types";

type SortKey = "value-desc" | "value-asc" | "pnl-desc" | "pnl-asc" | "name" | "quantity-desc";

const SORT_OPTIONS: Array<{ value: SortKey; label: string }> = [
  { value: "value-desc", label: "Value: high to low" },
  { value: "value-asc", label: "Value: low to high" },
  { value: "pnl-desc", label: "P&L: best first" },
  { value: "pnl-asc", label: "P&L: worst first" },
  { value: "name", label: "Name: A to Z" },
  { value: "quantity-desc", label: "Quantity: high to low" },
];

/** Display-only ordering; never recomputes any financial value. */
function sortPositions(positions: PositionValuationOut[], sortKey: SortKey): PositionValuationOut[] {
  const sorted = [...positions];
  switch (sortKey) {
    case "value-desc":
      return sorted.sort((a, b) => Number(b.value_inr ?? "-1") - Number(a.value_inr ?? "-1"));
    case "value-asc":
      return sorted.sort((a, b) => Number(a.value_inr ?? "1e30") - Number(b.value_inr ?? "1e30"));
    case "pnl-desc":
      return sorted.sort((a, b) => Number(b.unrealized_pnl_inr ?? "-1e30") - Number(a.unrealized_pnl_inr ?? "-1e30"));
    case "pnl-asc":
      return sorted.sort((a, b) => Number(a.unrealized_pnl_inr ?? "1e30") - Number(b.unrealized_pnl_inr ?? "1e30"));
    case "name":
      return sorted.sort((a, b) =>
        (a.symbol ?? a.instrument_name ?? a.account_label).localeCompare(
          b.symbol ?? b.instrument_name ?? b.account_label,
        ),
      );
    case "quantity-desc":
      return sorted.sort((a, b) => Number(b.quantity ?? "-1") - Number(a.quantity ?? "-1"));
    default:
      return sorted;
  }
}

/** Holdings: filterable, sortable positions with full provenance detail. */
export function HoldingsView() {
  const { dataVersion, openAddInvestment } = useDashboard();
  const [search, setSearch] = useState("");
  const [assetFilter, setAssetFilter] = useState("");
  const [accountFilter, setAccountFilter] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("value-desc");
  const { amountsHidden, setAmountsHidden } = useDashboard();

  // The fetcher closes over nothing that changes; useApiResource refetches
  // whenever its deps ([dataVersion]) change.
  const valuationRes = useApiResource(
    useCallback((signal: AbortSignal) => getValuation({ signal }), []),
    [dataVersion],
  );

  const valuation = valuationRes.data;
  const positions = useMemo(() => valuation?.positions ?? [], [valuation]);

  const assetClasses = useMemo(
    () => Array.from(new Set(positions.map((p) => p.asset_class).filter((v): v is string => Boolean(v)))).sort(),
    [positions],
  );
  const accountLabels = useMemo(
    () => Array.from(new Set(positions.map((p) => p.account_label))).sort(),
    [positions],
  );

  const visiblePositions = useMemo(() => {
    const term = search.trim().toLowerCase();
    const filtered = positions.filter((position) => {
      if (assetFilter && position.asset_class !== assetFilter) return false;
      if (accountFilter && position.account_label !== accountFilter) return false;
      if (!term) return true;
      const haystack = [
        position.symbol ?? "",
        position.instrument_name ?? "",
        position.account_label ?? "",
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(term);
    });
    return sortPositions(filtered, sortKey);
  }, [positions, search, assetFilter, accountFilter, sortKey]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
            Holdings
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Every position with its recorded price, provenance and backend-computed P&amp;L.
            Filters and sorting are display-only.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setAmountsHidden((value) => !value)}
          aria-pressed={amountsHidden}
          className="min-h-11 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
        >
          {amountsHidden ? "Show amounts" : "Hide amounts"}
        </button>
      </div>

      {valuationRes.status === "error" && !valuation ? (
        <ErrorState
          title="Unable to load holdings"
          message={valuationRes.error ?? "The valuation could not be loaded."}
          onRetry={valuationRes.reload}
        />
      ) : null}

      {valuationRes.status === "loading" && !valuation ? (
        <div className="space-y-4" aria-busy="true">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-72 w-full" />
        </div>
      ) : null}

      {valuation ? (
        <>
          {/* Summary chips */}
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-full bg-white px-3 py-1.5 font-medium text-slate-800 shadow-sm ring-1 ring-slate-200 dark:bg-slate-900 dark:text-slate-200 dark:ring-slate-800">
              {positions.length} {positions.length === 1 ? "position" : "positions"}
            </span>
            <span className="rounded-full bg-white px-3 py-1.5 font-medium text-slate-800 shadow-sm ring-1 ring-slate-200 dark:bg-slate-900 dark:text-slate-200 dark:ring-slate-800">
              Total {amountsHidden ? "••••" : formatInr(valuation.total_inr)}
              {valuation.total_is_partial ? " (partial)" : ""}
            </span>
            {valuation.stale_count > 0 ? (
              <span className="rounded-full bg-amber-100 px-3 py-1.5 font-semibold text-amber-900 dark:bg-amber-900 dark:text-amber-100">
                {valuation.stale_count} stale
              </span>
            ) : null}
            {valuation.unpriced_count > 0 ? (
              <span className="rounded-full bg-red-100 px-3 py-1.5 font-semibold text-red-900 dark:bg-red-900 dark:text-red-100">
                {valuation.unpriced_count} unpriced
              </span>
            ) : null}
            {valuation.unconvertible_count > 0 ? (
              <span className="rounded-full bg-red-100 px-3 py-1.5 font-semibold text-red-900 dark:bg-red-900 dark:text-red-100">
                {valuation.unconvertible_count} unconvertible
              </span>
            ) : null}
            {valuationRes.refreshing ? (
              <span className="text-slate-500 dark:text-slate-400" role="status">
                Refreshing…
              </span>
            ) : null}
          </div>

          {positions.length === 0 ? (
            <EmptyState
              title="No positions to value yet"
              description="Add an investment to start tracking holdings, provenance and P&L."
              action={
                <button
                  type="button"
                  onClick={openAddInvestment}
                  className="min-h-11 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
                >
                  Add investment
                </button>
              }
            />
          ) : (
            <>
              {/* Toolbar */}
              <div className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                <div className="min-w-[12rem] flex-1">
                  <label htmlFor="holdings-search" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Search
                  </label>
                  <input
                    id="holdings-search"
                    type="search"
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="Symbol, name or account…"
                    className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  />
                </div>
                <div>
                  <label htmlFor="holdings-asset" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Asset class
                  </label>
                  <select
                    id="holdings-asset"
                    value={assetFilter}
                    onChange={(event) => setAssetFilter(event.target.value)}
                    className="mt-1 block rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  >
                    <option value="">All</option>
                    {assetClasses.map((assetClass) => (
                      <option key={assetClass} value={assetClass}>
                        {humanize(assetClass)}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="holdings-account" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Account
                  </label>
                  <select
                    id="holdings-account"
                    value={accountFilter}
                    onChange={(event) => setAccountFilter(event.target.value)}
                    className="mt-1 block rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  >
                    <option value="">All</option>
                    {accountLabels.map((label) => (
                      <option key={label} value={label}>
                        {label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="holdings-sort" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Sort by
                  </label>
                  <select
                    id="holdings-sort"
                    value={sortKey}
                    onChange={(event) => setSortKey(event.target.value as SortKey)}
                    className="mt-1 block rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  >
                    {SORT_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {!amountsHidden && <AllocationChart rows={valuation.by_asset_class ?? []} />}

              <PositionList positions={visiblePositions} amountsHidden={amountsHidden} />

              {!amountsHidden && <ValuationBreakdown
                byAssetClass={valuation.by_asset_class ?? []}
                byAccount={valuation.by_account ?? []}
              />}
            </>
          )}
        </>
      ) : null}
    </div>
  );
}