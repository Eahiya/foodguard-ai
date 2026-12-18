/**
 * Risk scales (PROMPT.md §7.1). ALPS bands use the brand risk colours; spike probability
 * uses a sequential green → amber → crimson scale and always comes with a text label
 * (wording matches the model's narratives: config.RISK_WORDS).
 */
export type AlpsBand = "normal" | "stress" | "alert" | "crisis";

export const ALPS_BANDS: { band: AlpsBand; label: string; color: string; range: string }[] = [
  { band: "normal", label: "Normal", color: "#1F8A3C", range: "ALPS < 0.25" },
  { band: "stress", label: "Stress", color: "#F2A93B", range: "0.25 – 1" },
  { band: "alert", label: "Alert", color: "#C77A06", range: "1 – 2" },
  { band: "crisis", label: "Crisis", color: "#B83227", range: "≥ 2" },
];

export function alpsInfo(band: string | null | undefined) {
  return ALPS_BANDS.find((b) => b.band === band) ?? null;
}

export function isAlpsBand(band: string | null | undefined): band is AlpsBand {
  return ALPS_BANDS.some((b) => b.band === band);
}

export type RiskLevel = "low" | "moderate" | "high";

export function riskLevel(p: number): RiskLevel {
  if (p >= 0.6) return "high";
  if (p >= 0.3) return "moderate";
  return "low";
}

export const RISK_LABEL: Record<RiskLevel, string> = {
  low: "Low",
  moderate: "Moderate",
  high: "High",
};

/** Sequential steps for spike probability (map fills, gauge, table chips). */
export const SPIKE_STEPS: { from: number; to: number; color: string; label: string }[] = [
  {
    from: 0,
    to: 0.15,
    color: "#1B7F37",
    label: "Low",
  } /* a shade darker than leaf: white text needs 4.5:1 */,
  { from: 0.15, to: 0.3, color: "#7FA83A", label: "Low" },
  { from: 0.3, to: 0.45, color: "#F2A93B", label: "Moderate" },
  { from: 0.45, to: 0.6, color: "#C77A06", label: "Moderate" },
  { from: 0.6, to: 1.0001, color: "#B83227", label: "High" },
];

export function spikeColor(p: number): string {
  return (SPIKE_STEPS.find((s) => p >= s.from && p < s.to) ?? SPIKE_STEPS[0]).color;
}

/** Text colour with ≥ 4.5:1 contrast on a spike-scale fill. */
export function onSpikeColor(p: number): string {
  return p >= 0.15 && p < 0.6 ? "#1A2433" : "#FFFFFF";
}

export const COMMODITY_LABELS: Record<string, string> = {
  rice: "Rice",
  wheat: "Wheat",
  maize: "Maize",
  vegetable_oil: "Vegetable oil",
};

export const COMMODITIES = ["rice", "wheat", "maize", "vegetable_oil"] as const;

export function commodityLabel(code: string): string {
  return COMMODITY_LABELS[code] ?? code;
}

/** Map fill for a country whose forecast is out of date (no prices for over 6 months). */
export const STALE_FILL = "#a9b4c2";
