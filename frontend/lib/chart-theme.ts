/**
 * Chart colours. Categorical series (compare page, drivers) use four validated slots,
 * stepped separately for the light and dark surfaces (dataviz validator: all checks pass
 * in dark; in light, orange and aqua sit under 3:1 on white, so charts always carry a
 * legend and a "View data" table). Status/risk colours are never used for series.
 */
export const SERIES = {
  light: ["#257de0", "#f47230", "#00b894", "#6a4ce2"],
  dark: ["#338ced", "#e76624", "#00a888", "#9887ef"],
};

export interface ChartTheme {
  dark: boolean;
  text: string;
  muted: string;
  grid: string;
  surface: string;
  series: string[];
  navy: string;
  band: string;
}

export function chartTheme(dark: boolean): ChartTheme {
  return dark
    ? {
        dark,
        text: "#e8eef7",
        muted: "#a5b3c7",
        grid: "#24354f",
        surface: "#111d33",
        series: SERIES.dark,
        navy: "#6fa8ec",
        band: "rgba(111,168,236,0.25)",
      }
    : {
        dark,
        text: "#1a2433",
        muted: "#56657a",
        grid: "#e3eaf4",
        surface: "#ffffff",
        series: SERIES.light,
        navy: "#0a3b74",
        band: "rgba(10,59,116,0.16)",
      };
}
