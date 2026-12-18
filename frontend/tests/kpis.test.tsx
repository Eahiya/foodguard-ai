import { render, screen } from "@testing-library/react";
import { beforeAll, describe, expect, it, vi } from "vitest";

import { Kpis } from "@/components/dashboard/kpis";
import type { Overview } from "@/lib/api/types";

const item = (iso3: string, name: string, band: string, p: number, stale: boolean) => ({
  iso3,
  name,
  region: "Africa",
  m49: 1,
  lat: 0,
  lon: 0,
  forecast_id: 1,
  spike_prob: p,
  alps_band: band,
  p50: 1,
  anomaly_flag: false,
  origin_month: stale ? "2021-10-15" : "2026-11-15",
  data_as_of: stale ? "2021-10-15" : "2026-11-15",
  stale,
});

const overview: Overview = {
  commodity: "maize",
  horizon: 1,
  month: null,
  model_version: "v",
  is_demo: false,
  available_months: [],
  items: [
    item("ETH", "Ethiopia", "crisis", 1, true),
    item("KEN", "Kenya", "alert", 0.8, false),
    item("NER", "Niger", "normal", 0.2, false),
  ],
};

beforeAll(() => {
  // FadeUp and CountUp animate on scroll into view; jsdom has no IntersectionObserver.
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
      takeRecords() {
        return [];
      }
    },
  );
});

describe("Kpis", () => {
  it("counts only current forecasts, not out-of-date series", () => {
    render(<Kpis overview={overview} unread={null} />);
    expect(screen.getByText(/of 2 with a forecast: Kenya/)).toBeInTheDocument();
    expect(screen.queryByText(/Ethiopia/)).not.toBeInTheDocument();
  });
});
