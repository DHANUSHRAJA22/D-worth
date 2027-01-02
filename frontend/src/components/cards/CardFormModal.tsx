"use client";

import { useEffect, useState, type FormEvent } from "react";

import { BankIconBadge } from "@/components/cards/CardIcons";
import { Modal } from "@/components/ui/Modal";
import { TiltSurface } from "@/components/ui/TiltSurface";
import { createCard, searchCardCatalogue, updateCard } from "@/lib/api";
import {
  BANK_PRESETS,
  formatInrAmount,
  formatTierLabel,
  networkLabel,
  pluralize,
  resolveCardImage,
} from "@/lib/cardImages";
import type {
  CardCatalogueOut,
  CardNetwork,
  CardOut,
  CardOwnershipType,
  CardStatus,
  CardType,
} from "@/lib/types";

const QUICK_BANKS = [
  { label: "All", issuer: "" },
  { label: "HDFC", issuer: "HDFC" },
  { label: "ICICI", issuer: "ICICI" },
  { label: "SBI", issuer: "SBI" },
  { label: "Axis", issuer: "AXIS" },
  { label: "Kotak", issuer: "KOTAK" },
  { label: "IDFC", issuer: "IDFC" },
  { label: "AU", issuer: "AU" },
  { label: "Amex", issuer: "AMEX" },
  { label: "IndusInd", issuer: "INDUSIND" },
  { label: "RBL", issuer: "RBL" },
];

interface CardFormModalProps {
  card?: CardOut | null;
  onClose: () => void;
  onSaved: () => void;
}

