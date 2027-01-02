"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { CardCatcherFooter } from "@/components/cards/CardCatcherFooter";
import { CardCatcherHeader } from "@/components/cards/CardCatcherHeader";
import { EmptyState, ErrorState } from "@/components/ui/States";
import { findBestCards } from "@/lib/api";
import {
  formatCardTitle,
  formatInrAmount,
  OFFER_CATEGORIES,
  resolveCardImage,
} from "@/lib/cardImages";
import type { CardFinderResponse, FinderEligibility } from "@/lib/types";

const BADGE_STYLE: Record<FinderEligibility, { label: string; className: string }> = {
  calculated: {
    label: "Calculated from offer rule",
    className: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  },
  verify_eligibility: {
    label: "Verify eligibility",
    className: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200",
  },
  below_minimum: {
    label: "Below minimum spend",
    className: "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
  },
  expired: {
    label: "Expired / Inactive",
    className: "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-200",
  },
};

export default function FindBestCardPage() {
  const [category, setCategory] = useState<string>("Dining");
  const [merchant, setMerchant] = useState("");
  const [amount, setAmount] = useState("2000");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<CardFinderResponse | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const num = Number(amount);
    if (!amount || Number.isNaN(num) || num <= 0) {
      setError("Enter a valid spend amount greater than 0.");
      return;
    }
    setLoading(true);
    try {
      const res = await findBestCards({
        category: category || null,
        merchant: merchant.trim() || null,
        amount,
      });
      setResponse(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to calculate best card.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <CardCatcherHeader />

      <form
        onSubmit={(e) => void handleSubmit(e)}
        className="mb-6 grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:grid-cols-4"
      >
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
            Category
          </label>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
          >
            <option value="">Any category</option>
            {OFFER_CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
            Merchant / Platform
          </label>
          <input
            value={merchant}
            onChange={(e) => setMerchant(e.target.value)}
            placeholder="e.g. Swiggy, Amazon"
            className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
          />
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
            Spend amount (₹)
          </label>
          <input
            type="number"
            min="1"
            step="0.01"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            required
            className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
          />
        </div>

        <div className="flex items-end">
          <button
            type="submit"
            disabled={loading}
            className="min-h-10 w-full rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
          >
            {loading ? "Comparing…" : "Find best card"}
          </button>
        </div>
      </form>

      {error ? (
        <ErrorState title="Calculation failed" message={error} />
      ) : response === null ? (
        <EmptyState
          title="Compare offers before you pay"
          description="Select a category, optional merchant, and spend amount to rank matching cards from your collection and your circle."
        />
      ) : response.results.length === 0 ? (
        <EmptyState
          title="No matching offers found"
          description="No cards have a manually configured offer matching that category or merchant. Add offers under Offers & Benefits."
        />
      ) : (
        <div className="space-y-3">
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Showing {response.results.length} matching{" "}
            {response.results.length === 1 ? "offer" : "offers"} for{" "}
            <span className="font-semibold text-slate-700 dark:text-slate-200">
              {formatInrAmount(response.amount)}
            </span>
            . Results are based strictly on manually entered offer rules; verify issuer terms before transacting.
          </p>

          {response.results.map((item, idx) => {
            const badge = BADGE_STYLE[item.eligibility];
            return (
              <article
                key={`${item.card.id}-${item.offer.id}-${idx}`}
                className="flex flex-col gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:flex-row sm:items-center"
              >
                <Link href={`/dashboard/cards/${item.card.id}`} className="shrink-0">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={resolveCardImage(
                      item.card.bank_name,
                      item.card.card_name,
                      item.card.card_image_path,
                    )}
                    alt={`${item.card.bank_name} ${item.card.card_name}`}
                    className="h-20 w-[127px] rounded-lg object-cover shadow"
                  />
                </Link>

                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${badge.className}`}>
                      {badge.label}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                        item.source === "catalogue_benefit"
                          ? "bg-blue-50 text-blue-700 dark:bg-blue-950/70 dark:text-blue-300"
                          : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                      }`}
                    >
                      {item.source === "catalogue_benefit" ? "Card benefit" : "Saved promo"}
                    </span>
                    <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
                      Owner: <span className="text-slate-800 dark:text-slate-200">{item.card.owner_name}</span>
                    </span>
                  </div>

                  <h3 className="mt-1.5 text-base font-semibold text-slate-900 dark:text-slate-50">
                    {formatCardTitle(item.card.bank_name, item.card.card_name)} — {item.offer.title}
                  </h3>
                  <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
                    {item.reason}
                  </p>
                  {item.offer.usage_cap || item.offer.eligible_platforms ? (
                    <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                      {[
                        item.offer.eligible_platforms ? `Platforms: ${item.offer.eligible_platforms}` : null,
                        item.offer.usage_cap ? `Cap: ${item.offer.usage_cap}` : null,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </p>
                  ) : null}
                </div>

                <div className="shrink-0 sm:text-right">
                  <p className="text-xs text-slate-500 dark:text-slate-400">Expected benefit</p>
                  <p className="text-xl font-bold tabular-nums text-emerald-600 dark:text-emerald-400">
                    {item.expected_benefit !== null
                      ? formatInrAmount(item.expected_benefit)
                      : "—"}
                  </p>
                  {item.offer.max_benefit_amount ? (
                    <p className="text-[11px] text-slate-500 dark:text-slate-400">
                      Max {formatInrAmount(item.offer.max_benefit_amount)}
                    </p>
                  ) : null}
                </div>
              </article>
            );
          })}
        </div>
      )}

      <CardCatcherFooter />
    </div>
  );
}
