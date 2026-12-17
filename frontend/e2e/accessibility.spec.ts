import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

import { signIn } from "./helpers";

const PAGES = [
  "/dashboard",
  "/country/BGD",
  "/whatif",
  "/compare",
  "/models",
  "/replay",
  "/track-record",
  "/triggers",
  "/feedback",
  "/alerts",
  "/data",
  "/admin",
];

test.describe("WCAG 2.1 AA (axe)", () => {
  for (const scheme of ["light", "dark"] as const) {
    test(`public pages, ${scheme}`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: scheme });
      for (const path of ["/", "/login", "/register", "/about"]) {
        await page.goto(path);
        await page.waitForLoadState("networkidle").catch(() => undefined);
        const r = await new AxeBuilder({ page })
          .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
          .analyze();
        expect(r.violations.map((v) => `${path}: ${v.id}`)).toEqual([]);
      }
    });

    test(`signed-in pages, ${scheme}`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: scheme });
      await signIn(page);
      for (const path of PAGES) {
        await page.goto(path);
        await page.waitForLoadState("networkidle").catch(() => undefined);
        await page.waitForTimeout(1500);
        const r = await new AxeBuilder({ page })
          .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
          .analyze();
        expect(r.violations.map((v) => `${path}: ${v.id} ${v.nodes[0]?.target.join(" ")}`)).toEqual(
          [],
        );
      }
    });
  }
});
