/** Plain-language names for model features (feature codes from the model bundle). */

const LAG = (n: string) => (n === "0" ? "this month" : n === "1" ? "last month" : `${n} months ago`);

const FIXED: Record<string, string> = {
  mom_3m: "Price change over 3 months",
  mom_6m: "Price change over 6 months",
  vol_6m: "Price volatility (6 months)",
  dist_12m_max: "Distance from 12-month high",
  alps_now: "ALPS (price vs seasonal norm)",
  month_sin: "Time of year (sine)",
  month_cos: "Time of year (cosine)",
  kharif_sowing: "Kharif sowing season",
  kharif_harvest: "Kharif harvest season",
  rabi_sowing: "Rabi sowing season",
  rabi_harvest: "Rabi harvest season",
  lean_season: "Lean season",
  intl_chg_3m: "World price change (3 months)",
  brent_chg_3m: "Crude oil change (3 months)",
  fx_chg_1m: "Exchange rate change (1 month)",
  fx_chg_3m: "Exchange rate change (3 months)",
  conflict_events_l1: "Conflict events last month",
  conflict_fatalities_l1: "Conflict fatalities last month",
  conflict_events_3m: "Conflict events (3 months)",
  conflict_fatalities_3m: "Conflict fatalities (3 months)",
  import_dependency: "Import dependency",
  ffpi_log_l1: "FAO Food Price Index, last month",
  n_markets_log: "Markets reporting",
  imputed_now: "Price gap-filled this month",
  iso3: "Country",
  commodity: "Commodity",
};

const PATTERNS: [RegExp, (m: RegExpMatchArray) => string][] = [
  [/^logp_l(\d+)$/, (m) => `Local price ${LAG(m[1])}`],
  [/^intl_logp_l(\d+)$/, (m) => `World price ${LAG(m[1])}`],
  [/^brent_log_l(\d+)$/, (m) => `Crude oil price ${LAG(m[1])}`],
  [/^urea_log_l(\d+)$/, (m) => `Fertiliser (urea) price ${LAG(m[1])}`],
  [/^rain_anom_l(\d+)$/, (m) => `Rainfall anomaly ${LAG(m[1])}`],
  [/^temp_anom_l(\d+)$/, (m) => `Temperature anomaly ${LAG(m[1])}`],
];

export function featureLabel(code: string): string {
  if (FIXED[code]) return FIXED[code];
  for (const [re, f] of PATTERNS) {
    const m = code.match(re);
    if (m) return f(m);
  }
  return code.replace(/_/g, " ");
}

/** Driver series served by /drivers (DriversOut.points[].values keys). */
export const DRIVER_LABELS: Record<string, { label: string; unit: string }> = {
  brent: { label: "Crude oil (Brent)", unit: "USD/bbl" },
  fx_implied: { label: "Exchange rate (local per USD)", unit: "" },
  precip_mm: { label: "Rainfall", unit: "mm" },
  temp_c: { label: "Temperature", unit: "°C" },
  conflict_events: { label: "Conflict events", unit: "events" },
  conflict_fatalities: { label: "Conflict fatalities", unit: "deaths" },
  ffpi: { label: "FAO Food Price Index", unit: "index" },
  urea: { label: "Urea", unit: "USD/t" },
  intl_rice: { label: "World rice price", unit: "USD/t" },
  intl_wheat: { label: "World wheat price", unit: "USD/t" },
  intl_maize: { label: "World maize price", unit: "USD/t" },
  intl_palm_oil: { label: "World palm oil price", unit: "USD/t" },
  intl_soybean_oil: { label: "World soybean oil price", unit: "USD/t" },
};
