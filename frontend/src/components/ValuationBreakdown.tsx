"use client";

import { formatInr } from "@/lib/format";
import type { AccountBreakdownOut, AssetClassBreakdownOut } from "@/lib/types";

interface ValuationBreakdownProps {
  byAssetClass: AssetClassBreakdownOut[];
  byAccount: AccountBreakdownOut[];
}

function formatLabel(value: string): string {
  return value
    .split("_")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function statusSummary(row: {
  manual_count: number;
  stale_count: number;
  unpriced_count: number;
  unconvertible_count: number;
  total_is_partial: boolean;
}): string {
  const parts: string[] = [];
  if (row.manual_count > 0) parts.push(`${row.manual_count} manual`);
  if (row.stale_count > 0) parts.push(`${row.stale_count} stale`);
  if (row.unpriced_count > 0) parts.push(`${row.unpriced_count} unpriced`);
  if (row.unconvertible_count > 0) parts.push(`${row.unconvertible_count} unconvertible`);
  if (row.total_is_partial) parts.push("partial");
  return parts.length > 0 ? parts.join(" · ") : "Complete";
}

/**
 * Server-computed INR breakdowns by asset class and account.
 * The browser formats returned decimal strings and performs no math.
 */
export function ValuationBreakdown({ byAssetClass, byAccount }: ValuationBreakdownProps) {
  if (byAssetClass.length === 0 && byAccount.length === 0) {
    return null;
  }

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {byAssetClass.length > 0 ? (
        <section
          aria-labelledby="asset-class-breakdown-heading"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
        >
          <h3 id="asset-class-breakdown-heading" className="text-sm font-semibold text-slate-900">
            By asset class
          </h3>
          <div className="mt-3 overflow-x-auto">
            <table
              className="w-full text-left text-sm"
              aria-label="Valuation breakdown by asset class"
            >
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-600">
                  <th className="pb-2 pr-3 font-medium">Asset class</th>
                  <th className="pb-2 pr-3 text-right font-medium">Value (INR)</th>
                  <th className="pb-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {byAssetClass.map((row) => (
                  <tr key={row.asset_class}>
                    <td className="py-2 pr-3 font-medium text-slate-900">
                      {formatLabel(row.asset_class)}
                      <span className="ml-1.5 text-xs font-normal text-slate-500">
                        ({row.position_count})
                      </span>
                    </td>
                    <td className="py-2 pr-3 text-right font-mono text-slate-900">
                      {formatInr(row.total_inr)}
                    </td>
                    <td className="py-2 text-xs text-slate-600">{statusSummary(row)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {byAccount.length > 0 ? (
        <section
          aria-labelledby="account-breakdown-heading"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
        >
          <h3 id="account-breakdown-heading" className="text-sm font-semibold text-slate-900">
            By account
          </h3>
          <div className="mt-3 overflow-x-auto">
            <table
              className="w-full text-left text-sm"
              aria-label="Valuation breakdown by account"
            >
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-600">
                  <th className="pb-2 pr-3 font-medium">Account</th>
                  <th className="pb-2 pr-3 text-right font-medium">Value (INR)</th>
                  <th className="pb-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {byAccount.map((row) => (
                  <tr key={row.account_id}>
                    <td className="py-2 pr-3 font-medium text-slate-900">
                      {row.account_label}
                      <span className="ml-1.5 text-xs font-normal text-slate-500">
                        {formatLabel(row.entry_mode)}
                      </span>
                    </td>
                    <td className="py-2 pr-3 text-right font-mono text-slate-900">
                      {formatInr(row.total_inr)}
                    </td>
                    <td className="py-2 text-xs text-slate-600">{statusSummary(row)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}
    </div>
  );
}
