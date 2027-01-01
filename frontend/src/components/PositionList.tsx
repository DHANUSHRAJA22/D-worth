"use client";

import { useState } from "react";

import {
  AsOfTimestamp,
  FreshnessBadge,
  ManualBadge,
  SourceLabel,
  UnpricedWarning,
} from "@/components/provenance";
import { formatSignedInr, pnlColorClasses } from "@/components/dashboard/TransactionTypeBadge";
import {
  formatDecimal,
  formatInr,
  humanize,
  trimTrailingZeros,
} from "@/lib/format";
import type { PositionValuationOut } from "@/lib/types";

interface PositionListProps {
  positions: PositionValuationOut[];
  /** Hides amounts when the viewer enables privacy mode. */
  amountsHidden?: boolean;
}

function holdingLabel(source: string): string {
  if (source === "ledger") return "Ledger holdings";
  if (source === "snapshot") return "Snapshot holdings";
  if (source === "manual") return "Manual valuation";
  return humanize(source);
}

function priceKindLabel(kind: string): string {
  if (kind === "eod_close") return "EOD close";
  if (kind === "nav") return "NAV";
  return humanize(kind);
}

function positionKey(position: PositionValuationOut, index: number): string {
  return `${position.account_id}-${position.instrument_id ?? "manual"}-${index}`;
}

function HoldingIdentity({ position }: { position: PositionValuationOut }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="font-semibold text-slate-900 dark:text-slate-100">
        {position.symbol ?? position.instrument_name ?? "Manual balance"}
      </span>
      {position.is_manual ? <ManualBadge /> : null}
      {position.asset_class ? (
        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300">
          {humanize(position.asset_class)}
        </span>
      ) : null}
    </div>
  );
}

function PositionDetail({ position }: { position: PositionValuationOut }) {
  return (
    <div className="grid gap-4 rounded-lg bg-slate-50 p-4 text-sm dark:bg-slate-800/60 sm:grid-cols-2 lg:grid-cols-3">
      <div>
        <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-400">
          Holding
        </h4>
        <dl className="mt-1.5 space-y-1 text-xs text-slate-700 dark:text-slate-300">
          <div>
            <dt className="inline font-medium">Name: </dt>
            <dd className="inline">{position.instrument_name ?? "—"}</dd>
          </div>
          <div>
            <dt className="inline font-medium">Source: </dt>
            <dd className="inline">
              {holdingLabel(position.holding_source)}
              {position.holding_as_of ? ` (as of ${position.holding_as_of})` : ""}
            </dd>
          </div>
          <div>
            <dt className="inline font-medium">Account: </dt>
            <dd className="inline">
              {position.account_label} · {humanize(position.account_type)} ·{" "}
              {humanize(position.entry_mode)}
            </dd>
          </div>
          {position.is_user_entered ? (
            <div>
              <dt className="inline font-medium">Cost basis: </dt>
              <dd className="inline">User-entered transactions</dd>
            </div>
          ) : null}
          {position.manual_valuation_date ? (
            <div>
              <dt className="inline font-medium">Valued on: </dt>
              <dd className="inline">{position.manual_valuation_date}</dd>
            </div>
          ) : null}
        </dl>
      </div>

      <div>
        <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-400">
          Price provenance
        </h4>
        {position.price ? (
          <dl className="mt-1.5 space-y-1 text-xs text-slate-700 dark:text-slate-300">
            <div>
              <dt className="inline font-medium">Value: </dt>
              <dd className="inline font-mono">
                {formatDecimal(trimTrailingZeros(position.price.value))} {position.currency} ·{" "}
                {priceKindLabel(position.price.price_kind)}
              </dd>
            </div>
            <div>
              <dt className="inline font-medium">Source: </dt>
              <dd className="inline">{position.price.source}</dd>
            </div>
            <div>
              <dt className="inline font-medium">Freshness: </dt>
              <dd className="inline">{position.price.freshness}</dd>
            </div>
            <AsOfTimestamp asOf={position.price.as_of} label="As of" className="block" />
            <AsOfTimestamp asOf={position.price.fetched_at} label="Fetched" className="block" />
          </dl>
        ) : (
          <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-400">No price recorded.</p>
        )}
      </div>

      <div>
        <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-400">
          FX &amp; returns
        </h4>
        <dl className="mt-1.5 space-y-1 text-xs text-slate-700 dark:text-slate-300">
          {position.fx ? (
            <div>
              <dt className="inline font-medium">Rate: </dt>
              <dd className="inline font-mono">
                1 {position.fx.base_currency} = {formatDecimal(trimTrailingZeros(position.fx.rate))}{" "}
                {position.fx.quote_currency} · {position.fx.source} · {position.fx.freshness}
              </dd>
              <AsOfTimestamp asOf={position.fx.as_of} label="" className="block" />
            </div>
          ) : position.currency === "INR" ? (
            <div>FX not needed (INR position).</div>
          ) : (
            <div className="text-red-800 dark:text-red-300">No FX rate available.</div>
          )}
          {position.average_buy_price !== null && position.average_buy_price !== undefined ? (
            <div>
              <dt className="inline font-medium">Average buy: </dt>
              <dd className="inline font-mono">
                {formatDecimal(trimTrailingZeros(position.average_buy_price))} {position.currency}
              </dd>
            </div>
          ) : null}
          {position.cost_basis_inr !== null && position.cost_basis_inr !== undefined ? (
            <div>
              <dt className="inline font-medium">Cost basis: </dt>
              <dd className="inline font-mono">{formatInr(position.cost_basis_inr)}</dd>
            </div>
          ) : null}
          {position.realized_pnl_inr !== null && position.realized_pnl_inr !== undefined ? (
            <div>
              <dt className="inline font-medium">Realized P&amp;L: </dt>
              <dd className={`inline font-mono ${pnlColorClasses(position.realized_pnl_inr)}`}>
                {formatSignedInr(position.realized_pnl_inr)}
              </dd>
            </div>
          ) : null}
          {position.dividends_inr !== null && position.dividends_inr !== undefined ? (
            <div>
              <dt className="inline font-medium">Dividends: </dt>
              <dd className="inline font-mono">{formatInr(position.dividends_inr)}</dd>
            </div>
          ) : null}
        </dl>
      </div>
    </div>
  );
}

