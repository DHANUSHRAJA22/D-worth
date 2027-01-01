import { expect, test, type Page, type Route } from "@playwright/test";

import { collectConsoleErrors, openSection, signIn } from "./helpers";

interface RecordedCall {
  method: string;
  path: string;
  query: Record<string, string>;
  body: Record<string, unknown> | null;
  headers: Record<string, string>;
}

interface ApiMockState {
  calls: RecordedCall[];
  quickAddCalls: RecordedCall[];
  purchaseDate: string;
  priceDate: string;
}

const USER_ID = "11111111-1111-4111-8111-111111111111";
const PORTFOLIO_ID = "22222222-2222-4222-8222-222222222222";
const ACCOUNT_ID = "33333333-3333-4333-8333-333333333333";
const INSTRUMENT_ID = "44444444-4444-4444-8444-444444444444";
const TRANSACTION_ID = "55555555-5555-4555-8555-555555555555";

const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

function utcDateDaysAgo(days: number): string {
  const now = new Date();
  const todayUtc = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
  return new Date(todayUtc - days * 86_400_000).toISOString().slice(0, 10);
}

function utcTodayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

/** Mirrors the frontend's display-only UTC date formatter. */
function formatUtcDate(isoDate: string): string {
  const [year, month, day] = isoDate.split("-");
  return `${day} ${MONTHS[Number(month) - 1]} ${year}`;
}

function parseJsonBody(route: Route): Record<string, unknown> | null {
  const raw = route.request().postData();
  if (!raw) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    return parsed !== null && typeof parsed === "object"
      ? (parsed as Record<string, unknown>)
      : null;
  } catch {
    return null;
  }
}

function candidate(latestPrice: string, latestPriceDate: string) {
  return {
    provider_code: "tejhq",
    market: "IN",
    exchange: "NSE",
    symbol: "ONGC",
    name: "Oil and Natural Gas Corporation Limited",
    isin: "INE213A01029",
    asset_class: "indian_equity",
    currency: "INR",
    latest_price: latestPrice,
    latest_price_date: latestPriceDate,
    latest_price_source: "tejhq",
    latest_price_freshness: "eod",
    former_symbol: null,
  };
}

function marketStatusPayload() {
  return {
    generated_at: "2026-12-30T10:00:00Z",
    providers: [
      {
        code: "tejhq",
        name: "TejHQ Indian EOD Equity Prices (NSE/BSE)",
        markets: ["IN"],
        freshness: "eod",
        configured: false,
        status: "keyless",
        detail: "Keyless tier: status/snapshot/ohlcv with shared daily quota",
        data_as_of: "2026-12-29T10:00:00Z",
        // Unknown extra fields must never be rendered by the UI.
        api_key: "mock-secret-should-never-render",
      },
      {
        code: "amfi",
        name: "AMFI India Daily Mutual Fund NAV",
        markets: ["MF"],
        freshness: "eod",
        configured: true,
        status: "available",
        detail: "Official keyless AMFI NAV publication",
        data_as_of: null,
        secret_token: "another-mock-secret",
      },
      {
        code: "twelvedata",
        name: "Twelve Data EOD/Delayed Quotes",
        markets: ["US"],
        freshness: "delayed",
        configured: false,
        status: "unconfigured",
        detail: "US market-data API key is not configured",
        data_as_of: null,
      },
      {
        code: "finnhub",
        name: "Finnhub US Stock & ETF Quotes",
        markets: ["US"],
        freshness: "delayed",
        configured: false,
        status: "unconfigured",
        detail: "US quote API key is not configured",
        data_as_of: null,
      },
      {
        code: "frankfurter_ecb",
        name: "Frankfurter / ECB Daily FX Reference Rates",
        markets: ["FX"],
        freshness: "eod",
        configured: true,
        status: "available",
        detail: "Official keyless ECB reference rates",
        data_as_of: null,
      },
    ],
    catalog: {
      in_as_of: "2026-12-29T10:00:00Z",
      mf_as_of: "2026-12-28T00:00:00Z",
      in_count: 2345,
      mf_count: 1234,
    },
    last_refresh_at: "2026-12-29T16:00:00Z",
    warnings: ["TejHQ keyless tier: configure a free key for a higher quota"],
  };
}

