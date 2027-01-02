"use client";

import { useCallback, useEffect, useState } from "react";

import { CardCatcherFooter } from "@/components/cards/CardCatcherFooter";
import { CardCatcherHeader } from "@/components/cards/CardCatcherHeader";
import { CardFormModal } from "@/components/cards/CardFormModal";
import { CardVisualTile } from "@/components/cards/CardVisualTile";
import { EmptyState, ErrorState, LoadingState, Skeleton } from "@/components/ui/States";
import { getCardSummary, listCards, loadSampleCards } from "@/lib/api";
import type { CardOut, CardSummaryOut } from "@/lib/types";

export default function CardCatcherPage() {
  const [summary, setSummary] = useState<CardSummaryOut | null>(null);
  const [cards, setCards] = useState<CardOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [loadingSample, setLoadingSample] = useState(false);

  const [search, setSearch] = useState("");
  const [cardType, setCardType] = useState("");
  const [bankName, setBankName] = useState("");
  const [network, setNetwork] = useState("");
  const [ownerName, setOwnerName] = useState("");
  const [sort, setSort] = useState("recent");

  const hasFilters = Boolean(
    search || cardType || bankName || network || ownerName || sort !== "recent",
  );

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sum, list] = await Promise.all([
        getCardSummary(),
        listCards({
          search: search || undefined,
          card_type: cardType || undefined,
          bank_name: bankName || undefined,
          card_network: network || undefined,
          owner_name: ownerName || undefined,
          sort,
        }),
      ]);
      setSummary(sum);
      setCards(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load cards.");
    } finally {
      setLoading(false);
    }
  }, [search, cardType, bankName, network, ownerName, sort]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleLoadSample() {
    setLoadingSample(true);
    setError(null);
    try {
      await loadSampleCards();
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sample data.");
    } finally {
      setLoadingSample(false);
    }
  }

  function clearFilters() {
    setSearch("");
    setCardType("");
    setBankName("");
    setNetwork("");
    setOwnerName("");
    setSort("recent");
  }

  const metrics = [
    { label: "Total cards", value: summary?.total_cards },
    { label: "Credit", value: summary?.credit_cards },
    { label: "Debit", value: summary?.debit_cards },
    { label: "Owners", value: summary?.owner_count },
    {
      label: "Benefits & offers",
      value: summary?.total_benefits_and_offers ?? summary?.active_offers,
    },
  ];

  return (
    <div>
      <CardCatcherHeader
        action={
          <button
            type="button"
            onClick={() => setShowAdd(true)}
            className="inline-flex min-h-10 items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white shadow-sm transition-colors hover:bg-blue-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600"
          >
            Add card
          </button>
        }
      />

      {/* Active offers & benefits total */}
      <dl className="mb-6 grid grid-cols-2 divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900 sm:grid-cols-5 sm:divide-x sm:divide-y-0">
        {metrics.map((m) => (
          <div key={m.label} className="px-4 py-3.5">
            <dt className="text-xs text-slate-500 dark:text-slate-400">{m.label}</dt>
            <dd className="mt-1 text-xl font-semibold tabular-nums text-slate-900 dark:text-slate-50">
              {summary === null ? <Skeleton className="h-6 w-8" /> : m.value ?? 0}
            </dd>
          </div>
        ))}
      </dl>

      {/* Single-row filter bar on desktop */}
      <div className="mb-6 flex flex-col gap-2.5 lg:flex-row lg:items-center">
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search bank, card, or owner"
          className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
        />
        <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap lg:flex-nowrap">
          <select
            value={cardType}
            onChange={(e) => setCardType(e.target.value)}
            aria-label="Filter by card type"
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          >
            <option value="">All types</option>
            <option value="credit">Credit</option>
            <option value="debit">Debit</option>
          </select>
          <select
            value={bankName}
            onChange={(e) => setBankName(e.target.value)}
            aria-label="Filter by bank"
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          >
            <option value="">All banks</option>
            {(summary?.banks ?? []).map((b) => (
              <option key={b} value={b}>
                {b}
              </option>
            ))}
          </select>
          <select
            value={network}
            onChange={(e) => setNetwork(e.target.value)}
            aria-label="Filter by network"
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          >
            <option value="">All networks</option>
            <option value="visa">Visa</option>
            <option value="mastercard">Mastercard</option>
            <option value="rupay">RuPay</option>
            <option value="amex">American Express</option>
            <option value="other">Other</option>
          </select>
          <select
            value={ownerName}
            onChange={(e) => setOwnerName(e.target.value)}
            aria-label="Filter by owner"
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          >
            <option value="">All owners</option>
            {(summary?.owners ?? []).map((o) => (
              <option key={o} value={o}>
                {o}
              </option>
            ))}
          </select>
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value)}
            aria-label="Sort cards"
            className="col-span-2 rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 sm:col-span-1"
          >
            <option value="recent">Recent</option>
            <option value="alpha">A–Z</option>
            <option value="bank">By bank</option>
          </select>
        </div>
      </div>

      {hasFilters ? (
        <div className="mb-4 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
          <span>Showing {cards.length} matching {cards.length === 1 ? "card" : "cards"}</span>
          <button
            type="button"
            onClick={clearFilters}
            className="font-medium text-blue-600 hover:underline dark:text-blue-400"
          >
            Clear filters
          </button>
        </div>
      ) : null}

      {loading ? (
        <LoadingState label="Loading cards…" />
      ) : error ? (
        <ErrorState
          title="Could not load cards"
          message={error}
          onRetry={() => void loadData()}
        />
      ) : cards.length === 0 ? (
        hasFilters ? (
          <EmptyState
            title="No matching cards"
            description="Try adjusting or clearing your search and filters."
            action={
              <button
                type="button"
                onClick={clearFilters}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              >
                Clear filters
              </button>
            }
          />
        ) : (
          <EmptyState
            title="No cards added yet"
            description="Search the card catalogue or add a debit card manually to start tracking benefits."
            action={
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => setShowAdd(true)}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
                >
                  Add card
                </button>
                <button
                  type="button"
                  onClick={() => void handleLoadSample()}
                  disabled={loadingSample}
                  className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                >
                  {loadingSample ? "Loading…" : "Load sample cards"}
                </button>
              </div>
            }
          />
        )
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {cards.map((card) => (
            <CardVisualTile key={card.id} card={card} />
          ))}
        </div>
      )}

      <CardCatcherFooter />

      {showAdd ? (
        <CardFormModal
          onClose={() => setShowAdd(false)}
          onSaved={() => void loadData()}
        />
      ) : null}
    </div>
  );
}
