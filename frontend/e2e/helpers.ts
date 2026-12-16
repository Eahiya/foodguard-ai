import { expect, type Page } from "@playwright/test";

export const ADMIN = {
  email: process.env.E2E_ADMIN_EMAIL ?? "admin@foodguard.local",
  password: process.env.E2E_ADMIN_PASSWORD ?? process.env.ADMIN_PASSWORD ?? "change-me-admin",
};

export async function signIn(page: Page, user = ADMIN) {
  await page.goto("/login");
  // Wait for hydration: the form is handled by React, not a native POST.
  await page.waitForLoadState("networkidle").catch(() => undefined);
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password").fill(user.password);
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page).toHaveURL(/\/dashboard/);
}

/**
 * Pixel position of a longitude/latitude on the dashboard map. The map fits the fixed world
 * bounds below (with 8 px padding) in Web Mercator, so the position follows from its size.
 */
export function mapPoint(width: number, height: number, lng: number, lat: number) {
  const [w, s, e, n] = [-170, -58, 180, 78];
  const merc = (deg: number) => Math.log(Math.tan(Math.PI / 4 + (deg * Math.PI) / 360));
  const x = (deg: number) => (deg * Math.PI) / 180;
  const scale = Math.min((width - 16) / (x(e) - x(w)), (height - 16) / (merc(n) - merc(s)));
  const cx = (x(e) + x(w)) / 2;
  const cy = (merc(n) + merc(s)) / 2;
  return { x: width / 2 + (x(lng) - cx) * scale, y: height / 2 - (merc(lat) - cy) * scale };
}

/**
 * Hover the map near a country's estimated position until its popup names that country,
 * then return the point (relative to the canvas). Searching outwards from the estimate
 * keeps the test independent of MapLibre's zoom rounding.
 */
export async function findOnMap(page: Page, name: string, lng: number, lat: number) {
  const canvas = page.locator(".maplibregl-canvas");
  const box = (await canvas.boundingBox())!;
  const start = mapPoint(box.width, box.height, lng, lat);
  const popup = page.locator(".maplibregl-popup");
  for (let r = 0; r <= 80; r += 10) {
    const ring =
      r === 0
        ? [[0, 0]]
        : [
            [r, 0],
            [-r, 0],
            [0, r],
            [0, -r],
            [r, r],
            [r, -r],
            [-r, r],
            [-r, -r],
          ];
    for (const [dx, dy] of ring) {
      const p = { x: start.x + dx, y: start.y + dy };
      await page.mouse.move(box.x + p.x, box.y + p.y, { steps: 2 });
      await page.waitForTimeout(120);
      if ((await popup.count()) && (await popup.innerText()).includes(name)) return p;
    }
  }
  throw new Error(`No point on the map showed ${name}`);
}
