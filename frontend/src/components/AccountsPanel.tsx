"use client";

import { useState, type FormEvent } from "react";

import {
  ApiError,
  createAccount,
  createPortfolio,
  createProviderAccountLink,
  disableProviderAccountLink,
} from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { humanize } from "@/lib/format";
import type {
  AccountOut,
  AccountType,
  PortfolioOut,
  ProviderAccountLinkOut,
} from "@/lib/types";

const MANUAL_ACCOUNT_TYPES: AccountType[] = [
  "cash",
  "cash_wallet",
  "gold_physical",
  "fixed_deposit",
  "other",
];
const AUTOMATIC_ACCOUNT_TYPES: AccountType[] = [
  "indian_broker",
  "us_broker",
  "mutual_fund_folio",
  "other",
];

interface AccountsPanelProps {
  portfolios: PortfolioOut[];
  accounts: AccountOut[];
  providerLinks: ProviderAccountLinkOut[];
  onChanged: () => Promise<void>;
  onUnauthorized: () => void;
}

const INPUT_CLASS =
  "mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100";
const LABEL_CLASS = "block text-sm font-medium text-slate-800 dark:text-slate-200";
const PRIMARY_BUTTON_CLASS =
  "inline-flex min-h-11 items-center justify-center rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-900 disabled:cursor-not-allowed disabled:opacity-60 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white";
const SECONDARY_BUTTON_CLASS =
  "inline-flex min-h-9 items-center justify-center rounded-md border border-slate-400 bg-white px-3 py-1.5 text-sm font-medium text-slate-900 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700 disabled:cursor-not-allowed disabled:opacity-60 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700";

