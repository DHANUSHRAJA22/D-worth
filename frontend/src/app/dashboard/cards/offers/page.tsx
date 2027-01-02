"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { CardCatcherFooter } from "@/components/cards/CardCatcherFooter";
import { CardCatcherHeader } from "@/components/cards/CardCatcherHeader";
import { BankIconBadge, MerchantIconBadge } from "@/components/cards/CardIcons";
import { OfferFormModal } from "@/components/cards/OfferFormModal";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import {
  deleteCardOffer,
  listCardOffers,
  listCards,
  listCatalogueBenefits,
} from "@/lib/api";
import {
  formatCardTitle,
  formatInrAmount,
  OFFER_CATEGORIES,
} from "@/lib/cardImages";
import type {
  CardOfferOut,
  CardOut,
  CatalogueBenefitItemOut,
} from "@/lib/types";

function Chevron({ open }: { open: boolean }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 20 20"
      fill="currentColor"
      className={`h-4 w-4 transition-transform duration-200 ${open ? "rotate-180" : ""}`}
    >
      <path
        fillRule="evenodd"
        d="M5.23 7.21a.75.75 0 0 1 1.06.02L10 11.168l3.71-3.938a.75.75 0 1 1 1.08 1.04l-4.25 4.5a.75.75 0 0 1-1.08 0l-4.25-4.5a.75.75 0 0 1 .02-1.06Z"
        clipRule="evenodd"
      />
    </svg>
  );
}