function quickAddPayload(
  body: Record<string, unknown> | null,
  state: ApiMockState,
) {
  const purchaseDate =
    body && typeof body.purchase_date === "string" ? body.purchase_date : state.purchaseDate;
  const quantity = body && typeof body.quantity === "string" ? body.quantity : "10.00000000";
  return {
    transaction: {
      id: TRANSACTION_ID,
      user_id: USER_ID,
      account_id: ACCOUNT_ID,
      instrument_id: INSTRUMENT_ID,
      instrument_name: "Oil and Natural Gas Corporation Limited",
      symbol: "ONGC",
      transaction_type: "buy",
      trade_date: purchaseDate,
      quantity,
      unit_price: "241.750000",
      unit_price_source: "provider_eod",
      unit_price_as_of: state.priceDate,
      exchange: "NSE",
      asset_class: "indian_equity",
      gross_amount: "2417.5000",
      fees_amount: "0.0000",
      taxes_amount: "0.0000",
      net_amount: "-2417.5000",
      currency: "INR",
      provider_code: "tejhq",
      status: "posted",
      supersedes_transaction_id: null,
      is_user_entered: false,
      created_at: "2026-12-30T10:05:00Z",
    },
    instrument: {
      id: INSTRUMENT_ID,
      asset_class: "indian_equity",
      name: "Oil and Natural Gas Corporation Limited",
      currency: "INR",
      isin: "INE213A01029",
      exchange: "NSE",
      ticker: "ONGC",
      metadata: {},
    },
    account: {
      id: ACCOUNT_ID,
      user_id: USER_ID,
      portfolio_id: PORTFOLIO_ID,
      account_type: "indian_broker",
      label: "Quick Add Broker",
      institution_name: null,
      currency: "INR",
      entry_mode: "automatic",
      is_active: true,
      created_at: "2026-12-30T10:05:00Z",
      updated_at: "2026-12-30T10:05:00Z",
    },
    portfolio: {
      id: PORTFOLIO_ID,
      user_id: USER_ID,
      name: "Quick Add Portfolio",
      base_currency: "INR",
      is_default: true,
      created_at: "2026-12-30T10:05:00Z",
      updated_at: "2026-12-30T10:05:00Z",
    },
    auto_priced: true,
    price_note: null,
    market_data_warnings: [],
  };
}

/**
 * Intercept every market-data endpoint the UI calls. No test performs live
 * provider I/O; responses satisfy the backend Pydantic contracts with string
 * decimals and explicit EOD provenance.
 */
async function installApiMocks(page: Page): Promise<ApiMockState> {
  const state: ApiMockState = {
    calls: [],
    quickAddCalls: [],
    purchaseDate: utcDateDaysAgo(1),
    priceDate: utcDateDaysAgo(4),
  };

  async function record(route: Route): Promise<RecordedCall> {
    const request = route.request();
    const url = new URL(request.url());
    const query: Record<string, string> = {};
    url.searchParams.forEach((value, key) => {
      query[key] = value;
    });
    return {
      method: request.method(),
      path: url.pathname,
      query,
      body: parseJsonBody(route),
      headers: request.headers(),
    };
  }

  await page.route(
    /\/api\/v1\/market\/(search|price-preview|refresh|status)/,
    async (route) => {
      const call = await record(route);
      state.calls.push(call);

      if (call.path === "/api/v1/market/search") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify([candidate("245.500000", state.priceDate)]),
        });
        return;
      }

      if (call.path === "/api/v1/market/price-preview") {
        const requestedQuantity = call.body?.quantity;
        const purchaseDate =
          call.body && typeof call.body.purchase_date === "string"
            ? call.body.purchase_date
            : state.purchaseDate;
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            instrument: candidate("241.750000", state.priceDate),
            purchase_date: purchaseDate,
            price_date: state.priceDate,
            unit_price: "241.750000",
            price_kind: "eod_close",
            source: "tejhq",
            freshness: "eod",
            unit_price_source: "provider_eod",
            is_auto: true,
            estimated_amount: requestedQuantity === "10" ? "2417.5000" : null,
            note: `Using the last available close from ${state.priceDate}.`,
          }),
        });
        return;
      }

      if (call.path === "/api/v1/market/status") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify(marketStatusPayload()),
        });
        return;
      }

      if (call.path === "/api/v1/market/refresh") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            status: "succeeded",
            refreshed_at: "2026-12-30T10:00:00Z",
            prices_created: 2,
            prices_skipped: 1,
            prices_failed: 0,
            fx_created: 1,
            fx_skipped: 0,
            warnings: [],
          }),
        });
        return;
      }

      await route.fallback();
    },
  );

  await page.route(/\/api\/v1\/holdings\/quick-add/, async (route) => {
    const call = await record(route);
    if (call.path !== "/api/v1/holdings/quick-add") {
      await route.fallback();
      return;
    }
    state.quickAddCalls.push(call);
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify(quickAddPayload(call.body, state)),
    });
  });

  return state;
}

