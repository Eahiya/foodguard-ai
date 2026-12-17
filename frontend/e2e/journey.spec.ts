import { expect, test } from "@playwright/test";

import { findOnMap, signIn } from "./helpers";

/**
 * The journey in PROMPT.md §10: sign in as the demo admin → dashboard → click a country on
 * the map → forecast and "Why?" panel → what-if scenario → alert rule → Data page.
 */
test("admin journey through the app in Demo Mode", async ({ page }) => {
  await signIn(page);

  await test.step("dashboard shows the map, KPIs and the top-10 table", async () => {
    await expect(page.getByRole("heading", { name: "Global overview" })).toBeVisible();
    await expect(page.getByText("Countries in Alert or Crisis")).toBeVisible();
    await expect(page.getByRole("table", { name: /top 10/i })).toBeVisible();
  });

  await test.step("click Nigeria on the map", async () => {
    const canvas = page.locator(".maplibregl-canvas");
    await expect(canvas).toBeVisible();
    // Let the map settle at its final size.
    await page.waitForTimeout(1500);
    const p = await findOnMap(page, "Nigeria", 8.5, 9.5);
    await expect(page.locator(".maplibregl-popup")).toContainText("Click for details");
    await canvas.click({ position: p });
    await expect(page).toHaveURL(/\/country\/NGA/);
  });

  await test.step("country page shows the forecast and the Why? panel", async () => {
    await expect(page.getByRole("heading", { level: 1, name: "Nigeria" })).toBeVisible();
    await expect(page.getByText(/1-month forecast/).first()).toBeVisible();
    await expect(page.getByText(/80% interval/).first()).toBeVisible();
    await expect(page.getByText(/Model/).first()).toBeVisible();
    await expect(page.getByRole("heading", { name: /Why\?/ })).toBeVisible();
    await expect(page.getByTestId("narrative")).not.toBeEmpty();
    await expect(page.getByTestId("gauge-value")).toHaveText(/\d+%/);
  });

  await test.step("run a what-if scenario", async () => {
    await page.getByRole("navigation").getByRole("link", { name: "What-if" }).first().click();
    await expect(page.getByRole("heading", { name: "What-if scenarios" })).toBeVisible();
    await page.locator("#wi-country").selectOption("NGA");
    const fuel = page.locator("#wi-fuel_pct [role=slider]");
    await fuel.focus();
    for (let i = 0; i < 6; i++) await page.keyboard.press("ArrowRight");
    await page.getByRole("button", { name: "Run scenario" }).click();
    await expect(page.getByText("Baseline", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("Scenario", { exact: true }).nth(1)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Scenario narrative" })).toBeVisible();
  });

  await test.step("create an alert rule", async () => {
    await page.goto("/alerts");
    const name = `E2E rice rule ${Date.now()}`;
    await page.getByLabel("Rule name").fill(name);
    await page.getByLabel("Commodity").selectOption("rice");
    await page.getByRole("button", { name: "Save rule" }).click();
    await expect(page.getByRole("status").filter({ hasText: "saved" })).toContainText(name);
    await expect(page.getByText(name, { exact: true })).toBeVisible();
  });

  await test.step("see the Data page", async () => {
    await page.getByRole("navigation").getByRole("button", { name: "More" }).click();
    await page.getByRole("menuitem", { name: "Data" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Data" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Coverage" })).toBeVisible();
    await expect(page.getByText(/Demo Mode/).first()).toBeVisible();
  });
});