export default function CardOffersPage() {
  const [offers, setOffers] = useState<CardOfferOut[]>([]);
  const [benefits, setBenefits] = useState<CatalogueBenefitItemOut[]>([]);
  const [cards, setCards] = useState<CardOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [benefitsLoading, setBenefitsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [sourceTab, setSourceTab] = useState<"all" | "manual" | "catalogue">("all");
  const [ownedOnly, setOwnedOnly] = useState(false);
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});
  const [showModal, setShowModal] = useState(false);
  const [editing, setEditing] = useState<CardOfferOut | null>(null);

  const toggleExpand = (id: string) =>
    setExpandedIds((prev) => ({ ...prev, [id]: !prev[id] }));

  const loadManual = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [offerList, cardList] = await Promise.all([
        listCardOffers({
          search: search || undefined,
          category: category || undefined,
          status: status || undefined,
        }),
        listCards(),
      ]);
      setOffers(offerList);
      setCards(cardList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load offers.");
    } finally {
      setLoading(false);
    }
  }, [search, category, status]);

  const loadBenefits = useCallback(async () => {
    setBenefitsLoading(true);
    try {
      const rows = await listCatalogueBenefits({
        q: search || undefined,
        category: category || undefined,
        owned_only: ownedOnly,
        limit: 48,
      });
      setBenefits(rows);
    } catch {
      setBenefits([]);
    } finally {
      setBenefitsLoading(false);
    }
  }, [search, category, ownedOnly]);

  useEffect(() => {
    void loadManual();
  }, [loadManual]);

  useEffect(() => {
    const t = setTimeout(() => {
      void loadBenefits();
    }, 180);
    return () => clearTimeout(t);
  }, [loadBenefits]);

  async function handleDelete(offer: CardOfferOut) {
    if (!window.confirm(`Delete offer "${offer.title}"?`)) return;
    try {
      await deleteCardOffer(offer.id);
      await loadManual();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete offer.");
    }
  }

  const showManual = sourceTab === "all" || sourceTab === "manual";
  const showCatalogue = sourceTab === "all" || sourceTab === "catalogue";

  return (
    <div>
      <CardCatcherHeader
        action={
          <button
            type="button"
            onClick={() => {
              setEditing(null);
              setShowModal(true);
            }}
            className="inline-flex min-h-10 items-center rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white shadow-sm transition-colors hover:bg-blue-700"
          >
            Add offer
          </button>
        }
      />

      {/* Quiet inline note about automated vs manual coverage */}
      <div className="mb-5 flex flex-col gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-900/60 dark:text-slate-400 sm:flex-row sm:items-center sm:justify-between">
        <p>
          Standard rewards and perks load automatically from your local CardAdvisor cache. Short-term merchant promos have no free live API and show{" "}
          <span className="font-medium text-slate-800 dark:text-slate-200">Check terms</span> when unverified.
        </p>
        {benefitsLoading ? (
          <span className="inline-flex shrink-0 items-center gap-1.5 text-xs text-blue-600 dark:text-blue-400">
            <span className="h-2.5 w-2.5 animate-spin rounded-full border-2 border-blue-300 border-t-blue-600" />
            Refreshing…
          </span>
        ) : null}
      </div>

      {/* Filters */}
      <div className="mb-6 space-y-3">
        <div className="grid gap-2.5 sm:grid-cols-3">
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search bank, card, or merchant"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          />
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            aria-label="Filter by category"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          >
            <option value="">All categories</option>
            {OFFER_CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            aria-label="Filter by offer status"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          >
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="expired">Expired</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            {(
              [
                ["all", "All"],
                ["manual", `Saved promos (${offers.length})`],
                ["catalogue", `Catalogue benefits (${benefits.length})`],
              ] as const
            ).map(([val, label]) => (
              <button
                key={val}
                type="button"
                onClick={() => setSourceTab(val)}
                className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                  sourceTab === val
                    ? "bg-blue-600 text-white"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
            <input
              type="checkbox"
              checked={ownedOnly}
              onChange={(e) => setOwnedOnly(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-slate-300 text-blue-600"
            />
            My linked cards only
          </label>
        </div>
      </div>

      {error ? (
        <ErrorState
          title="Could not load offers"
          message={error}
          onRetry={() => void loadManual()}
        />
      ) : null}

      {showManual ? (
        <section className="mb-8">
          <h2 className="mb-3 text-sm font-semibold text-slate-900 dark:text-slate-100">
            Saved promo offers ({offers.length})
          </h2>
          {loading ? (
            <LoadingState label="Loading saved promo offers…" />
          ) : offers.length === 0 ? (
            <EmptyState
              title="No saved promo offers"
              description="Add bank-specific Amazon, Flipkart, Swiggy, or BookMyShow offers and link them to one or more cards."
              action={
                <button
                  type="button"
                  onClick={() => {
                    setEditing(null);
                    setShowModal(true);
                  }}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
                >
                  Add offer
                </button>
              }
            />
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {offers.map((offer) => {
                const isExpanded = Boolean(expandedIds[offer.id]);
                const primaryCard = offer.cards[0];
                const valueLabel = offer.cashback_percent
                  ? `${offer.cashback_percent}% cashback`
                  : offer.discount_percent
                    ? `${offer.discount_percent}% off`
                    : offer.flat_discount_amount
                      ? `${formatInrAmount(offer.flat_discount_amount)} flat`
                      : "Check terms";

                return (
                  <article
                    key={offer.id}
                    className="flex flex-col rounded-xl border border-slate-200 bg-white p-4 transition-shadow duration-200 hover:shadow-md dark:border-slate-800 dark:bg-slate-900"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-start gap-2.5">
                        <MerchantIconBadge
                          merchant={offer.eligible_platforms}
                          category={offer.category}
                        />
                        {primaryCard ? (
                          <BankIconBadge bankName={primaryCard.bank_name} size="sm" />
                        ) : null}
                        <div className="min-w-0">
                          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-50">
                            {offer.title}
                          </h3>
                          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                            {offer.category}
                            {offer.status === "expired" ? ", expired" : ""}
                          </p>
                        </div>
                      </div>
                      <span className="shrink-0 rounded-md bg-emerald-50 px-2 py-1 text-xs font-semibold tabular-nums text-emerald-700 dark:bg-emerald-950/70 dark:text-emerald-300">
                        {valueLabel}
                      </span>
                    </div>

                    <dl className="mt-3 grid grid-cols-3 gap-2 border-t border-slate-100 pt-2.5 text-xs dark:border-slate-800">
                      <div>
                        <dt className="text-slate-500">Cap</dt>
                        <dd className="font-medium tabular-nums text-slate-800 dark:text-slate-200">
                          {offer.usage_cap ?? formatInrAmount(offer.max_benefit_amount)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-500">Min spend</dt>
                        <dd className="font-medium tabular-nums text-slate-800 dark:text-slate-200">
                          {formatInrAmount(offer.min_transaction_amount)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-500">Expiry</dt>
                        <dd className="font-medium text-slate-800 dark:text-slate-200">
                          {offer.valid_until ?? "Check terms"}
                        </dd>
                      </div>
                    </dl>

                    <div
                      className={`grid transition-all duration-200 ease-out ${
                        isExpanded ? "mt-3 grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0"
                      }`}
                    >
                      <div className="overflow-hidden space-y-2 text-xs text-slate-600 dark:text-slate-400">
                        {offer.description ? <p>{offer.description}</p> : null}
                        <p>
                          <span className="font-medium text-slate-800 dark:text-slate-200">
                            Exclusions &amp; terms:
                          </span>{" "}
                          {offer.terms ?? "Verify eligible merchants and exclusions with the issuer."}
                        </p>
                        {offer.cards.length > 0 ? (
                          <div className="flex flex-wrap gap-1.5 pt-1">
                            {offer.cards.map((c) => (
                              <Link
                                key={c.id}
                                href={`/dashboard/cards/${c.id}`}
                                className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:border-blue-400 hover:text-blue-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
                              >
                                {formatCardTitle(c.bank_name, c.card_name)} ({c.owner_name})
                              </Link>
                            ))}
                          </div>
                        ) : null}
                      </div>
                    </div>

                    <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2.5 text-xs dark:border-slate-800">
                      <button
                        type="button"
                        onClick={() => toggleExpand(offer.id)}
                        className="inline-flex items-center gap-1 font-medium text-blue-600 hover:underline dark:text-blue-400"
                      >
                        {isExpanded ? "Hide details" : "Details & exclusions"}
                        <Chevron open={isExpanded} />
                      </button>
                      <div className="flex gap-3">
                        <button
                          type="button"
                          onClick={() => {
                            setEditing(offer);
                            setShowModal(true);
                          }}
                          className="font-medium text-slate-600 hover:text-blue-600 dark:text-slate-400"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleDelete(offer)}
                          className="font-medium text-red-600 hover:underline dark:text-red-400"
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      ) : null}

      {showCatalogue ? (
        <section>
          <h2 className="mb-3 text-sm font-semibold text-slate-900 dark:text-slate-100">
            Catalogue benefits ({benefits.length})
          </h2>
          {benefits.length === 0 && benefitsLoading ? (
            <LoadingState label="Loading cached benefits…" />
          ) : benefits.length === 0 ? (
            <EmptyState
              title="No matching benefits"
              description={
                ownedOnly
                  ? "None of your saved cards are linked to a catalogue card yet."
                  : "Try a broader search term or clear the category filter."
              }
            />
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {benefits.map((b) => {
                const isExpanded = Boolean(expandedIds[b.id]);
                const rateLabel = b.rate_pct !== null ? `${b.rate_pct}%` : "Varies";

                return (
                  <article
                    key={b.id}
                    className="flex flex-col rounded-xl border border-slate-200 bg-white p-4 transition-shadow duration-200 hover:shadow-md dark:border-slate-800 dark:bg-slate-900"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-start gap-2.5">
                        <MerchantIconBadge merchant={b.merchant} category={b.category} />
                        <BankIconBadge bankName={b.bank_name} size="sm" />
                        <div className="min-w-0">
                          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-50">
                            {b.title}
                          </h3>
                          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                            {formatCardTitle(b.bank_name, b.card_name)}
                            {b.is_owned ? " (In your cards)" : ""}
                          </p>
                        </div>
                      </div>
                      <span
                        className={`shrink-0 rounded-md px-2 py-1 text-xs font-semibold tabular-nums ${
                          b.rate_pct !== null
                            ? "bg-blue-50 text-blue-700 dark:bg-blue-950/70 dark:text-blue-300"
                            : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"
                        }`}
                      >
                        {rateLabel}
                      </span>
                    </div>

                    <dl className="mt-3 grid grid-cols-3 gap-2 border-t border-slate-100 pt-2.5 text-xs dark:border-slate-800">
                      <div>
                        <dt className="text-slate-500">Monthly cap</dt>
                        <dd className="font-medium tabular-nums text-slate-800 dark:text-slate-200">
                          {b.monthly_cap_rs !== null
                            ? formatInrAmount(b.monthly_cap_rs)
                            : "Check terms"}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-500">Type</dt>
                        <dd className="truncate font-medium text-slate-800 dark:text-slate-200">
                          {b.offer_type}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-500">Expiry</dt>
                        <dd className="truncate font-medium text-slate-800 dark:text-slate-200">
                          {b.expiry_label}
                        </dd>
                      </div>
                    </dl>

                    <div
                      className={`grid transition-all duration-200 ease-out ${
                        isExpanded ? "mt-3 grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0"
                      }`}
                    >
                      <div className="overflow-hidden space-y-1.5 text-xs text-slate-600 dark:text-slate-400">
                        <p>
                          <span className="font-medium text-slate-800 dark:text-slate-200">
                            Key exclusions:
                          </span>{" "}
                          {b.exclusions}
                        </p>
                        <p>
                          Source: CardAdvisor ({b.source_license ?? "CC BY 4.0"})
                          {b.last_verified ? `, verified ${b.last_verified}` : ""}
                          {b.source_url ? (
                            <>
                              {" "}
                              <a
                                href={b.source_url}
                                target="_blank"
                                rel="noreferrer"
                                className="font-medium text-blue-600 underline underline-offset-2 dark:text-blue-400"
                              >
                                Source page
                              </a>
                            </>
                          ) : null}
                        </p>
                      </div>
                    </div>

                    <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2.5 text-xs dark:border-slate-800">
                      <button
                        type="button"
                        onClick={() => toggleExpand(b.id)}
                        className="inline-flex items-center gap-1 font-medium text-blue-600 hover:underline dark:text-blue-400"
                      >
                        {isExpanded ? "Hide details" : "Exclusions & source"}
                        <Chevron open={isExpanded} />
                      </button>
                      <span className="text-[11px] text-slate-500">
                        {b.last_verified ? `Verified ${b.last_verified}` : "Issuer-stated"}
                      </span>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      ) : null}

      <CardCatcherFooter />

      {showModal ? (
        <OfferFormModal
          offer={editing}
          availableCards={cards}
          onClose={() => {
            setShowModal(false);
            setEditing(null);
          }}
          onSaved={() => void loadManual()}
        />
      ) : null}
    </div>
  );
}