test("adds an Indian equity through the wizard with an EOD preview and auto-priced provenance", async ({
  page,
}) => {
  const consoleErrors = collectConsoleErrors(page);
  const state = await installApiMocks(page);
  await signIn(page);

  // Open the wizard from the header action.
  const trigger = page.getByRole("button", { name: "Add investment", exact: true });
  await trigger.click();
  const dialog = page.getByRole("dialog", { name: "Add investment" });
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText("Step 1 of 3");

  // Step 1: choose the Indian market.
  const indianRadio = dialog.getByRole("radio", { name: /Indian stocks & ETFs/ });
  await indianRadio.check();
  await expect(indianRadio).toBeChecked();
  await dialog.getByRole("button", { name: "Continue" }).click();
  await expect(dialog).toContainText("Step 2 of 3");

  // Step 2: search and select the instrument with the keyboard.
  await expect(dialog.getByRole("button", { name: "Continue" })).toBeDisabled();
  const search = dialog.getByRole("combobox", { name: "Search Indian stocks & ETFs" });
  await search.fill("ONGC");
  const option = dialog.getByRole("option", {
    name: /Oil and Natural Gas Corporation Limited/,
  });
  await expect(option).toBeVisible();
  await expect(option).toContainText("ONGC");
  await expect(option).toContainText("EOD");
  await search.press("Enter");
  await expect(dialog.getByRole("option")).toHaveCount(0);
  await expect(dialog.getByRole("button", { name: "Continue" })).toBeEnabled();
  await dialog.getByRole("button", { name: "Continue" }).click();
  await expect(dialog).toContainText("Step 3 of 3");

  const searchCalls = state.calls.filter((call) => call.path === "/api/v1/market/search");
  expect(searchCalls).toHaveLength(1);
  expect(searchCalls[0].method).toBe("GET");
  expect(searchCalls[0].query).toMatchObject({ q: "ONGC", market: "IN", limit: "10" });

  // Step 3: validate quantity, then enter quantity and purchase date.
  const quantity = dialog.getByLabel("Quantity (units)");
  const purchaseDateInput = dialog.getByLabel("Purchase date");
  await expect(purchaseDateInput).toHaveAttribute("max", utcTodayIso());
  await quantity.fill("0");
  await dialog.getByRole("button", { name: "Add holding" }).click();
  await expect(dialog.getByRole("alert")).toHaveText(
    "Enter a valid quantity using digits and an optional decimal part.",
  );
  expect(state.quickAddCalls).toHaveLength(0);

  await quantity.fill("10");
  await purchaseDateInput.fill(state.purchaseDate);

  // Reference EOD close hint is fetched and shown (not silently used as the buy price).
  await expect(dialog.getByLabel(/Exact unit price you paid \(INR\)/)).toBeVisible();
  await expect(dialog.getByText(/Reference EOD close:/)).toBeVisible();
  await expect(dialog.getByText("EOD", { exact: true }).first()).toBeVisible();
  await expect(
    dialog.getByText(
      new RegExp(`Actual price date:\\s*${formatUtcDate(state.priceDate)}`),
    ),
  ).toBeVisible();
  await expect(dialog.getByText("Source: tejhq").first()).toBeVisible();
  await expect(dialog.getByText(/241\.750000/).first()).toBeVisible();
  await expect(
    dialog.getByText(`Using the last available close from ${state.priceDate}.`),
  ).toBeVisible();

  await expect
    .poll(() => {
      const previews = state.calls.filter(
        (call) => call.path === "/api/v1/market/price-preview",
      );
      const last = previews[previews.length - 1];
      if (!last || !last.body) return null;
      return {
        method: last.method,
        provider_code: last.body.provider_code,
        exchange: last.body.exchange,
        symbol: last.body.symbol,
        asset_class: last.body.asset_class,
        currency: last.body.currency,
        purchase_date: last.body.purchase_date,
        quantity: last.body.quantity,
      };
    })
    .toEqual({
      method: "POST",
      provider_code: "tejhq",
      exchange: "NSE",
      symbol: "ONGC",
      asset_class: "indian_equity",
      currency: "INR",
      purchase_date: state.purchaseDate,
      quantity: "10",
    });

  // 1-click helper copies the reference price into the required manual field.
  await dialog.getByRole("button", { name: "Use reference price" }).click();
  await expect(dialog.getByLabel(/Exact unit price you paid \(INR\)/)).toHaveValue("241.750000");

  // Submit: records the transaction with the user-confirmed unit price.
  const valuationRefresh = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === "/api/v1/valuation" &&
      response.request().method() === "GET",
  );
  await dialog.getByRole("button", { name: "Add holding" }).click();
  const success = dialog.getByTestId("quick-add-success");
  await expect(success).toBeVisible();
  await expect(
    success.getByRole("heading", {
      name: "Oil and Natural Gas Corporation Limited recorded",
    }),
  ).toBeVisible();
  await expect(success).toContainText(/10(?:\.0+)? units/);
  await expect(success).toContainText(`bought ${formatUtcDate(state.purchaseDate)}`);
  await expect(success).toContainText("Filed under Quick Add Broker · Quick Add Portfolio");
  await valuationRefresh;

  expect(state.quickAddCalls).toHaveLength(1);
  const quickAdd = state.quickAddCalls[0];
  expect(quickAdd.method).toBe("POST");
  expect(quickAdd.headers["x-csrf-token"]).toBeTruthy();
  expect(quickAdd.body).toEqual({
    provider_code: "tejhq",
    exchange: "NSE",
    symbol: "ONGC",
    asset_class: "indian_equity",
    currency: "INR",
    quantity: "10",
    purchase_date: state.purchaseDate,
    unit_price: "241.750000",
  });

  // Close: focus returns to the trigger and browser storage stays empty.
  await dialog.getByRole("button", { name: "Done" }).click();
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
  const storage = await page.evaluate(() => ({
    local: Object.keys(window.localStorage),
    session: Object.keys(window.sessionStorage),
  }));
  expect(storage.local).toEqual([]);
  expect(storage.session).toEqual([]);
  expect(consoleErrors).toEqual([]);
});

