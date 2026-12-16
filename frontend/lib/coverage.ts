/**
 * How much real history stands behind a forecast. Shown with every forecast (see
 * docs/MODEL_CARD.md, fairness): data-poor series get less accurate forecasts.
 * Mirrors `coverage_summary` in backend/app/services/forecasts.py, which the PDF uses.
 */
export type CoverageLevel = "good" | "fair" | "thin";

export interface Coverage {
  level: CoverageLevel;
  observed: number;
  span: number;
  missingShare: number;
  firstMonth: string | null;
}

// "fair" is the modelling rule (at least 60 months, at most 20% missing); "good" asks
// for twice the history and almost no gaps. A display convention, not a statistical test.
const GOOD = { months: 120, missing: 0.05 };
const FAIR = { months: 60, missing: 0.2 };

function monthIndex(iso: string): number {
  const [y, m] = iso.split("-").map(Number);
  return y * 12 + (m - 1);
}

export function coverageSummary(points: { month: string; imputed: boolean }[]): Coverage {
  if (points.length === 0)
    return { level: "thin", observed: 0, span: 0, missingShare: 1, firstMonth: null };
  const first = points[0].month;
  const span = monthIndex(points[points.length - 1].month) - monthIndex(first) + 1;
  const observed = points.filter((p) => !p.imputed).length;
  const missingShare = 1 - observed / span;
  const level: CoverageLevel =
    observed >= GOOD.months && missingShare <= GOOD.missing
      ? "good"
      : observed >= FAIR.months && missingShare <= FAIR.missing
        ? "fair"
        : "thin";
  return { level, observed, span, missingShare, firstMonth: first };
}