function PriceCell({ position }: { position: PositionValuationOut }) {
  if (position.price) {
    return (
      <div className="space-y-1">
        <p className="whitespace-nowrap font-medium text-slate-900 dark:text-slate-100">
          {formatDecimal(trimTrailingZeros(position.price.value))}{" "}
          <span className="text-xs font-normal text-slate-600 dark:text-slate-400">
            {position.currency} · {priceKindLabel(position.price.price_kind)}
          </span>
        </p>
        <div className="flex flex-wrap items-center gap-1.5">
          <FreshnessBadge freshness={position.price.freshness} />
          <SourceLabel source={position.price.source} />
        </div>
        <AsOfTimestamp asOf={position.price.as_of} className="block" />
      </div>
    );
  }
  if (position.is_manual) {
    return (
      <div className="space-y-1">
        <p className="font-medium text-slate-900 dark:text-slate-100">Manual valuation</p>
        {position.manual_valuation_date ? (
          <AsOfTimestamp asOf={position.manual_valuation_date} className="block" />
        ) : null}
      </div>
    );
  }
  return <span className="text-slate-500 dark:text-slate-400">No price recorded</span>;
}

/**
 * Read-only positions table (desktop) with card layout (mobile). Every value
 * shows its backend-computed provenance; the browser never recomputes money.
 */
