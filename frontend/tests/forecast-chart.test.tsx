import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import "./echarts-mock";

import {
  alpsRuns,
  buildForecastOption,
  forecastTable,
  ForecastChart,
} from "@/components/forecast/forecast-chart";
import type { Forecast, SeriesPoint } from "@/lib/api/types";
import { chartTheme } from "@/lib/chart-theme";

const pt = (month: string, price: number, band: string | null): SeriesPoint =>
  ({
    month,
    price_local: price,
    price_usd: price / 100,
    imputed: false,
    alps: null,
    alps_band: band,
  }) as SeriesPoint;

const points = [
  pt("2026-06-01", 50, "normal"),
  pt("2026-07-01", 55, "stress"),
  pt("2026-08-01", 58, "stress"),
  pt("2026-09-01", 62, "alert"),
  pt("2026-10-01", 60, "normal"),
  pt("2026-11-01", 61, "stress"),
];

const fc = (horizon: number, target: string, p10: number, p50: number, p90: number): Forecast =>
  ({
    id: horizon,
    iso3: "BGD",
    commodity: "rice",
    origin_month: "2026-11-01",
    horizon,
    target_month: target,
    p10,
    p50,
    p90,
    spike_prob: 0.49,
    alps_band: "alert",
    anomaly_flag: false,
    anomaly_source: null,
    data_as_of: "2026-11-01",
    model_version: "v1",
    is_demo: true,
  }) as Forecast;

const forecasts = [fc(3, "2027-02-01", 58, 63, 70), fc(1, "2026-12-01", 59, 62, 66)];

describe("alpsRuns", () => {
  it("merges consecutive months of a band and skips Normal", () => {
    expect(alpsRuns(points)).toEqual([
      { band: "stress", from: "2026-07-01", to: "2026-08-01" },
      { band: "alert", from: "2026-09-01", to: "2026-09-01" },
      { band: "stress", from: "2026-11-01", to: "2026-11-01" },
    ]);
  });
});

describe("buildForecastOption", () => {
  const option = buildForecastOption(
    { points, forecasts, currency: "BDT", unit: "KG", label: "x" },
    chartTheme(false),
  );
  const series = option.series as { name?: string; data: [string, number][] }[];

  it("anchors the fan at the last observed price and orders horizons", () => {
    const median = series.find((s) => s.name === "Forecast (median)")!;
    expect(median.data).toEqual([
      ["2026-11-01", 61],
      ["2026-12-01", 62],
      ["2027-02-01", 63],
    ]);
  });

  it("draws the 80% band as p10 plus the p90−p10 width", () => {
    const widths = series.flatMap((s) => s.data).filter(([m, v]) => m === "2027-02-01" && v === 12);
    expect(widths).toHaveLength(1);
  });
});

describe("forecastTable", () => {
  it("lists history then forecasts with their intervals", () => {
    const t = forecastTable(points, forecasts);
    expect(t.rows).toHaveLength(points.length + forecasts.length);
    expect(t.rows.at(-1)).toEqual(["Feb 2027 (forecast)", null, "Alert", "58", "63", "70"]);
  });
});

describe("ForecastChart", () => {
  it("offers a data table for the chart", async () => {
    render(
      <ForecastChart
        title="Rice"
        points={points}
        forecasts={forecasts}
        currency="BDT"
        unit="KG"
        label="Rice price chart"
      />,
    );
    expect(screen.getByRole("img", { name: "Rice price chart" })).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /view data/i }));
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByText("Feb 2027 (forecast)")).toBeInTheDocument();
  });
});
