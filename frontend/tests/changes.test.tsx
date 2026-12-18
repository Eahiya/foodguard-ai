import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import ChangesPage from "@/app/(app)/changes/page";
import type { Changes } from "@/lib/api/types";

const hooks = vi.hoisted(() => ({ useChanges: vi.fn() }));
vi.mock("@/lib/api/hooks", () => hooks);

const move = (iso3: string, change: number) => ({
  iso3,
  country: iso3 === "MWI" ? "Malawi" : "Rwanda",
  commodity: "maize",
  month: "2026-11-15",
  price: 110,
  previous_price: 100,
  change_pct: change,
  currency: "MWK",
  unit: "KG",
  band: "normal",
});

const base: Changes = {
  is_demo: false,
  model_version: "v-real",
  previous_model: null,
  data_as_of: "2026-12-15",
  series: 2,
  unchanged: 0,
  new_series: 2,
  forecast_changes: [],
  price_moves: [move("MWI", 13.6), move("RWA", -5)],
  drivers: [
    { key: "brent", month: "2026-11-15", value: 95.3, previous_value: 125, change_pct: -23.76 },
  ],
};

const show = (data: Changes) => {
  hooks.useChanges.mockReturnValue({ data, isPending: false, isError: false });
  render(<ChangesPage />);
};

describe("ChangesPage", () => {
  it("says there is nothing to compare with on the first update, and shows real moves", () => {
    show(base);
    expect(screen.getByText("Model v-real · data to Dec 2026")).toBeInTheDocument();
    expect(screen.getByText("Nothing to compare with yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Maize in Malawi" })).toHaveAttribute(
      "href",
      "/country/MWI?commodity=maize",
    );
    expect(screen.getByText("+13.6%")).toBeInTheDocument();
    expect(screen.getByText("−5.0%")).toBeInTheDocument();
    expect(screen.getByText("Crude oil (Brent)")).toBeInTheDocument();
  });

  it("lists forecasts whose risk moved", () => {
    show({
      ...base,
      previous_model: "v-old",
      new_series: 1,
      forecast_changes: [
        {
          iso3: "MWI",
          country: "Malawi",
          commodity: "maize",
          direction: "up",
          before_model: "v-old",
          before_origin: "2026-10-15",
          after_origin: "2026-11-15",
          before_band: "normal",
          after_band: "alert",
          before_spike: 0.2,
          after_spike: 0.55,
        },
      ],
    });
    expect(screen.getByText("Risk up")).toBeInTheDocument();
    expect(screen.getByText("+35.0 pp")).toBeInTheDocument();
    expect(screen.getByText("Compared with model v-old.")).toBeInTheDocument();
  });
});
