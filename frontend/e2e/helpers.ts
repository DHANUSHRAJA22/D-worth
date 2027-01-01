import { expect, type Page } from "@playwright/test";

import { E2E_EMAIL, E2E_PASSWORD } from "./support";

export type DashboardSection = "Overview" | "Holdings" | "Activity" | "Connections";

const SECTION_URLS: Record<DashboardSection, RegExp> = {
  Overview: /\/dashboard$/,
  Holdings: /\/dashboard\/holdings$/,
  Activity: /\/dashboard\/activity$/,
  Connections: /\/dashboard\/connections$/,
};

/**
 * The dashboard shell renders the section navigation twice (desktop sidebar
 * and mobile bottom bar). Only one is visible at a given viewport; scope to the
 * visible landmark so accessible-name queries stay unambiguous.
 */
export function visibleSectionNav(page: Page) {
  return page.locator('nav[aria-label="Dashboard sections"]:visible');
}

/** Navigate to a dashboard section using the visible navigation link. */
export async function openSection(page: Page, name: DashboardSection): Promise<void> {
  await visibleSectionNav(page)
    .getByRole("link", { name, exact: true })
    .click();
  await expect(page).toHaveURL(SECTION_URLS[name]);
}

/** Sign in with the seeded e2e account and wait for the authenticated shell. */
export async function signIn(page: Page): Promise<void> {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill(E2E_EMAIL);
  await page.getByLabel("Password").fill(E2E_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(
    page.getByRole("button", { name: `Account menu for ${E2E_EMAIL}` }),
  ).toBeVisible();
}

/**
 * Collect uncaught page errors and console errors for the duration of a test.
 * Call before navigating so early render/network errors are captured.
 */
export function collectConsoleErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => {
    errors.push(error.message);
  });
  return errors;
}