export function PositionList({ positions, amountsHidden = false }: PositionListProps) {
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  function toggle(key: string) {
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(key)) {
        next.delete(key);
      } else {
        next.add(key);
      }
      return next;
    });
  }

  function mask(text: string): string {
    return amountsHidden ? "••••" : text;
  }

  if (positions.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-slate-300 bg-white px-4 py-6 text-sm text-slate-600 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400">
        No positions match the current filters.
      </p>
    );
  }

  if (amountsHidden) {
    return (
      <ul className="divide-y rounded-xl bg-white p-4 dark:bg-slate-900">
        {positions.map((position, index) => (
          <li className="py-2" key={positionKey(position, index)}>
            <HoldingIdentity position={position} />
          </li>
        ))}
      </ul>
    );
  }

  return (
    <>
      {/* Desktop table */}
      <div className="hidden overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900 md:block">
        <table className="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
          <caption className="sr-only">
            Positions with quantity, price, FX, value and provenance details
          </caption>
          <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
            <tr>
              <th scope="col" className="px-4 py-3">Holding</th>
              <th scope="col" className="px-4 py-3">Quantity</th>
              <th scope="col" className="px-4 py-3">Avg buy</th>
              <th scope="col" className="px-4 py-3">Price / NAV</th>
              <th scope="col" className="px-4 py-3 text-right">Invested</th>
              <th scope="col" className="px-4 py-3 text-right">Value (INR)</th>
              <th scope="col" className="px-4 py-3 text-right">Unrealized P&amp;L</th>
              <th scope="col" className="px-4 py-3">
                <span className="sr-only">Details</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {positions.map((position, index) => {
              const key = positionKey(position, index);
              const isExpanded = expanded.has(key);
              return (
                <FragmentRow
                  key={key}
                  position={position}
                  isExpanded={isExpanded}
                  detailId={`${key}-detail`}
                  onToggle={() => toggle(key)}
                  mask={mask}
                />
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Mobile cards */}
      <ul className="space-y-3 md:hidden">
        {positions.map((position, index) => {
          const key = positionKey(position, index);
          const isExpanded = expanded.has(key);
          return (
            <li
              key={key}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <HoldingIdentity position={position} />
                  <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                    {position.account_label}
                  </p>
                </div>
                <div className="shrink-0 text-right">
                  <p className="font-mono text-sm font-semibold text-slate-900 dark:text-slate-100">
                    {position.value_inr !== null ? mask(formatInr(position.value_inr)) : "Not included"}
                  </p>
                  {position.unrealized_pnl_inr !== null && position.unrealized_pnl_inr !== undefined ? (
                    <p className={`font-mono text-xs ${pnlColorClasses(position.unrealized_pnl_inr)}`}>
                      {formatSignedInr(position.unrealized_pnl_inr)}
                      {position.unrealized_pnl_pct !== null && position.unrealized_pnl_pct !== undefined
                        ? ` (${position.unrealized_pnl_pct}%)`
                        : ""}
                    </p>
                  ) : null}
                </div>
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
                <div>
                  <dt className="text-slate-600 dark:text-slate-400">Quantity</dt>
                  <dd className="font-medium text-slate-900 dark:text-slate-100">
                    {position.quantity !== null
                      ? formatDecimal(trimTrailingZeros(position.quantity))
                      : "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-600 dark:text-slate-400">Avg buy</dt>
                  <dd className="font-mono font-medium text-slate-900 dark:text-slate-100">
                    {position.average_buy_price !== null && position.average_buy_price !== undefined
                      ? `${formatDecimal(trimTrailingZeros(position.average_buy_price))} ${position.currency}`
                      : "—"}
                  </dd>
                </div>
              </dl>
              <div className="mt-3">
                <PriceCell position={position} />
              </div>
              <div className="mt-2">
                <UnpricedWarning
                  status={position.status}
                  warning={position.warning}
                  stale={position.is_stale}
                />
              </div>
              <button
                type="button"
                onClick={() => toggle(key)}
                aria-expanded={isExpanded}
                aria-controls={`${key}-detail-mobile`}
                className="mt-3 min-h-11 rounded-md border border-slate-300 px-3 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                {isExpanded ? "Hide details" : "Show details"}
              </button>
              {isExpanded ? (
                <div id={`${key}-detail-mobile`} className="mt-3">
                  <PositionDetail position={position} />
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
    </>
  );
}

function FragmentRow({
  position,
  isExpanded,
  detailId,
  onToggle,
  mask,
}: {
  position: PositionValuationOut;
  isExpanded: boolean;
  detailId: string;
  onToggle: () => void;
  mask: (text: string) => string;
}) {
  return (
    <>
      <tr className="align-top">
        <td className="max-w-xs px-4 py-4">
          <HoldingIdentity position={position} />
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            {position.account_label}
            {position.asset_class ? "" : position.holding_source ? ` · ${holdingLabel(position.holding_source)}` : ""}
          </p>
          {position.holding_as_of ? (
            <AsOfTimestamp
              asOf={position.holding_as_of}
              label={position.is_manual ? "Valued on" : "Holding as of"}
              className="mt-0.5 block"
            />
          ) : null}
        </td>
        <td className="whitespace-nowrap px-4 py-4 text-slate-900 dark:text-slate-100">
          {position.quantity !== null ? (
            <>
              {formatDecimal(trimTrailingZeros(position.quantity))}
              {position.quantity_unit ? (
                <span className="text-slate-600 dark:text-slate-400"> {position.quantity_unit}</span>
              ) : null}
            </>
          ) : (
            <span className="text-slate-500 dark:text-slate-400">—</span>
          )}
        </td>
        <td className="whitespace-nowrap px-4 py-4">
          {position.average_buy_price !== null && position.average_buy_price !== undefined ? (
            <span className="font-mono text-slate-900 dark:text-slate-100">
              {formatDecimal(trimTrailingZeros(position.average_buy_price))}{" "}
              <span className="font-sans text-xs text-slate-600 dark:text-slate-400">
                {position.currency}
              </span>
            </span>
          ) : (
            <span className="text-slate-500 dark:text-slate-400">—</span>
          )}
        </td>
        <td className="px-4 py-4">
          <PriceCell position={position} />
        </td>
        <td className="whitespace-nowrap px-4 py-4 text-right">
          {position.cost_basis_inr !== null && position.cost_basis_inr !== undefined ? (
            <span className="font-mono text-slate-900 dark:text-slate-100">
              {mask(formatInr(position.cost_basis_inr))}
            </span>
          ) : (
            <span className="text-slate-500 dark:text-slate-400">—</span>
          )}
        </td>
        <td className="whitespace-nowrap px-4 py-4 text-right">
          {position.value_inr !== null ? (
            <span className="font-semibold text-slate-900 dark:text-slate-100">
              {mask(formatInr(position.value_inr))}
            </span>
          ) : (
            <span className="font-medium text-red-800 dark:text-red-300">Not included</span>
          )}
          <div className="mt-1">
            <UnpricedWarning
              status={position.status}
              warning={position.warning}
              stale={position.is_stale}
              className="max-w-[16rem] whitespace-normal"
            />
          </div>
        </td>
        <td className="whitespace-nowrap px-4 py-4 text-right">
          {position.unrealized_pnl_inr !== null && position.unrealized_pnl_inr !== undefined ? (
            <div className={pnlColorClasses(position.unrealized_pnl_inr)}>
              <p className="font-mono font-semibold">
                {mask(formatSignedInr(position.unrealized_pnl_inr))}
              </p>
              {position.unrealized_pnl_pct !== null && position.unrealized_pnl_pct !== undefined ? (
                <p className="font-mono text-xs">{position.unrealized_pnl_pct}%</p>
              ) : null}
            </div>
          ) : (
            <span className="text-slate-500 dark:text-slate-400">—</span>
          )}
        </td>
        <td className="px-4 py-4">
          <button
            type="button"
            onClick={onToggle}
            aria-expanded={isExpanded}
            aria-controls={detailId}
            aria-label={`${isExpanded ? "Hide" : "Show"} details for ${position.symbol ?? position.instrument_name ?? position.account_label}`}
            className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-slate-300 text-slate-600 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 20 20"
              fill="currentColor"
              className={`h-4 w-4 transition-transform ${isExpanded ? "rotate-180" : ""}`}
            >
              <path
                fillRule="evenodd"
                d="M5.22 8.22a.75.75 0 0 1 1.06 0L10 11.94l3.72-3.72a.75.75 0 1 1 1.06 1.06l-4.25 4.25a.75.75 0 0 1-1.06 0L5.22 9.28a.75.75 0 0 1 0-1.06Z"
                clipRule="evenodd"
              />
            </svg>
          </button>
        </td>
      </tr>
      {isExpanded ? (
        <tr id={detailId}>
          <td colSpan={8} className="px-4 pb-4">
            <PositionDetail position={position} />
          </td>
        </tr>
      ) : null}
    </>
  );
}