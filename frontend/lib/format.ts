/** Formatting helpers. Months arrive as ISO dates (mid-month, e.g. 2026-11-15). */

const monthFmt = new Intl.DateTimeFormat("en-GB", {
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
const dayFmt = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
const dateTimeFmt = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatMonth(iso: string | null | undefined): string {
  if (!iso) return "—";
  return monthFmt.format(new Date(iso.length === 7 ? `${iso}-15` : iso));
}

export function formatDay(iso: string | null | undefined): string {
  return iso ? dayFmt.format(new Date(iso)) : "—";
}

export function formatDateTime(iso: string | null | undefined): string {
  return iso ? dateTimeFmt.format(new Date(iso)) : "—";
}

/** 0.4902 → "49%" */
export function formatPct(p: number | null | undefined, digits = 0): string {
  if (p == null || Number.isNaN(p)) return "—";
  return `${(p * 100).toFixed(digits)}%`;
}

/** Signed percent change: 0.031 → "+3.1%". */
export function formatChange(p: number | null | undefined, digits = 1): string {
  if (p == null || Number.isNaN(p)) return "—";
  const v = p * 100;
  const sign = v > 0 ? "+" : v < 0 ? "−" : "±";
  return `${sign}${Math.abs(v).toFixed(digits)}%`;
}

/** Signed percentage points: 0.05 → "+5.0 pp". */
export function formatPp(p: number | null | undefined, digits = 1): string {
  if (p == null || Number.isNaN(p)) return "—";
  const v = p * 100;
  const sign = v > 0 ? "+" : v < 0 ? "−" : "±";
  return `${sign}${Math.abs(v).toFixed(digits)} pp`;
}

export function formatNumber(v: number | null | undefined, digits = 2): string {
  if (v == null || Number.isNaN(v)) return "—";
  return v.toLocaleString("en-GB", { maximumFractionDigits: digits, minimumFractionDigits: 0 });
}

export function formatPrice(
  v: number | null | undefined,
  currency?: string | null,
  unit?: string | null,
) {
  if (v == null || Number.isNaN(v)) return "—";
  const n = v.toLocaleString("en-GB", { maximumFractionDigits: v >= 100 ? 0 : 2 });
  return `${n}${currency ? ` ${currency}` : ""}${unit ? `/${unit.toLowerCase()}` : ""}`;
}

/** "2026-11-15" → "2026-11" (the API's month parameter). */
export function monthParam(iso: string): string {
  return iso.slice(0, 7);
}

export const MONTH_NAMES = [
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
