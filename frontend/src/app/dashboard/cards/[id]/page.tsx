"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { CardCatcherFooter } from "@/components/cards/CardCatcherFooter";
import { CardCatcherHeader } from "@/components/cards/CardCatcherHeader";
import { CardFormModal } from "@/components/cards/CardFormModal";
import { OfferFormModal } from "@/components/cards/OfferFormModal";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { TiltSurface } from "@/components/ui/TiltSurface";
import {
  deleteCard,
  deleteCardOffer,
  getCardDetail,
  listCards,
  listCatalogueBenefits,
} from "@/lib/api";
import {
  formatCardTitle,
  formatInrAmount,
  formatTierLabel,
  networkLabel,
  resolveCardImage,
} from "@/lib/cardImages";
import type {
  CardDetailOut,
  CardOfferOut,
  CardOut,
  CatalogueBenefitItemOut,
} from "@/lib/types";

export default function CardDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const cardId = params.id;

  const [card, setCard] = useState<CardDetailOut | null>(null);
  const [allCards, setAllCards] = useState<CardOut[]>([]);
  const [autoBenefits, setAutoBenefits] = useState<CatalogueBenefitItemOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editingCard, setEditingCard] = useState(false);
  const [showOfferModal, setShowOfferModal] = useState(false);
  const [editingOffer, setEditingOffer] = useState<CardOfferOut | null>(null);
  const [deleting, setDeleting] = useState(false);

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [detail, cardsList] = await Promise.all([
        getCardDetail(cardId),
        listCards(),
      ]);
      setCard(detail);
      setAllCards(cardsList);
      if (detail.catalogue_card_id) {
        void listCatalogueBenefits({ owned_only: true, limit: 120 })
          .then((rows) =>
            setAutoBenefits(
              rows.filter((r) => r.catalogue_card_id === detail.catalogue_card_id),
            ),
          )
          .catch(() => setAutoBenefits([]));
      } else {
        setAutoBenefits([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load card details.");
    } finally {
      setLoading(false);
    }
  }, [cardId]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  async function handleDeleteCard() {
    if (!card) return;
    if (
      !window.confirm(
        `Delete ${formatCardTitle(card.bank_name, card.card_name)}? This cannot be undone.`,
      )
    ) {
      return;
    }
    setDeleting(true);
    try {
      await deleteCard(card.id);
      router.replace("/dashboard/cards");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete card.");
      setDeleting(false);
    }
  }

  async function handleDeleteOffer(offer: CardOfferOut) {
    if (!window.confirm(`Delete offer "${offer.title}"?`)) return;
    try {
      await deleteCardOffer(offer.id);
      await loadDetail();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete offer.");
    }
  }

  return (
    <div>
      <CardCatcherHeader
        action={
          <Link
            href="/dashboard/cards"
            className="inline-flex min-h-10 items-center rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          >
            Back to cards
          </Link>
        }
      />

      {loading ? (
        <LoadingState label="Loading card details…" />
      ) : error || !card ? (
        <ErrorState
          title="Card unavailable"
          message={error ?? "Card not found."}
          onRetry={() => void loadDetail()}
        />
      ) : (
        <div className="space-y-8">
          <section className="grid gap-6 rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900 lg:grid-cols-12">
            <div className="lg:col-span-5">
              <TiltSurface intensity={9} className="rounded-xl bg-slate-900 shadow-lg">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={resolveCardImage(card.bank_name, card.card_name, card.card_image_path)}
                  alt={formatCardTitle(card.bank_name, card.card_name)}
                  className="aspect-[1.586/1] w-full object-cover"
                />
              </TiltSurface>
              <div className="mt-4 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setEditingCard(true)}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
                >
                  Edit card
                </button>
                <button
                  type="button"
                  onClick={() => void handleDeleteCard()}
                  disabled={deleting}
                  className="rounded-lg border border-red-300 bg-white px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-50 disabled:opacity-60 dark:border-red-900 dark:bg-slate-900 dark:text-red-400"
                >
                  {deleting ? "Deleting…" : "Delete"}
                </button>
              </div>
            </div>

            <div className="lg:col-span-7">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded-md bg-blue-50 px-2.5 py-0.5 font-medium text-blue-700 dark:bg-blue-950 dark:text-blue-300">
                  {card.card_type === "credit" ? "Credit card" : "Debit card"}
                </span>
                <span className="rounded-md bg-slate-100 px-2.5 py-0.5 font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                  {networkLabel(card.card_network)}
                </span>
                <span
                  className={`rounded-md px-2.5 py-0.5 font-medium ${
                    card.ownership_type === "mine"
                      ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                      : "bg-amber-50 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                  }`}
                >
                  {card.ownership_type === "mine" ? "Mine" : "Friend"}
                </span>
                {card.status === "inactive" ? (
                  <span className="rounded-md bg-slate-200 px-2.5 py-0.5 font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-400">
                    Inactive
                  </span>
                ) : null}
              </div>

              <h2 className="mt-3 text-xl font-semibold text-slate-900 dark:text-slate-50">
                {formatCardTitle(card.bank_name, card.card_name)}
              </h2>
              <p className="mt-0.5 text-sm text-slate-500 dark:text-slate-400">
                {card.bank_name}
              </p>

              <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3">
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Owner</dt>
                  <dd className="mt-0.5 text-sm font-medium text-slate-900 dark:text-slate-100">
                    {card.owner_name}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Last 4 digits</dt>
                  <dd className="mt-0.5 text-sm font-medium tabular-nums text-slate-900 dark:text-slate-100">
                    {card.last_four ? `•••• ${card.last_four}` : "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Tier</dt>
                  <dd className="mt-0.5 text-sm font-medium text-slate-900 dark:text-slate-100">
                    {formatTierLabel(card.category) || "—"}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Joining fee</dt>
                  <dd className="mt-0.5 text-sm font-medium tabular-nums text-slate-900 dark:text-slate-100">
                    {formatInrAmount(card.joining_fee)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Annual fee</dt>
                  <dd className="mt-0.5 text-sm font-medium tabular-nums text-slate-900 dark:text-slate-100">
                    {formatInrAmount(card.annual_fee)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Renewal fee</dt>
                  <dd className="mt-0.5 text-sm font-medium tabular-nums text-slate-900 dark:text-slate-100">
                    {formatInrAmount(card.renewal_fee)}
                  </dd>
                </div>
              </dl>

              {card.notes ? (
                <div className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700 dark:border-slate-800 dark:bg-slate-800/50 dark:text-slate-300">
                  {card.notes}
                </div>
              ) : null}

              <p className="mt-4 text-xs text-slate-500 dark:text-slate-400">
                Added {new Date(card.created_at).toLocaleDateString("en-IN")}
              </p>
            </div>
          </section>

          {/* Auto-synced catalogue benefits */}
          {autoBenefits.length > 0 ? (
            <section className="space-y-3">
              <div className="flex items-baseline justify-between">
                <h3 className="text-base font-semibold text-slate-900 dark:text-slate-50">
                  Standard benefits &amp; rewards ({autoBenefits.length})
                </h3>
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  From CardAdvisor (CC BY 4.0)
                </span>
              </div>
              <div className="divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
                {autoBenefits.map((b) => (
                  <div
                    key={b.id}
                    className="flex flex-col gap-1 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div>
                      <p className="text-sm font-medium text-slate-900 dark:text-slate-100">
                        {b.title}
                      </p>
                      <p className="text-xs text-slate-500 dark:text-slate-400">
                        {b.offer_type}
                        {b.monthly_cap_rs !== null
                          ? `, cap ${formatInrAmount(b.monthly_cap_rs)}/month`
                          : ""}
                        {b.last_verified ? `, verified ${b.last_verified}` : ""}
                      </p>
                    </div>
                    <span className="shrink-0 text-sm font-semibold tabular-nums text-blue-700 dark:text-blue-400">
                      {b.rate_pct !== null ? `${b.rate_pct}%` : "Check terms"}
                    </span>
                  </div>
                ))}
              </div>
            </section>
          ) : null}

          {/* Manual promo offers */}
          <section className="space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-slate-900 dark:text-slate-50">
                Saved promo offers ({card.offers.length})
              </h3>
              <button
                type="button"
                onClick={() => {
                  setEditingOffer(null);
                  setShowOfferModal(true);
                }}
                className="rounded-lg bg-blue-600 px-3.5 py-1.5 text-sm font-medium text-white hover:bg-blue-700"
              >
                Add offer
              </button>
            </div>

            {card.offers.length === 0 ? (
              <EmptyState
                title="No promo offers saved for this card"
                description="Add short-term merchant discounts or custom cashback rules to include them in Best card."
              />
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {card.offers.map((offer) => (
                  <article
                    key={offer.id}
                    className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <p className="text-xs text-slate-500 dark:text-slate-400">
                          {offer.category}
                          {offer.status === "expired" ? " (Expired)" : ""}
                        </p>
                        <h4 className="mt-0.5 text-sm font-semibold text-slate-900 dark:text-slate-50">
                          {offer.title}
                        </h4>
                      </div>
                      <div className="flex gap-3 text-xs">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingOffer(offer);
                            setShowOfferModal(true);
                          }}
                          className="font-medium text-blue-600 hover:underline dark:text-blue-400"
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleDeleteOffer(offer)}
                          className="font-medium text-red-600 hover:underline dark:text-red-400"
                        >
                          Delete
                        </button>
                      </div>
                    </div>

                    {offer.description ? (
                      <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-400">
                        {offer.description}
                      </p>
                    ) : null}

                    <dl className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-600 dark:text-slate-400">
                      <div>
                        <span className="text-slate-500">Benefit:</span>{" "}
                        <span className="font-medium tabular-nums text-slate-800 dark:text-slate-200">
                          {offer.cashback_percent
                            ? `${offer.cashback_percent}% cashback`
                            : offer.discount_percent
                              ? `${offer.discount_percent}% off`
                              : offer.flat_discount_amount
                                ? `${formatInrAmount(offer.flat_discount_amount)} flat`
                                : "Check terms"}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-500">Max:</span>{" "}
                        <span className="font-medium tabular-nums text-slate-800 dark:text-slate-200">
                          {formatInrAmount(offer.max_benefit_amount)}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-500">Min spend:</span>{" "}
                        <span className="font-medium tabular-nums text-slate-800 dark:text-slate-200">
                          {formatInrAmount(offer.min_transaction_amount)}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-500">Cap:</span>{" "}
                        <span className="font-medium text-slate-800 dark:text-slate-200">
                          {offer.usage_cap ?? "—"}
                        </span>
                      </div>
                    </dl>
                  </article>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      <CardCatcherFooter />

      {editingCard && card ? (
        <CardFormModal
          card={card}
          onClose={() => setEditingCard(false)}
          onSaved={() => void loadDetail()}
        />
      ) : null}

      {showOfferModal && card ? (
        <OfferFormModal
          offer={editingOffer}
          availableCards={allCards}
          defaultCardIds={[card.id]}
          onClose={() => {
            setShowOfferModal(false);
            setEditingOffer(null);
          }}
          onSaved={() => void loadDetail()}
        />
      ) : null}
    </div>
  );
}
