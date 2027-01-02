"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { CardCatcherFooter } from "@/components/cards/CardCatcherFooter";
import { CardCatcherHeader } from "@/components/cards/CardCatcherHeader";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { listCardOwners } from "@/lib/api";
import { networkLabel, resolveCardImage } from "@/lib/cardImages";
import type { OwnerDirectoryEntry } from "@/lib/types";

export default function FriendsCardsPage() {
  const [owners, setOwners] = useState<OwnerDirectoryEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [ownershipFilter, setOwnershipFilter] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listCardOwners({
        search: search || undefined,
        ownership_type: ownershipFilter || undefined,
      });
      setOwners(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load directory.");
    } finally {
      setLoading(false);
    }
  }, [search, ownershipFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <div>
      <CardCatcherHeader />

      <div className="mb-6 flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900 sm:flex-row">
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search friend name, bank, or card..."
          className="flex-1 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
        />
        <select
          value={ownershipFilter}
          onChange={(e) => setOwnershipFilter(e.target.value)}
          aria-label="Filter ownership"
          className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
        >
          <option value="">All owners</option>
          <option value="friend">Friends only</option>
          <option value="mine">My cards only</option>
        </select>
      </div>

      {loading ? (
        <LoadingState label="Loading circle directory…" />
      ) : error ? (
        <ErrorState
          title="Could not load directory"
          message={error}
          onRetry={() => void loadData()}
        />
      ) : owners.length === 0 ? (
        <EmptyState
          title="No owners in your circle yet"
          description="Add cards under All Cards and choose 'Friend's Card' to build your shared directory."
        />
      ) : (
        <div className="space-y-6">
          {owners.map((entry) => (
            <section
              key={`${entry.ownership_type}-${entry.owner_name}`}
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3 dark:border-slate-800">
                <div className="flex items-center gap-2.5">
                  <span className="flex h-9 w-9 items-center justify-center rounded-full bg-blue-600 text-xs font-bold text-white">
                    {entry.owner_name.slice(0, 2).toUpperCase()}
                  </span>
                  <div>
                    <h2 className="text-base font-semibold text-slate-900 dark:text-slate-50">
                      {entry.owner_name}
                    </h2>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      {entry.card_count} {entry.card_count === 1 ? "card" : "cards"} ·{" "}
                      {entry.offer_count} {entry.offer_count === 1 ? "offer" : "offers"}
                    </p>
                  </div>
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                    entry.ownership_type === "mine"
                      ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200"
                      : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200"
                  }`}
                >
                  {entry.ownership_type === "mine" ? "Mine" : "Friend"}
                </span>
              </div>

              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {entry.cards.map((card) => (
                  <Link
                    key={card.id}
                    href={`/dashboard/cards/${card.id}`}
                    className="flex items-center gap-3 rounded-lg border border-slate-200 p-3 transition-colors hover:border-blue-300 hover:bg-slate-50 dark:border-slate-800 dark:hover:border-blue-700 dark:hover:bg-slate-800/60"
                  >
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={resolveCardImage(card.bank_name, card.card_name, card.card_image_path)}
                      alt={`${card.bank_name} ${card.card_name}`}
                      className="h-12 w-[76px] shrink-0 rounded-md object-cover shadow-sm"
                    />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                        {card.bank_name}
                      </p>
                      <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-50">
                        {card.card_name}
                      </p>
                      <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                        {card.card_type.toUpperCase()} · {networkLabel(card.card_network)} ·{" "}
                        {card.offers.length} {card.offers.length === 1 ? "offer" : "offers"}
                      </p>
                    </div>
                  </Link>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}

      <CardCatcherFooter />
    </div>
  );
}
