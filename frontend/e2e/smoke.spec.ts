import { expect, test } from "@playwright/test";

import { openSection, visibleSectionNav } from "./helpers";
import { E2E_EMAIL, E2E_PASSWORD } from "./support";

test("sign in, record and supersede a manual valuation, sync fixtures and see provenance across routes", async ({
  page,
}) => {
  // Unauthenticated dashboard access redirects to sign-in.
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/sign-in$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();

  // Keyboard navigation: focus the email field and operate the complete form
  // using the keyboard. The skip link is tested separately via direct focus.
  await page.getByRole("link", { name: "Skip to main content" }).focus();
  await expect(page.getByRole("link", { name: "Skip to main content" })).toBeFocused();
  await page.getByLabel("Email").focus();
  await expect(page.getByLabel("Email")).toBeFocused();
  await page.keyboard.type(E2E_EMAIL);
  await page.keyboard.press("Tab");
  await page.keyboard.type(E2E_PASSWORD);
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/dashboard$/);

  // The visible navigation landmark exposes every dashboard section.
  const nav = visibleSectionNav(page);
  for (const label of ["Overview", "Holdings", "Activity", "Connections"]) {
    await expect(nav.getByRole("link", { name: label, exact: true })).toBeVisible();
  }

  // Empty overview: zero total, empty state and fixture-mode warning (footer label).
  await expect(page.getByTestId("total-value")).toHaveText("₹0.0000");
  await expect(page.getByText("No positions to value yet")).toBeVisible();
  await expect(page.locator("footer").getByText("Fixture mode")).toBeVisible();

  // Connections owns market-data status, portfolios/accounts, manual valuations and sync.
  await openSection(page, "Connections");
  await expect(page.getByRole("heading", { level: 1, name: "Connections & data" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Market data providers" })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "AMFI India Daily Mutual Fund NAV" }),
  ).toBeVisible();

  // Create a portfolio.
  await page.getByLabel("Portfolio name").fill("E2E Portfolio");
  await page.getByRole("button", { name: "Create portfolio" }).click();
  await expect(page.getByText("Portfolio created.")).toBeVisible();

  // Create a manual cash account (wait for the newly created portfolio to load).
  await expect(
    page.getByRole("form", { name: "Create account" }).getByLabel("Portfolio"),
  ).toBeEnabled();
  await page.getByLabel("Account label").fill("E2E Cash");
  await expect(page.getByLabel("Entry mode")).toHaveValue("manual");
  await expect(page.getByLabel("Account type")).toHaveValue("cash");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Account created.", { exact: true })).toBeVisible();

  // Record a manual valuation using the accessible form.
  const recordForm = page.getByRole("form", { name: "Record manual valuation" });
  const manualAccount = recordForm.getByLabel("Manual account");
  await expect(manualAccount).toHaveValue(/.+/);
  // A <select> holds the account id as its value; assert the selected option label.
  await expect(manualAccount.locator("option:checked")).toContainText("E2E Cash");
  const valuationDate = await recordForm.getByLabel("Valuation date").inputValue();
  expect(valuationDate).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  await recordForm.getByLabel(/Value amount/).fill("50000.50");
  await recordForm.getByLabel("Note (optional)").fill("Opening cash balance");
  await recordForm.getByRole("button", { name: "Save manual valuation" }).click();
  await expect(page.getByText("Manual valuation recorded for E2E Cash.")).toBeVisible();
  const manualTable = page.getByRole("table", { name: "Manual valuation history" });
  await expect(manualTable).toContainText("50,000.5000");
  await expect(manualTable).toContainText("Opening cash balance");

  // The net-worth hero lives on Overview; check the updated total there.
  await openSection(page, "Overview");
  await expect(page.getByTestId("total-value")).toHaveText("₹50,000.5000");

  // Supersede the valuation with a correction: history is kept, total updates.
  await openSection(page, "Connections");
  await expect(page.getByRole("table", { name: "Manual valuation history" })).toContainText(
    "50,000.5000",
  );
  await page
    .getByRole("button", { name: `Supersede valuation for E2E Cash on ${valuationDate}` })
    .click();
  const supersedeForm = page.getByRole("form", { name: "Supersede manual valuation" });
  await expect(supersedeForm).toBeVisible();
  await supersedeForm.getByLabel(/Corrected value/).fill("51000.25");
  await supersedeForm.getByRole("button", { name: "Save correction" }).click();
  await expect(page.getByText("Manual valuation superseded with a corrected entry.")).toBeVisible();
  const manualTableAfter = page.getByRole("table", { name: "Manual valuation history" });
  await expect(manualTableAfter.getByText("Superseded", { exact: true })).toBeVisible();
  await expect(manualTableAfter).toContainText("51,000.2500");

  await openSection(page, "Overview");
  await expect(page.getByTestId("total-value")).toHaveText("₹51,000.2500");

  // Create an automatic broker account linked to the fixture provider.
  await openSection(page, "Connections");
  await page.getByLabel("Account label").fill("E2E Broker");
  await page.getByLabel("Entry mode").selectOption("automatic");
  await expect(page.getByLabel("Link this account to the fixture provider")).toBeChecked();
  await page.getByLabel("Account type").selectOption("indian_broker");
  await page.getByLabel("External account reference").fill("e2e-in-1");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(
    page.getByText("Account created and linked to the fixture provider."),
  ).toBeVisible();

  // Run a manual fixture sync from Connections.
  await page.getByRole("button", { name: "Sync now (fixture)" }).click();
  await expect(page.getByText("Sync completed", { exact: true })).toBeVisible();

  // Sync history shows the manual run.
  const syncHistory = page.getByRole("table", { name: "Sync run history" });
  await expect(syncHistory).toContainText("Succeeded");
  await expect(syncHistory).toContainText("manual");
  await expect(syncHistory).toContainText("all");

  // Total on Overview = manual 51,000.25 + ALPHA (12 x 1342.5 = 16,110)
  // + GOLD (20 x 72.15 = 1,443) = 68,553.2500.
  await openSection(page, "Overview");
  await expect(page.getByTestId("total-value")).toHaveText("₹68,553.2500");

  // Holdings shows the positions table with provenance and details.
  await openSection(page, "Holdings");
  await expect(page.getByRole("heading", { level: 1, name: "Holdings" })).toBeVisible();
  await expect(page.getByText("3 positions")).toBeVisible();
  const positions = page.getByRole("table", {
    name: "Positions with quantity, price, FX, value and provenance details",
  });
  await expect(positions).toBeVisible();
  await expect(positions).toContainText("FIXALPHA");
  await expect(positions).toContainText("FIXGOLD");
  await expect(positions.getByText("E2E Cash")).toBeVisible();
  await expect(positions.getByText("Manual", { exact: true })).toBeVisible();
  // Provenance primitives: fixture source, EOD freshness, as-of timestamp.
  await expect(positions.getByText("Source: fixture").first()).toBeVisible();
  await expect(positions.getByText("EOD").first()).toBeVisible();
  await expect(positions.getByText("29 Dec 2026, 10:00 UTC").first()).toBeVisible();
  await expect(positions.getByText("Stale", { exact: false })).toHaveCount(0);

  // Expand a position to verify the full name, holding source and fetch timestamp.
  await positions.getByRole("button", { name: "Show details for FIXALPHA" }).click();
  await expect(positions).toContainText("Fixture Indian Equity Alpha (not real)");
  await expect(positions).toContainText("Ledger holdings");
  await expect(positions).toContainText("Fetched 29 Dec 2026, 16:00 UTC");

  // No browser storage tokens were written by the application.
  const storage = await page.evaluate(() => ({
    local: Object.keys(window.localStorage),
    session: Object.keys(window.sessionStorage),
  }));
  expect(storage.local).toEqual([]);
  expect(storage.session).toEqual([]);
});