test("refreshes market prices from Connections and shows the backend summary", async ({
  page,
}) => {
  const consoleErrors = collectConsoleErrors(page);
  const state = await installApiMocks(page);
  await signIn(page);

  await openSection(page, "Connections");
  await expect(page.getByRole("heading", { level: 1, name: "Connections & data" })).toBeVisible();
  const statusCallsBefore = state.calls.filter(
    (call) => call.path === "/api/v1/market/status",
  ).length;

  await page.getByRole("button", { name: "Refresh prices", exact: true }).click();

  const feedback = page.getByRole("status").filter({ hasText: "Prices refreshed" });
  await expect(feedback).toBeVisible();
  await expect(feedback).toContainText("2 prices created · 1 skipped · 0 failed");
  await expect(feedback).toContainText("FX: 1 created · 0 skipped");
  await expect(feedback).toContainText("Refreshed at 30 Dec 2026, 10:00 UTC");

  const refreshCalls = state.calls.filter((call) => call.path === "/api/v1/market/refresh");
  expect(refreshCalls).toHaveLength(1);
  expect(refreshCalls[0].method).toBe("POST");
  expect(refreshCalls[0].headers["x-csrf-token"]).toBeTruthy();

  // The shared data version bump refetches provider status from the API.
  await expect
    .poll(
      () => state.calls.filter((call) => call.path === "/api/v1/market/status").length,
    )
    .toBeGreaterThan(statusCallsBefore);
  expect(consoleErrors).toEqual([]);
});

