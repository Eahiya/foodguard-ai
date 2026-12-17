import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { MarketsCard } from "@/components/forecast/markets-card";
import type { Markets } from "@/lib/api/types";
import { formatMonth, formatNumber } from "@/lib/format";

import "./echarts-mock";

const hooks = vi.hoisted(() => ({ useMarkets: vi.fn() }));
vi.mock("@/lib/api/hooks", () => hooks);

const row = (id: number, name: string, price: number, vs: number, behind = 0) => ({
  id,
  name,
  admin1: "Dhaka",
  lat: null,
  lon: null,
  latest_month: behind ? "2026-09-15" : "2026-11-15",
  price,
  vs_national: vs,
  change_3m: 0.05,
  months_reported: 24,
  months_behind: behind,
  projected: (behind ? {} : { "1": price * 1.02, "3": price * 1.06 }) as Record<string, number>,
});

const data: Markets = {
  iso3: "BGD",
  country: "Bangladesh",
  commodity: "rice",
  unit: "KG",
  currency: "BDT",
  price_basis: "local",
  is_demo: false,
  model_version: "v-test",
  data_as_of: "2026-11-15",
  latest_month: "2026-11-15",
  national_price: 50,
  forecast_change: { "1": 0.02, "3": 0.06 },
  path: [
    {
      month: "2026-11-15",
      national: 50,
      p25: 47,
      median: 50,
      p75: 55,
      low: 45,
      high: 60,
      markets: 3,
    },
  ],
  markets: [
    row(1, "Cheapville", 45, -0.1),
    row(2, "Midtown", 50, 0),
    row(3, "Dearport", 60, 0.2),
    row(4, "Lateburg", 70, 0.4, 2),
  ],
};

describe("MarketsCard", () => {
  it("compares markets, projects only current ones and labels the assumption", () => {
    hooks.useMarkets.mockReturnValue({ data, isPending: false, isError: false });
    render(<MarketsCard iso3="BGD" commodity="rice" />);
    expect(screen.getByText(/Dearport was 1\.33× the price of Cheapville/)).toBeInTheDocument();
    expect(screen.getByText(/the model does not forecast single markets/)).toBeInTheDocument();
    const late = screen.getByText("Lateburg").closest("tr")!;
    expect(within(late).getByText(new RegExp(formatMonth("2026-09-15")))).toBeInTheDocument();
    expect(within(late).getAllByText("—")).toHaveLength(2);
    const cheap = screen.getByText("Cheapville").closest("tr")!;
    expect(within(cheap).getByText(formatNumber(45 * 1.02))).toBeInTheDocument();
  });

  it("says when a country has no market prices", () => {
    hooks.useMarkets.mockReturnValue({
      data: { ...data, markets: [], path: [] },
      isPending: false,
      isError: false,
    });
    render(<MarketsCard iso3="NPL" commodity="rice" />);
    expect(screen.getByText("No market-level prices")).toBeInTheDocument();
  });
});
