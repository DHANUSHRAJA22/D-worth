"use client";

import { useState, type FormEvent } from "react";

import { Modal } from "@/components/ui/Modal";
import { createCardOffer, updateCardOffer } from "@/lib/api";
import { OFFER_CATEGORIES } from "@/lib/cardImages";
import type { CardOfferOut, CardOfferStatus, CardOut } from "@/lib/types";

interface OfferFormModalProps {
  offer?: CardOfferOut | null;
  availableCards: CardOut[];
  defaultCardIds?: string[];
  onClose: () => void;
  onSaved: () => void;
}

export function OfferFormModal({
  offer,
  availableCards,
  defaultCardIds = [],
  onClose,
  onSaved,
}: OfferFormModalProps) {
  const isEdit = Boolean(offer);
  const [title, setTitle] = useState(offer?.title ?? "");
  const [category, setCategory] = useState(offer?.category ?? OFFER_CATEGORIES[0]);
  const [description, setDescription] = useState(offer?.description ?? "");
  const [discountPercent, setDiscountPercent] = useState(offer?.discount_percent ?? "");
  const [flatDiscount, setFlatDiscount] = useState(offer?.flat_discount_amount ?? "");
  const [cashbackPercent, setCashbackPercent] = useState(offer?.cashback_percent ?? "");
  const [maxBenefit, setMaxBenefit] = useState(offer?.max_benefit_amount ?? "");
  const [minTx, setMinTx] = useState(offer?.min_transaction_amount ?? "");
  const [usageCap, setUsageCap] = useState(offer?.usage_cap ?? "");
  const [platforms, setPlatforms] = useState(offer?.eligible_platforms ?? "");
  const [validFrom, setValidFrom] = useState(offer?.valid_from ?? "");
  const [validUntil, setValidUntil] = useState(offer?.valid_until ?? "");
  const [terms, setTerms] = useState(offer?.terms ?? "");
  const [status, setStatus] = useState<CardOfferStatus>(offer?.status ?? "active");
  const [selectedCardIds, setSelectedCardIds] = useState<string[]>(
    offer ? offer.cards.map((c) => c.id) : defaultCardIds,
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function toggleCard(id: string) {
    setSelectedCardIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!title.trim()) {
      setError("Offer title is required.");
      return;
    }
    setSaving(true);
    try {
      const payload = {
        title: title.trim(),
        category,
        description: description.trim() || null,
        discount_percent: discountPercent.trim() || null,
        flat_discount_amount: flatDiscount.trim() || null,
        cashback_percent: cashbackPercent.trim() || null,
        max_benefit_amount: maxBenefit.trim() || null,
        min_transaction_amount: minTx.trim() || null,
        usage_cap: usageCap.trim() || null,
        eligible_platforms: platforms.trim() || null,
        valid_from: validFrom || null,
        valid_until: validUntil || null,
        terms: terms.trim() || null,
        status,
        card_ids: selectedCardIds,
      };
      if (isEdit && offer) {
        await updateCardOffer(offer.id, payload);
      } else {
        await createCardOffer(payload);
      }
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save offer.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      open
      labelledBy="offer-form-modal-title"
      onClose={onClose}
      panelClassName="max-w-2xl max-h-[90dvh]"
    >
      <div className="flex shrink-0 items-center justify-between border-b border-slate-200 px-6 py-4 dark:border-slate-800">
        <h2 id="offer-form-modal-title" className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
          {isEdit ? "Edit offer" : "Add offer"}
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close modal"
          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800 dark:hover:bg-slate-800 dark:hover:text-slate-200"
        >
          ✕
        </button>
      </div>
      <form onSubmit={(e) => void handleSubmit(e)} className="flex min-h-0 flex-1 flex-col overflow-hidden">
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-4">
        {error ? (
          <p className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300">
            {error}
          </p>
        ) : null}

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Offer title *
            </label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              placeholder="e.g. 10% Cashback on Swiggy"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Category
            </label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            >
              {OFFER_CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Discount (%)
            </label>
            <input
              type="number"
              min="0"
              max="100"
              step="0.01"
              value={discountPercent}
              onChange={(e) => setDiscountPercent(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Cashback (%)
            </label>
            <input
              type="number"
              min="0"
              max="100"
              step="0.01"
              value={cashbackPercent}
              onChange={(e) => setCashbackPercent(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Flat off (₹)
            </label>
            <input
              type="number"
              min="0"
              step="0.01"
              value={flatDiscount}
              onChange={(e) => setFlatDiscount(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Max benefit (₹)
            </label>
            <input
              type="number"
              min="0"
              step="0.01"
              value={maxBenefit}
              onChange={(e) => setMaxBenefit(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Min spend (₹)
            </label>
            <input
              type="number"
              min="0"
              step="0.01"
              value={minTx}
              onChange={(e) => setMinTx(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Status
            </label>
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value as CardOfferStatus)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            >
              <option value="active">Active</option>
              <option value="expired">Expired</option>
            </select>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Eligible platforms / merchants
            </label>
            <input
              value={platforms}
              onChange={(e) => setPlatforms(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              placeholder="Swiggy, Zomato, Dineout"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Usage cap
            </label>
            <input
              value={usageCap}
              onChange={(e) => setUsageCap(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              placeholder="e.g. 2x per month"
            />
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Valid from
            </label>
            <input
              type="date"
              value={validFrom}
              onChange={(e) => setValidFrom(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Valid until
            </label>
            <input
              type="date"
              value={validUntil}
              onChange={(e) => setValidUntil(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
            Description
          </label>
          <textarea
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            placeholder="Brief details of the offer"
          />
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
            Terms &amp; conditions
          </label>
          <input
            value={terms}
            onChange={(e) => setTerms(e.target.value)}
            className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            placeholder="Optional restrictions or T&Cs"
          />
        </div>

        {availableCards.length > 0 ? (
          <div>
            <p className="mb-1.5 text-xs font-medium text-slate-700 dark:text-slate-300">
              Associated cards ({selectedCardIds.length} selected)
            </p>
            <div className="max-h-36 space-y-1 overflow-y-auto rounded-md border border-slate-200 p-2 dark:border-slate-700">
              {availableCards.map((c) => {
                const checked = selectedCardIds.includes(c.id);
                return (
                  <label
                    key={c.id}
                    className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 text-xs hover:bg-slate-50 dark:hover:bg-slate-800"
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleCard(c.id)}
                      className="h-3.5 w-3.5 rounded border-slate-300 text-blue-600"
                    />
                    <span className="font-medium text-slate-900 dark:text-slate-100">
                      {c.bank_name} — {c.card_name}
                    </span>
                    <span className="text-slate-500 dark:text-slate-400">
                      ({c.owner_name})
                    </span>
                  </label>
                );
              })}
            </div>
          </div>
        ) : null}

        </div>

        <div className="flex shrink-0 justify-end gap-2.5 border-t border-slate-200 bg-slate-50/90 px-6 py-4 dark:border-slate-800 dark:bg-slate-950/60">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-[var(--dw-accent)] px-5 py-2 text-sm font-semibold text-white transition-colors hover:bg-[var(--dw-accent-hover)] disabled:opacity-60"
          >
            {saving ? "Saving…" : isEdit ? "Save offer" : "Add offer"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