/** Portfolio and account setup needed for the Phase 1 journey. */
export function AccountsPanel({
  portfolios,
  accounts,
  providerLinks,
  onChanged,
  onUnauthorized,
}: AccountsPanelProps) {
  // --- portfolio form -------------------------------------------------------
  const [portfolioName, setPortfolioName] = useState("");
  const [portfolioDefault, setPortfolioDefault] = useState(false);
  const [portfolioBusy, setPortfolioBusy] = useState(false);
  const [portfolioError, setPortfolioError] = useState<string | null>(null);
  const [portfolioNotice, setPortfolioNotice] = useState<string | null>(null);

  // --- account form ---------------------------------------------------------
  const [portfolioId, setPortfolioId] = useState("");
  const [entryMode, setEntryMode] = useState<"manual" | "automatic">("manual");
  const [accountType, setAccountType] = useState<AccountType>("cash");
  const [label, setLabel] = useState("");
  const [currency, setCurrency] = useState("INR");
  const [linkFixture, setLinkFixture] = useState(false);
  const [externalRef, setExternalRef] = useState("");
  const [accountBusy, setAccountBusy] = useState(false);
  const [accountError, setAccountError] = useState<string | null>(null);
  const [accountNotice, setAccountNotice] = useState<string | null>(null);
  const [linkBusyId, setLinkBusyId] = useState<string | null>(null);

  // Derive the effective portfolio selection instead of synchronously setting
  // state inside an effect. This keeps stale IDs from selecting a portfolio
  // while portfolios are refreshed, and avoids cascading renders.
  const defaultPortfolio = portfolios.find((portfolio) => portfolio.is_default) ?? portfolios[0];
  const effectivePortfolioId =
    portfolioId && portfolios.some((portfolio) => portfolio.id === portfolioId)
      ? portfolioId
      : (defaultPortfolio?.id ?? "");

  const portfolioNameById = new Map(portfolios.map((item) => [item.id, item.name]));
  const typeOptions = entryMode === "manual" ? MANUAL_ACCOUNT_TYPES : AUTOMATIC_ACCOUNT_TYPES;

  function handleEntryModeChange(mode: "manual" | "automatic") {
    setEntryMode(mode);
    setAccountType(mode === "manual" ? "cash" : "indian_broker");
    setLinkFixture(mode === "automatic");
    setAccountError(null);
    setAccountNotice(null);
  }

  async function handlePortfolioSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (portfolioBusy) return;
    setPortfolioError(null);
    setPortfolioNotice(null);
    const trimmed = portfolioName.trim();
    if (!trimmed) {
      setPortfolioError("Enter a portfolio name.");
      return;
    }
    setPortfolioBusy(true);
    try {
      await createPortfolio({ name: trimmed, base_currency: "INR", is_default: portfolioDefault });
      setPortfolioName("");
      setPortfolioDefault(false);
      setPortfolioNotice("Portfolio created.");
      await onChanged();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      setPortfolioError(errorMessage(err));
    } finally {
      setPortfolioBusy(false);
    }
  }

  async function handleAccountSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (accountBusy) return;
    setAccountError(null);
    setAccountNotice(null);

    if (!effectivePortfolioId) {
      setAccountError("Create a portfolio before adding an account.");
      return;
    }
    const trimmedLabel = label.trim();
    if (!trimmedLabel) {
      setAccountError("Enter an account label.");
      return;
    }
    const normalizedCurrency = currency.trim().toUpperCase();
    if (!/^[A-Z]{3}$/.test(normalizedCurrency)) {
      setAccountError("Enter a 3-letter currency code, for example INR or USD.");
      return;
    }
    const shouldLink = entryMode === "automatic" && linkFixture;
    if (shouldLink && !externalRef.trim()) {
      setAccountError("Enter an external account reference to link the fixture provider.");
      return;
    }

    setAccountBusy(true);
    try {
      const created = await createAccount({
        portfolio_id: effectivePortfolioId,
        account_type: accountType,
        label: trimmedLabel,
        currency: normalizedCurrency,
        entry_mode: entryMode,
      });
      let linkError: string | null = null;
      if (shouldLink) {
        try {
          await createProviderAccountLink({
            provider_code: "fixture",
            account_id: created.id,
            external_account_ref: externalRef.trim(),
          });
        } catch (err) {
          if (err instanceof ApiError && err.status === 401) {
            onUnauthorized();
            return;
          }
          linkError = errorMessage(err);
        }
      }
      if (linkError) {
        setAccountError(
          `Account "${created.label}" was created, but linking the fixture provider failed: ${linkError}`,
        );
      } else {
        setAccountNotice(
          shouldLink
            ? "Account created and linked to the fixture provider."
            : "Account created.",
        );
      }
      setLabel("");
      setExternalRef("");
      await onChanged();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      setAccountError(errorMessage(err));
    } finally {
      setAccountBusy(false);
    }
  }

  async function handleDisableLink(linkId: string) {
    if (linkBusyId) return;
    setLinkBusyId(linkId);
    setAccountError(null);
    setAccountNotice(null);
    try {
      await disableProviderAccountLink(linkId);
      setAccountNotice("Provider link disabled.");
      await onChanged();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      setAccountError(errorMessage(err));
    } finally {
      setLinkBusyId(null);
    }
  }

  return (
    <section aria-labelledby="accounts-heading" className="space-y-4">
      <div>
        <h2 id="accounts-heading" className="text-lg font-semibold text-slate-900 dark:text-slate-100">
          Portfolios &amp; accounts
        </h2>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Manual accounts use entered valuations. Automatic accounts receive data from a linked
          provider (fixture adapter in Phase 1).
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Portfolios */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">Portfolios</h3>
          {portfolios.length === 0 ? (
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
              No portfolios yet. Create one to group your accounts.
            </p>
          ) : (
            <ul className="mt-3 space-y-2">
              {portfolios.map((portfolio) => (
                <li
                  key={portfolio.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 px-3 py-2 text-sm dark:border-slate-700"
                >
                  <span className="font-medium text-slate-900 dark:text-slate-100">{portfolio.name}</span>
                  <span className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
                    <span>{portfolio.base_currency}</span>
                    {portfolio.is_default ? (
                      <span className="rounded-full bg-blue-100 px-2 py-0.5 font-semibold text-blue-900 dark:bg-blue-900 dark:text-blue-100">
                        Default
                      </span>
                    ) : null}
                  </span>
                </li>
              ))}
            </ul>
          )}

          <form
            onSubmit={handlePortfolioSubmit}
            noValidate
            aria-label="Create portfolio"
            className="mt-5 space-y-3 border-t border-slate-200 pt-4 dark:border-slate-700"
          >
            <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Create portfolio</h4>
            {portfolioError ? (
              <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-900 dark:bg-red-950/60 dark:text-red-200">
                {portfolioError}
              </p>
            ) : null}
            {portfolioNotice ? (
              <p role="status" className="rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
                {portfolioNotice}
              </p>
            ) : null}
            <div>
              <label htmlFor="portfolio-name" className={LABEL_CLASS}>
                Portfolio name
              </label>
              <input
                id="portfolio-name"
                name="portfolio-name"
                type="text"
                maxLength={200}
                value={portfolioName}
                onChange={(event) => setPortfolioName(event.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <label className="flex items-center gap-2 text-sm text-slate-800 dark:text-slate-200">
              <input
                type="checkbox"
                checked={portfolioDefault}
                onChange={(event) => setPortfolioDefault(event.target.checked)}
                className="h-4 w-4 rounded border-slate-400"
              />
              Set as default portfolio
            </label>
            <button type="submit" disabled={portfolioBusy} className={PRIMARY_BUTTON_CLASS}>
              {portfolioBusy ? "Creating…" : "Create portfolio"}
            </button>
          </form>
        </div>

        {/* Accounts */}
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">Accounts</h3>
          {accounts.length === 0 ? (
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
              No accounts yet. Add a manual account for cash, gold or fixed deposits, or an
              automatic account linked to the fixture provider.
            </p>
          ) : (
            <ul className="mt-3 space-y-2">
              {accounts.map((account) => {
                const links = providerLinks.filter((link) => link.account_id === account.id);
                return (
                  <li key={account.id} className="rounded-md border border-slate-200 px-3 py-2 text-sm dark:border-slate-700">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium text-slate-900 dark:text-slate-100">{account.label}</span>
                      <span className="flex flex-wrap items-center gap-1.5 text-xs">
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 font-medium text-slate-800 dark:bg-slate-800 dark:text-slate-200">
                          {humanize(account.entry_mode)}
                        </span>
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 font-medium text-slate-800 dark:bg-slate-800 dark:text-slate-200">
                          {humanize(account.account_type)}
                        </span>
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 font-medium text-slate-800 dark:bg-slate-800 dark:text-slate-200">
                          {account.currency}
                        </span>
                        {!account.is_active ? (
                          <span className="rounded-full bg-slate-200 px-2 py-0.5 font-medium text-slate-700 dark:bg-slate-700 dark:text-slate-200">
                            Inactive
                          </span>
                        ) : null}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                      Portfolio: {portfolioNameById.get(account.portfolio_id) ?? "—"}
                      {account.institution_name ? ` · ${account.institution_name}` : ""}
                    </p>
                    {links.length > 0 ? (
                      <ul className="mt-2 space-y-1">
                        {links.map((link) => (
                          <li
                            key={link.id}
                            className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-700 dark:text-slate-300"
                          >
                            <span>
                              Provider link: <span className="font-medium">{link.provider_code}</span>{" "}
                              · ref {link.external_account_ref} · {link.status}
                            </span>
                            {link.status === "active" ? (
                              <button
                                type="button"
                                onClick={() => handleDisableLink(link.id)}
                                disabled={linkBusyId === link.id}
                                aria-label={`Disable ${link.provider_code} link for ${account.label}`}
                                className={SECONDARY_BUTTON_CLASS}
                              >
                                {linkBusyId === link.id ? "Disabling…" : "Disable link"}
                              </button>
                            ) : null}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          )}

          <form
            onSubmit={handleAccountSubmit}
            noValidate
            aria-label="Create account"
            className="mt-5 space-y-3 border-t border-slate-200 pt-4 dark:border-slate-700"
          >
            <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Create account</h4>
            {accountError ? (
              <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-900 dark:bg-red-950/60 dark:text-red-200">
                {accountError}
              </p>
            ) : null}
            {accountNotice ? (
              <p role="status" className="rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
                {accountNotice}
              </p>
            ) : null}
            <div>
              <label htmlFor="account-portfolio" className={LABEL_CLASS}>
                Portfolio
              </label>
              <select
                id="account-portfolio"
                name="account-portfolio"
                value={effectivePortfolioId}
                onChange={(event) => setPortfolioId(event.target.value)}
                disabled={portfolios.length === 0}
                className={INPUT_CLASS}
              >
                {portfolios.length === 0 ? <option value="">No portfolios yet</option> : null}
                {portfolios.map((portfolio) => (
                  <option key={portfolio.id} value={portfolio.id}>
                    {portfolio.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor="account-label" className={LABEL_CLASS}>
                Account label
              </label>
              <input
                id="account-label"
                name="account-label"
                type="text"
                maxLength={200}
                value={label}
                onChange={(event) => setLabel(event.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="account-entry-mode" className={LABEL_CLASS}>
                  Entry mode
                </label>
                <select
                  id="account-entry-mode"
                  name="account-entry-mode"
                  value={entryMode}
                  onChange={(event) =>
                    handleEntryModeChange(event.target.value as "manual" | "automatic")
                  }
                  className={INPUT_CLASS}
                >
                  <option value="manual">Manual</option>
                  <option value="automatic">Automatic</option>
                </select>
              </div>
              <div>
                <label htmlFor="account-type" className={LABEL_CLASS}>
                  Account type
                </label>
                <select
                  id="account-type"
                  name="account-type"
                  value={accountType}
                  onChange={(event) => setAccountType(event.target.value as AccountType)}
                  className={INPUT_CLASS}
                >
                  {typeOptions.map((option) => (
                    <option key={option} value={option}>
                      {humanize(option)}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label htmlFor="account-currency" className={LABEL_CLASS}>
                Currency
              </label>
              <input
                id="account-currency"
                name="account-currency"
                type="text"
                maxLength={3}
                autoComplete="off"
                aria-describedby="account-currency-hint"
                value={currency}
                onChange={(event) =>
                  setCurrency(event.target.value.toUpperCase().replace(/[^A-Z]/g, "").slice(0, 3))
                }
                className={`${INPUT_CLASS} uppercase sm:max-w-[8rem]`}
              />
              <p id="account-currency-hint" className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                3-letter ISO code, for example INR or USD.
              </p>
            </div>

            {entryMode === "automatic" ? (
              <div className="space-y-2 rounded-md bg-slate-50 p-3 dark:bg-slate-800">
                <label className="flex items-center gap-2 text-sm text-slate-800 dark:text-slate-200">
                  <input
                    type="checkbox"
                    checked={linkFixture}
                    onChange={(event) => setLinkFixture(event.target.checked)}
                    className="h-4 w-4 rounded border-slate-400"
                  />
                  Link this account to the fixture provider
                </label>
                {linkFixture ? (
                  <div>
                    <label htmlFor="account-external-ref" className={LABEL_CLASS}>
                      External account reference
                    </label>
                    <input
                      id="account-external-ref"
                      name="account-external-ref"
                      type="text"
                      maxLength={200}
                      placeholder="e.g. demo-in-1"
                      value={externalRef}
                      onChange={(event) => setExternalRef(event.target.value)}
                      className={INPUT_CLASS}
                    />
                  </div>
                ) : null}
              </div>
            ) : null}

            <button type="submit" disabled={accountBusy} className={PRIMARY_BUTTON_CLASS}>
              {accountBusy ? "Creating…" : "Create account"}
            </button>
          </form>
        </div>
      </div>
    </section>
  );
}