export function CardFormModal({ card, onClose, onSaved }: CardFormModalProps) {
  const isEdit = Boolean(card);
  const [mode, setMode] = useState<"catalogue" | "manual">(isEdit ? "manual" : "catalogue");
  const [showOverrides, setShowOverrides] = useState(isEdit);

  // Smart catalogue autocomplete state
  const [query, setQuery] = useState("");
  const [issuerFilter, setIssuerFilter] = useState("");
  const [results, setResults] = useState<CardCatalogueOut[]>([]);
  const [searching, setSearching] = useState(true);
  const [hasSearched, setHasSearched] = useState(false);
  const [selectedCatalogue, setSelectedCatalogue] = useState<CardCatalogueOut | null>(null);

  // Card form fields
  const [bankName, setBankName] = useState(card?.bank_name ?? "HDFC Bank");
  const [cardName, setCardName] = useState(card?.card_name ?? "");
  const [cardType, setCardType] = useState<CardType>(card?.card_type ?? "credit");
  const [cardNetwork, setCardNetwork] = useState<CardNetwork>(card?.card_network ?? "visa");
  const [lastFour, setLastFour] = useState(card?.last_four ?? "");
  const [status, setStatus] = useState<CardStatus>(card?.status ?? "active");
  const [ownershipType, setOwnershipType] = useState<CardOwnershipType>(
    card?.ownership_type ?? "mine",
  );
  const [ownerName, setOwnerName] = useState(card?.owner_name ?? "Me");
  const [joiningFee, setJoiningFee] = useState(card?.joining_fee ?? "");
  const [annualFee, setAnnualFee] = useState(card?.annual_fee ?? "");
  const [renewalFee, setRenewalFee] = useState(card?.renewal_fee ?? "");
  const [category, setCategory] = useState(card?.category ?? "");
  const [notes, setNotes] = useState(card?.notes ?? "");
  const [statementDay, setStatementDay] = useState(
    card?.statement_day ? String(card.statement_day) : "",
  );
  const [dueDay, setDueDay] = useState(card?.due_day ? String(card.due_day) : "");
  const [outstandingAmount, setOutstandingAmount] = useState(
    card?.outstanding_amount ?? "",
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (isEdit || mode !== "catalogue") return;
    const trimmed = query.trim();
    const timer = setTimeout(() => {
      setSearching(true);
      void searchCardCatalogue({
        q: trimmed || undefined,
        issuer: issuerFilter || undefined,
        limit: 40,
      })
        .then((rows) => setResults(rows))
        .catch(() => setResults([]))
        .finally(() => {
          setSearching(false);
          setHasSearched(true);
        });
    }, 150);
    return () => clearTimeout(timer);
  }, [query, issuerFilter, isEdit, mode]);

  function handleSelectCatalogue(item: CardCatalogueOut) {
    setSelectedCatalogue(item);
    setBankName(item.bank_name);
    setCardName(item.card_name);
    setCardType(item.card_type);
    setCardNetwork(item.card_network);
    setJoiningFee(item.joining_fee ?? "");
    setAnnualFee(item.annual_fee ?? "");
    setRenewalFee(item.annual_fee ?? "");
    setCategory(item.tier ?? "");
    setShowOverrides(false);
  }

  const previewImage = selectedCatalogue?.image_path
    ? selectedCatalogue.image_path
    : resolveCardImage(bankName, cardName);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const trimmedLastFour = lastFour.trim();
    if (trimmedLastFour && !/^\d{4}$/.test(trimmedLastFour)) {
      setError("Last four digits must be exactly 4 numbers.");
      return;
    }
    if (!bankName.trim() || !cardName.trim() || !ownerName.trim()) {
      setError("Bank name, card name, and owner name are required.");
      return;
    }
    setSaving(true);
    try {
      const payload = {
        bank_name: bankName.trim(),
        card_name: cardName.trim(),
        card_type: cardType,
        card_network: cardNetwork,
        card_image_path: previewImage,
        last_four: trimmedLastFour || null,
        status,
        owner_name: ownerName.trim(),
        ownership_type: ownershipType,
        joining_fee: joiningFee.trim() || null,
        annual_fee: annualFee.trim() || null,
        renewal_fee: renewalFee.trim() || null,
        category: category.trim() || null,
        notes: notes.trim() || null,
        statement_day: statementDay ? Number(statementDay) : null,
        due_day: dueDay ? Number(dueDay) : null,
        outstanding_amount: outstandingAmount.trim() || null,
        catalogue_card_id: selectedCatalogue?.id ?? undefined,
      };
      if (isEdit && card) {
        await updateCard(card.id, payload);
      } else {
        await createCard(payload);
      }
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save card.");
    } finally {
      setSaving(false);
    }
  }

  const showPicker = !isEdit && mode === "catalogue" && !selectedCatalogue;

  return (
    <Modal
      open
      labelledBy="card-form-modal-title"
      onClose={onClose}
      panelClassName="max-w-4xl max-h-[90dvh]"
    >
      {/* Generous header */}
      <div className="flex shrink-0 items-start justify-between gap-4 border-b border-slate-200 px-6 py-4 dark:border-slate-800">
        <div>
          <h2
            id="card-form-modal-title"
            className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50"
          >
            {isEdit
              ? "Edit card"
              : selectedCatalogue
                ? "Confirm card details"
                : "Add a card"}
          </h2>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            {isEdit
              ? "Update ownership, suffix, fees, or personal notes."
              : selectedCatalogue
                ? "Fees, network, and standard benefits are filled automatically."
                : "Choose from 312 verified Indian credit cards or add a debit card manually."}
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close modal"
          className="rounded-lg p-1.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:hover:bg-slate-800 dark:hover:text-slate-100"
        >
          <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
            <path strokeLinecap="round" d="m5 5 10 10M15 5 5 15" />
          </svg>
        </button>
      </div>

      {/* Mode toggle bar */}
      {!isEdit && !selectedCatalogue ? (
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-slate-100 bg-slate-50/70 px-6 py-3 dark:border-slate-800/80 dark:bg-slate-950/40">
          <div className="flex gap-1.5">
            <button
              type="button"
              onClick={() => setMode("catalogue")}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-medium transition-colors ${
                mode === "catalogue"
                  ? "bg-[var(--dw-accent)] text-white shadow-sm"
                  : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100 dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-700"
              }`}
            >
              Catalogue search
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("manual");
                setSelectedCatalogue(null);
                setShowOverrides(true);
              }}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-medium transition-colors ${
                mode === "manual"
                  ? "bg-[var(--dw-accent)] text-white shadow-sm"
                  : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100 dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-700"
              }`}
            >
              Manual / debit card
            </button>
          </div>
          {mode === "catalogue" ? (
            <span className="text-xs text-slate-500 dark:text-slate-400">
              {hasSearched && !searching ? `${pluralize(results.length, "card")} shown` : "Loading…"}
            </span>
          ) : null}
        </div>
      ) : null}

      {showPicker ? (
        <>
          <div className="flex min-h-0 flex-1 flex-col overflow-hidden px-6 pt-4">
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search by bank or card name (HDFC, ICICI, Millennia, Coral)"
              autoFocus
              className="w-full shrink-0 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />

            {/* Quick bank filter chips */}
            <div className="mt-3 flex shrink-0 flex-wrap gap-1.5 pb-3">
              {QUICK_BANKS.map((b) => {
                const active = issuerFilter === b.issuer;
                return (
                  <button
                    key={b.label}
                    type="button"
                    onClick={() => setIssuerFilter(b.issuer)}
                    className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                      active
                        ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                        : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                    }`}
                  >
                    {b.label}
                  </button>
                );
              })}
            </div>

            {/* Spacious 2-column picker grid */}
            <div className="min-h-0 flex-1 overflow-y-auto pb-4 pr-1">
              {searching || !hasSearched ? (
                <p className="py-12 text-center text-sm text-slate-500">Searching catalogue…</p>
              ) : results.length === 0 ? (
                <div className="py-12 text-center">
                  <p className="text-sm font-medium text-slate-700 dark:text-slate-300">
                    No matching credit cards found
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Try another bank filter or switch to Manual / debit card.
                  </p>
                </div>
              ) : (
                <div className="grid gap-2.5 sm:grid-cols-2">
                  {results.map((item) => {
                    const totalB = item.rewards_json.length + item.perks_json.length;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => handleSelectCatalogue(item)}
                        className="group flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-3 text-left transition-all duration-150 hover:border-blue-500 hover:bg-blue-50/40 hover:shadow-md dark:border-slate-800 dark:bg-slate-900/80 dark:hover:border-blue-500 dark:hover:bg-blue-950/30"
                      >
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={item.image_path ?? resolveCardImage(item.bank_name, item.card_name)}
                          alt={item.card_name}
                          className="h-12 w-[76px] shrink-0 rounded-md object-cover shadow-sm transition-transform duration-150 group-hover:scale-105"
                        />
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-50">
                            {item.card_name}
                          </p>
                          <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                            {item.bank_name}, {networkLabel(item.card_network)}
                            {item.tier ? `, ${formatTierLabel(item.tier)}` : ""}
                          </p>
                          <div className="mt-1 flex items-center justify-between text-[11px]">
                            <span className="font-medium tabular-nums text-slate-700 dark:text-slate-300">
                              {item.lifetime_free ? "Lifetime free" : formatInrAmount(item.annual_fee)}
                            </span>
                            <span className="text-blue-700 group-hover:underline dark:text-blue-400">
                              {pluralize(totalB, "benefit")}
                            </span>
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </div>

          <div className="flex shrink-0 items-center justify-between border-t border-slate-200 bg-slate-50/70 px-6 py-3.5 text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-950/40 dark:text-slate-400">
            <span>Click any card to continue. Source: CardAdvisor (CC BY 4.0).</span>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-300 bg-white px-4 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              Cancel
            </button>
          </div>
        </>
      ) : (
        <form onSubmit={(e) => void handleSubmit(e)} className="flex min-h-0 flex-1 flex-col overflow-hidden">
          <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">
            {error ? (
              <p className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300">
                {error}
              </p>
            ) : null}

            <div className="grid gap-6 md:grid-cols-12">
              {/* Left: tactile 3D preview & auto-filled summary */}
              <div className="md:col-span-5">
                <TiltSurface intensity={8} className="rounded-xl bg-slate-950 shadow-lg">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={previewImage}
                    alt="Card preview"
                    className="aspect-[1.586/1] w-full object-cover"
                  />
                </TiltSurface>

                {selectedCatalogue ? (
                  <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs dark:border-slate-800 dark:bg-slate-950/50">
                    <div className="flex items-center gap-2">
                      <BankIconBadge bankName={selectedCatalogue.bank_name} size="sm" />
                      <div className="min-w-0">
                        <p className="truncate font-semibold text-slate-900 dark:text-slate-50">
                          {selectedCatalogue.card_name}
                        </p>
                        <p className="text-slate-500 dark:text-slate-400">
                          {networkLabel(selectedCatalogue.card_network)}
                          {selectedCatalogue.tier ? `, ${formatTierLabel(selectedCatalogue.tier)}` : ""}
                        </p>
                      </div>
                    </div>
                    <dl className="mt-3 grid grid-cols-2 gap-2 border-t border-slate-200 pt-2.5 dark:border-slate-800">
                      <div>
                        <dt className="text-slate-500">Annual fee</dt>
                        <dd className="font-semibold tabular-nums text-slate-900 dark:text-slate-100">
                          {selectedCatalogue.lifetime_free
                            ? "Lifetime free"
                            : formatInrAmount(selectedCatalogue.annual_fee)}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-slate-500">Auto-loaded</dt>
                        <dd className="font-semibold text-blue-700 dark:text-blue-400">
                          {pluralize(
                            selectedCatalogue.rewards_json.length +
                              selectedCatalogue.perks_json.length,
                            "benefit",
                          )}
                        </dd>
                      </div>
                    </dl>
                    <button
                      type="button"
                      onClick={() => setSelectedCatalogue(null)}
                      className="mt-3 w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
                    >
                      Choose a different card
                    </button>
                  </div>
                ) : null}
              </div>

              {/* Right: concise form fields */}
              <div className="space-y-4 md:col-span-7">
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                      Ownership
                    </label>
                    <select
                      value={ownershipType}
                      onChange={(e) => {
                        const next = e.target.value as CardOwnershipType;
                        setOwnershipType(next);
                        if (next === "friend" && ownerName === "Me") setOwnerName("");
                        if (next === "mine" && !ownerName) setOwnerName("Me");
                      }}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                    >
                      <option value="mine">My card</option>
                      <option value="friend">Friend&apos;s card</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                      Owner name *
                    </label>
                    <input
                      value={ownerName}
                      onChange={(e) => setOwnerName(e.target.value)}
                      required
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                      placeholder={ownershipType === "mine" ? "Me" : "e.g. Arjun"}
                    />
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                      Last 4 digits (optional)
                    </label>
                    <input
                      value={lastFour}
                      onChange={(e) => setLastFour(e.target.value.replace(/\D/g, "").slice(0, 4))}
                      maxLength={4}
                      inputMode="numeric"
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm tabular-nums text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                      placeholder="4821"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                      Status
                    </label>
                    <select
                      value={status}
                      onChange={(e) => setStatus(e.target.value as CardStatus)}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                    >
                      <option value="active">Active</option>
                      <option value="inactive">Inactive</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Notes (optional)
                  </label>
                  <textarea
                    rows={2}
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                    placeholder="Billing date, waiver spend reminder, etc."
                  />
                </div>

                {cardType === "credit" ? (
                  <div className="grid gap-3 sm:grid-cols-3">
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                        Statement day (1–31)
                      </label>
                      <input
                        type="number"
                        min="1"
                        max="31"
                        value={statementDay}
                        onChange={(e) => setStatementDay(e.target.value)}
                        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm tabular-nums text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                        placeholder="e.g. 15"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                        Due day (1–31)
                      </label>
                      <input
                        type="number"
                        min="1"
                        max="31"
                        value={dueDay}
                        onChange={(e) => setDueDay(e.target.value)}
                        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm tabular-nums text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                        placeholder="e.g. 5"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                        Bill amount (₹)
                      </label>
                      <input
                        type="number"
                        min="0"
                        step="0.01"
                        value={outstandingAmount}
                        onChange={(e) => setOutstandingAmount(e.target.value)}
                        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm tabular-nums text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                        placeholder="Optional"
                      />
                    </div>
                  </div>
                ) : null}

                {selectedCatalogue ? (
                  <button
                    type="button"
                    onClick={() => setShowOverrides((v) => !v)}
                    className="text-xs font-medium text-blue-700 hover:underline dark:text-blue-400"
                  >
                    {showOverrides ? "Hide fee overrides" : "Override auto-filled fees or details"}
                  </button>
                ) : null}

                {showOverrides ? (
                  <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-950/40">
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                          Bank name *
                        </label>
                        <input
                          list="card-bank-presets"
                          value={bankName}
                          onChange={(e) => setBankName(e.target.value)}
                          required
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                        />
                        <datalist id="card-bank-presets">
                          {BANK_PRESETS.map((b) => (
                            <option key={b.slug} value={b.name} />
                          ))}
                        </datalist>
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                          Card name *
                        </label>
                        <input
                          value={cardName}
                          onChange={(e) => setCardName(e.target.value)}
                          required
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                        />
                      </div>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                          Type
                        </label>
                        <select
                          value={cardType}
                          onChange={(e) => setCardType(e.target.value as CardType)}
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                        >
                          <option value="credit">Credit</option>
                          <option value="debit">Debit</option>
                        </select>
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                          Network
                        </label>
                        <select
                          value={cardNetwork}
                          onChange={(e) => setCardNetwork(e.target.value as CardNetwork)}
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                        >
                          <option value="visa">Visa</option>
                          <option value="mastercard">Mastercard</option>
                          <option value="rupay">RuPay</option>
                          <option value="amex">American Express</option>
                          <option value="other">Other</option>
                        </select>
                      </div>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-3">
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                          Joining fee (₹)
                        </label>
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          value={joiningFee}
                          onChange={(e) => setJoiningFee(e.target.value)}
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                          Annual fee (₹)
                        </label>
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          value={annualFee}
                          onChange={(e) => setAnnualFee(e.target.value)}
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                          Renewal fee (₹)
                        </label>
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          value={renewalFee}
                          onChange={(e) => setRenewalFee(e.target.value)}
                          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                        />
                      </div>
                    </div>
                  </div>
                ) : null}
              </div>
            </div>
          </div>

          {/* Always-visible sticky bottom action bar */}
          <div className="flex shrink-0 items-center justify-between gap-3 border-t border-slate-200 bg-slate-50/90 px-6 py-4 dark:border-slate-800 dark:bg-slate-950/60">
            {selectedCatalogue ? (
              <button
                type="button"
                onClick={() => setSelectedCatalogue(null)}
                className="text-sm font-medium text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
              >
                Back to search
              </button>
            ) : (
              <span />
            )}
            <div className="flex gap-2.5">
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
                className="rounded-lg bg-[var(--dw-accent)] px-5 py-2 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-[var(--dw-accent-hover)] disabled:opacity-60"
              >
                {saving
                  ? "Saving…"
                  : isEdit
                    ? "Save changes"
                    : "Add card to collection"}
              </button>
            </div>
          </div>
        </form>
      )}
    </Modal>
  );
}
