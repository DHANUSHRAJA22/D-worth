"use client";

import { useId, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";

import { useDashboard } from "@/components/dashboard/DashboardContext";
import { ImportCsvPanel } from "@/components/dashboard/ImportCsvPanel";
import {
  AsOfTimestamp,
  FreshnessBadge,
  SourceLabel,
} from "@/components/provenance";
import { Modal } from "@/components/ui/Modal";
import {
  ApiError,
  listAccounts,
  previewPrice,
  quickAddHolding,
  searchMarket,
} from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { formatDate, formatDecimal, humanize, utcToday } from "@/lib/format";
import type {
  AccountOut,
  MarketCandidateOut,
  MarketCode,
  PricePreviewOut,
  QuickAddHoldingResultOut,
} from "@/lib/types";

const DECIMAL_PATTERN = /^\d+(\.\d+)?$/;

const MARKET_OPTIONS: Array<{
  code: MarketCode;
  title: string;
  description: string;
  freshnessNote: string;
}> = [
  {
    code: "IN",
    title: "Indian stocks & ETFs",
    description: "NSE/BSE equities and ETFs, including gold ETFs.",
    freshnessNote: "End-of-day (EOD) prices from TejHQ — never live.",
  },
  {
    code: "US",
    title: "US stocks & ETFs",
    description: "US-listed equities and ETFs.",
    freshnessNote: "Freshness is labelled per quote (live, delayed or EOD).",
  },
  {
    code: "MF",
    title: "Indian mutual funds",
    description: "AMFI schemes searched by name or scheme code.",
    freshnessNote: "Daily AMFI NAV — end-of-day, official source.",
  },
  {
    code: "CR",
    title: "Cryptocurrency",
    description: "Bitcoin, Ethereum and other major crypto assets via CoinGecko.",
    freshnessNote: "Live/delayed prices from CoinGecko Demo (rate-limited).",
  },
];

type Step = 1 | 2 | 3;
type PreviewState = "idle" | "loading" | "ready" | "unavailable" | "error";

const INPUT_CLASS =
  "mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100";
const LABEL_CLASS = "block text-sm font-medium text-slate-800 dark:text-slate-200";

function priceKindLabel(kind: string): string {
  if (kind === "eod_close") return "EOD close";
  if (kind === "nav") return "NAV";
  return humanize(kind);
}

function InstrumentCard({ candidate }: { candidate: MarketCandidateOut }) {
  return (
    <div className="rounded-lg border border-blue-200 bg-blue-50/60 p-4 dark:border-blue-900 dark:bg-blue-950/40">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            {candidate.name}
          </p>
          <p className="mt-0.5 text-xs text-slate-700 dark:text-slate-300">
            <span className="font-mono font-semibold">{candidate.symbol}</span> ·{" "}
            {candidate.exchange} · {humanize(candidate.asset_class)} · {candidate.currency}
          </p>
          {candidate.isin ? (
            <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">ISIN {candidate.isin}</p>
          ) : null}
          {candidate.former_symbol ? (
            <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
              Formerly {candidate.former_symbol}
            </p>
          ) : null}
        </div>
        <div className="text-right">
          {candidate.latest_price !== null ? (
            <>
              <p className="font-mono text-sm font-semibold text-slate-900 dark:text-slate-100">
                {formatDecimal(candidate.latest_price)}{" "}
                <span className="text-xs font-normal text-slate-600 dark:text-slate-400">
                  {candidate.currency}
                </span>
              </p>
              <div className="mt-1 flex flex-wrap items-center justify-end gap-1.5">
                {candidate.latest_price_freshness ? (
                  <FreshnessBadge freshness={candidate.latest_price_freshness} />
                ) : (
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                    No recent price
                  </span>
                )}
              </div>
              {candidate.latest_price_date ? (
                <AsOfTimestamp asOf={candidate.latest_price_date} label="Price date" className="mt-1 block" />
              ) : null}
              {candidate.latest_price_source ? (
                <SourceLabel source={candidate.latest_price_source} className="mt-0.5 block" />
              ) : null}
            </>
          ) : (
            <span className="text-xs text-slate-600 dark:text-slate-400">No recent price</span>
          )}
        </div>
      </div>
    </div>
  );
}

interface AddInvestmentWizardProps {
  onClose: () => void;
}

/**
 * Multi-step "Add investment" wizard: pick a market, search the provider
 * catalog, then record quantity/date with a backend auto-priced estimate.
 * All money shown comes from the backend; the browser never computes prices.
 */
export function AddInvestmentWizard({ onClose }: AddInvestmentWizardProps) {
  const { bumpDataVersion } = useDashboard();
  const titleId = useId();
  const listboxId = useId();
  const searchInputId = useId();

  const [entryTab, setEntryTab] = useState<"single" | "import">("single");
  const [step, setStep] = useState<Step>(1);
  const [market, setMarket] = useState<MarketCode>("IN");

  // Search state
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<MarketCandidateOut[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [listOpen, setListOpen] = useState(false);
  const [highlight, setHighlight] = useState(-1);
  const [selected, setSelected] = useState<MarketCandidateOut | null>(null);

  // Holding details
  const [quantity, setQuantity] = useState("");
  const [purchaseDate, setPurchaseDate] = useState(utcToday());
  const [fees, setFees] = useState("");
  const [accountId, setAccountId] = useState("");
  const [accounts, setAccounts] = useState<AccountOut[]>([]);

  // Price preview (user's exact fill price is required by default; the recorded
  // EOD close/NAV is fetched as a helper hint with a 1-click copy button).
  const [priceMode, setPriceMode] = useState<"auto" | "manual">("manual");
  const [manualPrice, setManualPrice] = useState("");
  const [preview, setPreview] = useState<PricePreviewOut | null>(null);
  const [previewState, setPreviewState] = useState<PreviewState>("idle");
  const [previewError, setPreviewError] = useState<string | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [success, setSuccess] = useState<QuickAddHoldingResultOut | null>(null);

  const listRef = useRef<HTMLUListElement>(null);

  // Keep the keyboard-highlighted option visible in the scrollable list.
  useEffect(() => {
    if (!listOpen || highlight < 0 || !listRef.current) return;
    const option = listRef.current.children[highlight] as HTMLElement | undefined;
    option?.scrollIntoView({ block: "nearest" });
  }, [highlight, listOpen]);

  // Optional: offer existing accounts; leaving the choice empty lets the
  // backend file the holding automatically (no account setup required).
  useEffect(() => {
    let active = true;
    void listAccounts()
      .then((list) => {
        if (active) setAccounts(list.filter((account) => account.is_active));
      })
      .catch(() => {
        if (active) setAccounts([]);
      });
    return () => {
      active = false;
    };
  }, []);

  // Debounced market search (>= 2 characters), race-safe.
  const selectedLabel = selected ? `${selected.symbol} — ${selected.name}` : "";
  useEffect(() => {
    if (step !== 2) return;
    const trimmed = query.trim();
    // The input mirrors the selected instrument; don't re-search that text.
    if (selected && trimmed === selectedLabel) return;
    if (trimmed.length < 2) {
      setResults([]);
      setSearching(false);
      setSearchError(null);
      return;
    }
    setSearching(true);
    let cancelled = false;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      searchMarket({ q: trimmed, market, limit: 10, signal: controller.signal })
        .then((list) => {
          if (cancelled) return;
          setResults(list);
          setSearchError(null);
          setHighlight(list.length > 0 ? 0 : -1);
          setListOpen(true);
        })
        .catch((err: unknown) => {
          if (cancelled || controller.signal.aborted) return;
          setSearchError(errorMessage(err));
          setResults([]);
        })
        .finally(() => {
          if (!cancelled) setSearching(false);
        });
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, market, step, selected, selectedLabel]);

  // Always fetch the recorded price hint for the selected instrument and date,
  // debounced and race-safe, so the user can verify or copy it into their exact
  // buy-price field.
  const quantityValid = DECIMAL_PATTERN.test(quantity.trim()) && quantity.trim() !== "0";
  useEffect(() => {
    if (step !== 3 || !selected) return;
    if (!purchaseDate) return;
    let cancelled = false;
    const controller = new AbortController();
    setPreviewState("loading");
    setPreviewError(null);
    const timer = setTimeout(() => {
      previewPrice({
        provider_code: selected.provider_code,
        exchange: selected.exchange,
        symbol: selected.symbol,
        asset_class: selected.asset_class,
        currency: selected.currency,
        purchase_date: purchaseDate,
        quantity: quantityValid ? quantity.trim() : undefined,
        provider_id: selected.provider_id ?? undefined,
      })
        .then((result) => {
          if (cancelled) return;
          setPreview(result);
          setPreviewState("ready");
        })
        .catch((err: unknown) => {
          if (cancelled || controller.signal.aborted) return;
          if (err instanceof ApiError && err.code === "price_unavailable") {
            setPreview(null);
            setPreviewState("unavailable");
          } else {
            setPreviewError(errorMessage(err));
            setPreviewState("error");
          }
        });
    }, 350);
    return () => {
      cancelled = true;
      clearTimeout(timer);
      controller.abort();
    };
  }, [step, selected, purchaseDate, quantity, quantityValid, priceMode]);

  // Any user edit invalidates previous submit feedback so an error (or
  // success) never describes superseded input.
  function clearSubmitFeedback() {
    setSubmitError(null);
    setSuccess(null);
  }

  function selectCandidate(candidate: MarketCandidateOut) {
    setSelected(candidate);
    setQuery(`${candidate.symbol} — ${candidate.name}`);
    setListOpen(false);
    setHighlight(-1);
    setPreview(null);
    setPreviewState("idle");
    setPriceMode("manual");
    setManualPrice("");
    clearSubmitFeedback();
  }

  function handleSearchKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!listOpen && results.length > 0) {
        setListOpen(true);
        return;
      }
      setHighlight((current) => {
        if (results.length === 0) return -1;
        const next =
          event.key === "ArrowDown"
            ? Math.min(current + 1, results.length - 1)
            : Math.max(current - 1, 0);
        return next;
      });
      return;
    }
    if (event.key === "Enter" && listOpen && highlight >= 0 && results[highlight]) {
      event.preventDefault();
      selectCandidate(results[highlight]);
      return;
    }
    if (event.key === "Escape" && listOpen) {
      // Consume Escape so the modal stays open while the list closes.
      event.stopPropagation();
      event.preventDefault();
      setListOpen(false);
    }
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (submitting || !selected) return;
    setSubmitError(null);
    setSuccess(null);

    const trimmedQuantity = quantity.trim();
    const trimmedFees = fees.trim();
    const trimmedManual = manualPrice.trim();
    const today = utcToday();

    if (!DECIMAL_PATTERN.test(trimmedQuantity) || trimmedQuantity === "0") {
      setSubmitError("Enter a valid quantity using digits and an optional decimal part.");
      return;
    }
    if (!purchaseDate) {
      setSubmitError("Enter the purchase date.");
      return;
    }
    if (purchaseDate > today) {
      setSubmitError("The purchase date cannot be in the future.");
      return;
    }
    if (trimmedFees && !DECIMAL_PATTERN.test(trimmedFees)) {
      setSubmitError("Enter fees as digits with an optional decimal part, or leave blank.");
      return;
    }
    const manualRequired =
      priceMode === "manual" || previewState === "unavailable" || previewState === "error";
    if (manualRequired && (!DECIMAL_PATTERN.test(trimmedManual) || trimmedManual === "0")) {
      setSubmitError("Enter the unit price you paid (digits with an optional decimal part).");
      return;
    }

    setSubmitting(true);
    try {
      const result = await quickAddHolding({
        provider_code: selected.provider_code,
        exchange: selected.exchange,
        symbol: selected.symbol,
        asset_class: selected.asset_class,
        currency: selected.currency,
        quantity: trimmedQuantity,
        purchase_date: purchaseDate,
        unit_price: manualRequired ? trimmedManual : undefined,
        fees_amount: trimmedFees || undefined,
        account_id: accountId || undefined,
        provider_id: selected.provider_id ?? undefined,
      });
      setSuccess(result);
      bumpDataVersion();
    } catch (err) {
      setSubmitError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  const canContinueStep2 = selected !== null;

  return (
    <Modal open onClose={onClose} labelledBy={titleId} panelClassName="max-w-2xl">
      {/* Header */}
      <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-4 dark:border-slate-700">
        <div>
          <h2 id={titleId} className="text-lg font-semibold text-slate-900 dark:text-slate-100">
            Add investment
          </h2>
          <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
            {entryTab === "import"
              ? "Bulk-import .csv or .xlsx exports from Groww, Zerodha, INDmoney or Binance."
              : success
              ? "Recorded with backend-computed provenance."
              : `Step ${step} of 3 — ${
                  step === 1 ? "choose a market" : step === 2 ? "find the instrument" : "quantity, date and price"
                }`}
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close add investment dialog"
          className="rounded-md p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
        >
          <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
            <path d="M6.28 5.22a.75.75 0 0 0-1.06 1.06L8.94 10l-3.72 3.72a.75.75 0 1 0 1.06 1.06L10 11.06l3.72 3.72a.75.75 0 1 0 1.06-1.06L11.06 10l3.72-3.72a.75.75 0 0 0-1.06-1.06L10 8.94 6.28 5.22Z" />
          </svg>
        </button>
      </div>

      {/* Mode switcher: single investment vs bulk broker import */}
      {!success ? (
        <div
          role="tablist"
          aria-label="Investment entry mode"
          className="flex gap-2 border-b border-slate-200 bg-slate-50/70 px-6 py-2.5 dark:border-slate-700 dark:bg-slate-900/60"
        >
          <button
            type="button"
            role="tab"
            aria-selected={entryTab === "single"}
            onClick={() => setEntryTab("single")}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
              entryTab === "single"
                ? "bg-blue-600 text-white shadow-sm"
                : "text-slate-700 hover:bg-slate-200/70 dark:text-slate-300 dark:hover:bg-slate-800"
            }`}
          >
            Add single investment
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={entryTab === "import"}
            onClick={() => setEntryTab("import")}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${
              entryTab === "import"
                ? "bg-blue-600 text-white shadow-sm"
                : "text-slate-700 hover:bg-slate-200/70 dark:text-slate-300 dark:hover:bg-slate-800"
            }`}
          >
            Bulk import (Groww / Zerodha / INDmoney / Binance)
          </button>
        </div>
      ) : null}

      {entryTab === "import" && !success ? (
        <div className="max-h-[75vh] overflow-y-auto px-6 py-5">
          <ImportCsvPanel />
        </div>
      ) : success ? (
        <div className="overflow-y-auto px-6 py-6" data-testid="quick-add-success">
          <div className="flex items-start gap-3">
            <span
              aria-hidden="true"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-emerald-700 dark:bg-emerald-900 dark:text-emerald-300"
            >
              <svg viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
                <path
                  fillRule="evenodd"
                  d="M16.704 4.153a.75.75 0 0 1 .143 1.052l-8 10.5a.75.75 0 0 1-1.127.075l-4.5-4.5a.75.75 0 0 1 1.06-1.06l3.894 3.893 7.48-9.817a.75.75 0 0 1 1.05-.143Z"
                  clipRule="evenodd"
                />
              </svg>
            </span>
            <div>
              <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                {success.instrument.name} recorded
              </h3>
              <p className="mt-1 text-sm text-slate-700 dark:text-slate-300">
                {formatDecimal(success.transaction.quantity ?? "")}{" "}
                {success.instrument.currency === "INR" ? "units" : success.instrument.currency} ·
                bought {formatDate(success.transaction.trade_date)} ·{" "}
                {success.auto_priced
                  ? "auto-priced from a recorded market price"
                  : "priced with your entered unit price (user-entered)"}
              </p>
              {success.price_note ? (
                <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">{success.price_note}</p>
              ) : null}
              {success.market_data_warnings.length > 0 ? (
                <div className="mt-3 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-950 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-100">
                  <p className="font-semibold">Market data warnings</p>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4">
                    {success.market_data_warnings.map((warning) => (
                      <li key={warning}>{warning}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              <p className="mt-3 text-xs text-slate-600 dark:text-slate-400">
                Filed under <span className="font-medium">{success.account.label}</span> ·{" "}
                {success.portfolio.name}
              </p>
            </div>
          </div>
          <div className="mt-6 flex justify-end">
            <button
              type="button"
              onClick={onClose}
              className="min-h-11 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
            >
              Done
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="flex min-h-0 flex-1 flex-col">
          <div className="flex-1 overflow-y-auto px-6 py-5">
            {step === 1 ? (
              <fieldset>
                <legend className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  What are you adding?
                </legend>
                <div className="mt-3 grid gap-3">
                  {MARKET_OPTIONS.map((option) => (
                    <label
                      key={option.code}
                      className={`flex cursor-pointer items-start gap-3 rounded-lg border p-4 transition-colors ${
                        market === option.code
                          ? "border-blue-600 bg-blue-50/70 ring-1 ring-blue-600 dark:border-blue-500 dark:bg-blue-950/40"
                          : "border-slate-300 hover:border-slate-400 dark:border-slate-700 dark:hover:border-slate-600"
                      }`}
                    >
                      <input
                        type="radio"
                        name="market"
                        value={option.code}
                        checked={market === option.code}
                        onChange={() => {
                          setMarket(option.code);
                          setSelected(null);
                          setResults([]);
                          setQuery("");
                          clearSubmitFeedback();
                        }}
                        className="mt-1 h-4 w-4 border-slate-400 text-blue-600 focus:ring-blue-600"
                      />
                      <span>
                        <span className="block text-sm font-semibold text-slate-900 dark:text-slate-100">
                          {option.title}
                        </span>
                        <span className="mt-0.5 block text-xs text-slate-600 dark:text-slate-400">
                          {option.description}
                        </span>
                        <span className="mt-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
                          {option.freshnessNote}
                        </span>
                      </span>
                    </label>
                  ))}
                </div>
              </fieldset>
            ) : null}

            {step === 2 ? (
              <div className="space-y-4">
                <div>
                  <label htmlFor={searchInputId} className={LABEL_CLASS}>
                    Search {market === "MF" ? "mutual funds" : market === "US" ? "US stocks & ETFs" : market === "CR" ? "cryptocurrency" : "Indian stocks & ETFs"}
                  </label>
                  <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
                    Type at least 2 characters — symbol, name or {market === "MF" ? "scheme code" : market === "IN" ? "ISIN" : market === "CR" ? "coin id/symbol" : "ticker"}.
                  </p>
                  <input
                    id={searchInputId}
                    type="text"
                    role="combobox"
                    aria-expanded={listOpen}
                    aria-controls={listboxId}
                    aria-autocomplete="list"
                    aria-activedescendant={
                      listOpen && highlight >= 0 && results[highlight]
                        ? `${listboxId}-option-${highlight}`
                        : undefined
                    }
                    autoComplete="off"
                    value={query}
                    onChange={(event) => {
                      setQuery(event.target.value);
                      setSelected(null);
                      setListOpen(false);
                      clearSubmitFeedback();
                    }}
                    onKeyDown={handleSearchKeyDown}
                    placeholder={market === "MF" ? "e.g. HDFC Top 100" : market === "CR" ? "e.g. bitcoin or BTC" : "e.g. RELIANCE or AAPL"}
                    className={INPUT_CLASS}
                  />
                  {searchError ? (
                    <p role="alert" className="mt-2 text-xs text-red-800 dark:text-red-300">
                      Search failed: {searchError}
                    </p>
                  ) : null}
                  {searching ? (
                    <p className="mt-2 text-xs text-slate-600 dark:text-slate-400" role="status">
                      Searching…
                    </p>
                  ) : null}
                  {listOpen && results.length > 0 ? (
                    <ul
                      ref={listRef}
                      id={listboxId}
                      role="listbox"
                      aria-label="Search results"
                      className="mt-2 max-h-64 overflow-y-auto rounded-md border border-slate-300 bg-white shadow-lg dark:border-slate-600 dark:bg-slate-800"
                    >
                      {results.map((candidate, index) => (
                        <li
                          key={`${candidate.provider_code}-${candidate.exchange}-${candidate.symbol}`}
                          id={`${listboxId}-option-${index}`}
                          role="option"
                          aria-selected={index === highlight}
                          onMouseEnter={() => setHighlight(index)}
                          onMouseDown={(event) => {
                            event.preventDefault();
                            selectCandidate(candidate);
                          }}
                          className={`flex cursor-pointer items-center justify-between gap-3 px-3 py-2 text-sm ${
                            index === highlight
                              ? "bg-blue-50 dark:bg-blue-950"
                              : "hover:bg-slate-50 dark:hover:bg-slate-700"
                          }`}
                        >
                          <span className="min-w-0">
                            <span className="block truncate font-medium text-slate-900 dark:text-slate-100">
                              {candidate.name}
                            </span>
                            <span className="block truncate text-xs text-slate-600 dark:text-slate-400">
                              <span className="font-mono">{candidate.symbol}</span> ·{" "}
                              {candidate.exchange} · {humanize(candidate.asset_class)}
                            </span>
                          </span>
                          {candidate.latest_price !== null ? (
                            <span className="shrink-0 text-right text-xs">
                              <span className="block font-mono font-semibold text-slate-900 dark:text-slate-100">
                                {formatDecimal(candidate.latest_price)}
                              </span>
                              {candidate.latest_price_freshness ? (
                                <FreshnessBadge freshness={candidate.latest_price_freshness} className="mt-0.5" />
                              ) : null}
                            </span>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                  {listOpen && !searching && results.length === 0 && query.trim().length >= 2 && !searchError ? (
                    <p className="mt-2 text-xs text-slate-600 dark:text-slate-400" role="status">
                      No matches found. Try a different symbol or name.
                    </p>
                  ) : null}
                </div>

                {selected ? <InstrumentCard candidate={selected} /> : null}
              </div>
            ) : null}

            {step === 3 && selected ? (
              <div className="space-y-5">
                <InstrumentCard candidate={selected} />

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="quick-add-quantity" className={LABEL_CLASS}>
                      Quantity ({selected.currency === "INR" ? "units" : selected.currency})
                    </label>
                    <input
                      id="quick-add-quantity"
                      type="text"
                      inputMode="decimal"
                      autoComplete="off"
                      required
                      value={quantity}
                      onChange={(event) => {
                        setQuantity(event.target.value);
                        clearSubmitFeedback();
                      }}
                      placeholder="e.g. 10 or 12.5"
                      className={INPUT_CLASS}
                      aria-describedby="quick-add-quantity-hint"
                    />
                    <p id="quick-add-quantity-hint" className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                      Mutual funds accept fractional units.
                    </p>
                  </div>
                  <div>
                    <label htmlFor="quick-add-date" className={LABEL_CLASS}>
                      Purchase date
                    </label>
                    <input
                      id="quick-add-date"
                      type="date"
                      required
                      max={utcToday()}
                      value={purchaseDate}
                      onChange={(event) => {
                        setPurchaseDate(event.target.value);
                        clearSubmitFeedback();
                      }}
                      className={INPUT_CLASS}
                      aria-describedby="quick-add-date-hint"
                    />
                    <p id="quick-add-date-hint" className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                      Non-trading days (weekends, holidays) use the last available close or NAV on
                      or before this date, with the actual price date shown.
                    </p>
                  </div>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="quick-add-fees" className={LABEL_CLASS}>
                      Fees (optional, {selected.currency})
                    </label>
                    <input
                      id="quick-add-fees"
                      type="text"
                      inputMode="decimal"
                      autoComplete="off"
                      value={fees}
                      onChange={(event) => {
                        setFees(event.target.value);
                        clearSubmitFeedback();
                      }}
                      placeholder="0"
                      className={INPUT_CLASS}
                    />
                  </div>
                  <div>
                    <label htmlFor="quick-add-account" className={LABEL_CLASS}>
                      Account (optional)
                    </label>
                    <select
                      id="quick-add-account"
                      value={accountId}
                      onChange={(event) => {
                        setAccountId(event.target.value);
                        clearSubmitFeedback();
                      }}
                      className={INPUT_CLASS}
                    >
                      <option value="">Let D-worth file it automatically</option>
                      {accounts.map((account) => (
                        <option key={account.id} value={account.id}>
                          {account.label} ({account.currency})
                        </option>
                      ))}
                    </select>
                    <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                      You do not need to set up an account for your first holding.
                    </p>
                  </div>
                </div>

                {/* Price panel */}
                <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-700">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                      Unit price
                    </h3>
                    {previewState === "ready" && priceMode === "auto" ? (
                      <button
                        type="button"
                        onClick={() => {
                          setPriceMode("manual");
                          setManualPrice(preview?.unit_price ?? "");
                          clearSubmitFeedback();
                        }}
                        className="text-xs font-medium text-blue-700 underline-offset-2 hover:underline dark:text-blue-300"
                      >
                        Enter price manually
                      </button>
                    ) : null}
                    {priceMode === "manual" ? (
                      <button
                        type="button"
                        onClick={() => {
                          setPriceMode("auto");
                          clearSubmitFeedback();
                        }}
                        className="text-xs font-medium text-blue-700 underline-offset-2 hover:underline dark:text-blue-300"
                      >
                        Use recorded price
                      </button>
                    ) : null}
                  </div>

                  {previewState === "loading" ? (
                    <p className="mt-2 text-sm text-slate-600 dark:text-slate-400" role="status">
                      Fetching the recorded price for {formatDate(purchaseDate)}…
                    </p>
                  ) : null}

                  {previewState === "idle" && priceMode === "auto" && !preview ? (
                    <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
                      Enter a purchase date to fetch the recorded price.
                    </p>
                  ) : null}

                  {previewState === "error" ? (
                    <div className="mt-2 space-y-2">
                      <div role="alert">
                        <p className="text-sm text-red-800 dark:text-red-300">
                          Price lookup failed: {previewError}
                        </p>
                        <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                          You can still continue with a manually entered price below.
                        </p>
                      </div>
                      <div>
                        <label htmlFor="quick-add-manual-price" className={LABEL_CLASS}>
                          Unit price you paid ({selected.currency}) — user-entered
                        </label>
                        <input
                          id="quick-add-manual-price"
                          type="text"
                          inputMode="decimal"
                          autoComplete="off"
                          value={manualPrice}
                          onChange={(event) => {
                            setManualPrice(event.target.value);
                            clearSubmitFeedback();
                          }}
                          placeholder="e.g. 1250.50"
                          className={INPUT_CLASS}
                        />
                      </div>
                    </div>
                  ) : null}

                  {previewState === "ready" && preview ? (
                    <div className="mt-2 space-y-2">
                      {priceMode === "auto" ? (
                        <>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-lg font-bold text-slate-900 dark:text-slate-100">
                              {formatDecimal(preview.unit_price)}{" "}
                              <span className="text-sm font-normal text-slate-600 dark:text-slate-400">
                                {preview.instrument.currency}
                              </span>
                            </span>
                            <FreshnessBadge freshness={preview.freshness} />
                            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                              {priceKindLabel(preview.price_kind)}
                            </span>
                          </div>
                          <p className="text-xs text-slate-700 dark:text-slate-300">
                            Actual price date:{" "}
                            <time dateTime={preview.price_date} className="font-medium">
                              {formatDate(preview.price_date)}
                            </time>{" "}
                            · {preview.unit_price_source === "provider_eod" ? "provider EOD close" : "provider quote"}
                          </p>
                          <SourceLabel source={preview.source} className="block" />
                          {quantityValid ? (
                            preview.estimated_amount !== null ? (
                              <p className="text-sm text-slate-800 dark:text-slate-200">
                                Estimated amount:{" "}
                                <span className="font-mono font-semibold" title="Backend estimate; the server records the authoritative amount">
                                  {formatDecimal(preview.estimated_amount)}
                                </span>{" "}
                                <span className="text-xs text-slate-600 dark:text-slate-400">(before fees and taxes)</span>
                              </p>
                            ) : (
                              <p className="text-sm text-slate-800 dark:text-slate-200">
                                Estimated amount:{" "}
                                <span className="font-medium text-slate-600 dark:text-slate-400">
                                  Not available
                                </span>{" "}
                                <span className="text-xs text-slate-600 dark:text-slate-400">
                                  (the server could not compute an estimate for this quantity; the recorded transaction amount stays authoritative)
                                </span>
                              </p>
                            )
                          ) : null}
                          {preview.note ? (
                            <p className="rounded-md bg-sky-50 px-3 py-2 text-xs text-sky-950 dark:bg-sky-950 dark:text-sky-100">
                              {preview.note}
                            </p>
                          ) : null}
                          <p className="text-xs text-slate-600 dark:text-slate-400">
                            Prices are recorded market data (often EOD), never live estimates.
                          </p>
                        </>
                      ) : null}

                      {priceMode === "manual" ? (
                        <div className="space-y-2.5">
                          <div>
                            <label htmlFor="quick-add-manual-price" className={LABEL_CLASS}>
                              Exact unit price you paid ({selected.currency}) — required
                            </label>
                            <input
                              id="quick-add-manual-price"
                              type="text"
                              inputMode="decimal"
                              autoComplete="off"
                              required
                              value={manualPrice}
                              onChange={(event) => {
                                setManualPrice(event.target.value);
                                clearSubmitFeedback();
                              }}
                              placeholder="Enter your broker fill price, e.g. 134.50"
                              className={INPUT_CLASS}
                            />
                            <p className="mt-1 text-xs text-violet-800 dark:text-violet-300">
                              Manual prices are labelled as user-entered so your P&amp;L reflects
                              what you actually paid, never an approximated holiday/EOD close.
                            </p>
                          </div>
                          <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800/60 dark:text-slate-300">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div>
                                <span className="font-semibold">Reference {priceKindLabel(preview.price_kind)}:</span>{" "}
                                <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">
                                  {formatDecimal(preview.unit_price)} {preview.instrument.currency}
                                </span>{" "}
                                <FreshnessBadge freshness={preview.freshness} />
                                <div className="mt-0.5 text-[11px] text-slate-600 dark:text-slate-400">
                                  Actual price date:{" "}
                                  <time dateTime={preview.price_date} className="font-medium">
                                    {formatDate(preview.price_date)}
                                  </time>{" "}
                                  · <SourceLabel source={preview.source} />
                                </div>
                              </div>
                              <button
                                type="button"
                                onClick={() => {
                                  setManualPrice(preview.unit_price);
                                  clearSubmitFeedback();
                                }}
                                className="rounded-md border border-blue-600 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-50 dark:border-blue-400 dark:text-blue-300 dark:hover:bg-blue-950"
                              >
                                Use reference price
                              </button>
                            </div>
                            {preview.note ? (
                              <p className="mt-1.5 text-[11px] text-sky-900 dark:text-sky-200">
                                {preview.note}
                              </p>
                            ) : null}
                          </div>
                        </div>
                      ) : null}
                    </div>
                  ) : null}

                  {previewState === "unavailable" ? (
                    <div className="mt-2 space-y-2">
                      <p className="rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-950 dark:bg-amber-950 dark:text-amber-100">
                        No recorded price is available for this instrument and date. Enter the price
                        you paid — it will be labelled as user-entered. Prices are never fabricated.
                      </p>
                      <div>
                        <label htmlFor="quick-add-manual-price" className={LABEL_CLASS}>
                          Unit price you paid ({selected.currency}) — user-entered
                        </label>
                        <input
                          id="quick-add-manual-price"
                          type="text"
                          inputMode="decimal"
                          autoComplete="off"
                          value={manualPrice}
                          onChange={(event) => {
                            setManualPrice(event.target.value);
                            clearSubmitFeedback();
                          }}
                          placeholder="e.g. 1250.50"
                          className={INPUT_CLASS}
                        />
                      </div>
                    </div>
                  ) : null}
                </div>

                {submitError ? (
                  <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-900 dark:bg-red-950/60 dark:text-red-200">
                    {submitError}
                  </p>
                ) : null}
              </div>
            ) : null}
          </div>

          {/* Footer navigation */}
          <div className="flex items-center justify-between gap-3 border-t border-slate-200 px-6 py-4 dark:border-slate-700">
            {step > 1 ? (
              <button
                type="button"
                onClick={() => setStep((value) => (value === 3 ? 2 : 1))}
                className="min-h-11 rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                Back
              </button>
            ) : (
              <span />
            )}
            <div className="flex items-center gap-2">
              {step < 3 ? (
                <button
                  type="button"
                  onClick={() => {
                    if (step === 1) {
                      setStep(2);
                    } else if (step === 2 && canContinueStep2) {
                      setStep(3);
                    }
                  }}
                  disabled={step === 2 && !canContinueStep2}
                  className="min-h-11 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Continue
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={submitting || !selected}
                  className="min-h-11 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {submitting ? "Saving…" : "Add holding"}
                </button>
              )}
            </div>
          </div>
        </form>
      )}
    </Modal>
  );
}