test("shows provider status on Connections without exposing secrets or unknown fields", async ({
  page,
}) => {
  const consoleErrors = collectConsoleErrors(page);
  await installApiMocks(page);
  await signIn(page);

  await openSection(page, "Connections");
  await expect(page.getByRole("heading", { level: 1, name: "Connections & data" })).toBeVisible();

  // Provider cards reflect the mocked /market/status response.
  const tejhqHeading = page.getByRole("heading", {
    name: "TejHQ Indian EOD Equity Prices (NSE/BSE)",
  });
  const amfiHeading = page.getByRole("heading", { name: "AMFI India Daily Mutual Fund NAV" });
  const twelveDataHeading = page.getByRole("heading", {
    name: "Twelve Data EOD/Delayed Quotes",
  });
  await expect(tejhqHeading).toBeVisible();
  await expect(amfiHeading).toBeVisible();
  await expect(twelveDataHeading).toBeVisible();
  await expect(page.getByRole("heading", { name: "Finnhub US Stock & ETF Quotes" })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Frankfurter / ECB Daily FX Reference Rates" }),
  ).toBeVisible();

  const tejhqCard = tejhqHeading.locator("../..");
  const amfiCard = amfiHeading.locator("../..");
  const twelveDataCard = twelveDataHeading.locator("../..");
  await expect(tejhqCard).toContainText("Keyless");
  await expect(tejhqCard).toContainText("IN");
  await expect(tejhqCard).toContainText("Keyless tier: status/snapshot/ohlcv with shared daily quota");
  await expect(amfiCard).toContainText("Available");
  await expect(amfiCard).toContainText("MF");
  await expect(twelveDataCard).toContainText("Unconfigured");
  await expect(twelveDataCard).toContainText("US");
  await expect(twelveDataCard).toContainText("US market-data API key is not configured");

  await expect(page.getByText("EOD", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("Delayed", { exact: true }).first()).toBeVisible();
  await expect(page.getByText(/Data as of\s+29 Dec 2026, 10:00 UTC/)).toBeVisible();
  await expect(page.getByText(/Catalog as of\s+29 Dec 2026, 10:00 UTC/)).toBeVisible();
  await expect(page.getByText(/NAV as of\s+28 Dec 2026, 00:00 UTC/)).toBeVisible();
  await expect(page.getByText("2,345 stocks & ETFs")).toBeVisible();
  await expect(page.getByText("1,234 schemes")).toBeVisible();
  await expect(
    page.getByText(
      "Status generated 30 Dec 2026, 10:00 UTC · last refresh 29 Dec 2026, 16:00 UTC",
    ),
  ).toBeVisible();

  // Warnings are surfaced, but credentials and unknown fields are never rendered.
  await expect(page.getByText("Market data warnings")).toBeVisible();
  await expect(
    page.getByText("TejHQ keyless tier: configure a free key for a higher quota"),
  ).toBeVisible();
  const body = page.locator("body");
  await expect(body).not.toContainText("mock-secret-should-never-render");
  await expect(body).not.toContainText("another-mock-secret");
  await expect(body).not.toContainText("api_key");

  const storage = await page.evaluate(() => ({
    local: Object.keys(window.localStorage),
    session: Object.keys(window.sessionStorage),
  }));
  expect(storage.local).toEqual([]);
  expect(storage.session).toEqual([]);
  expect(consoleErrors).toEqual([]);
});
