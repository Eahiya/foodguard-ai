import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { BasketCard, basketItems } from "@/components/forecast/basket-card";
import type { Basket } from "@/lib/api/types";

const hooks = vi.hoisted(() => ({ useBasket: vi.fn() }));
vi.mock("@/lib/api/hooks", () => hooks);

const result: Basket = {
  iso3: "BGD",
  country: "Bangladesh",
  currency: "BDT",
  price_basis: "local",
  model_version: "v-test",
  is_demo: true,
  data_as_of: "2026-11-15",
  cost_now: 1500,
  complete: false,
  forecast: {
    "1": { p10: 1450, p50: 1530, p90: 1620, change: 0.02 },
    "3": { p10: 1400, p50: 1590, p90: 1800, change: 0.06 },
  },
  lines: [
    {
      commodity: "rice",
      quantity: 30,
      unit: "KG",
      price_month: "2026-11-15",
      price: 50,
      cost_now: 1500,
      forecast: {
        "1": { p10: 1450, p50: 1530, p90: 1620 },
        "3": { p10: 1400, p50: 1590, p90: 1800 },
      },
      spike_prob: 0.2,
      missing: null,
    },
    {
      commodity: "wheat",
      quantity: 5,
      unit: null,
      price_month: null,
      price: null,
      cost_now: null,
      forecast: {},
      spike_prob: null,
      missing: "no price data",
    },
  ],
};

describe("basketItems", () => {
  it("drops blank and zero quantities", () => {
    expect(basketItems({ rice: "30", wheat: "", maize: "0", vegetable_oil: "2.5" })).toBe(
      "rice:30,vegetable_oil:2.5",
    );
  });
});

describe("BasketCard", () => {
  beforeEach(() => {
    localStorage.clear();
    hooks.useBasket.mockReset();
  });

  it("asks for quantities and assumes no basket", () => {
    hooks.useBasket.mockReturnValue({ isPending: true });
    render(<BasketCard iso3="BGD" commodities={["rice", "wheat"]} />);
    expect(screen.getByText("No basket yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Price this basket" })).toBeDisabled();
  });

  it("prices a basket and flags items left out", () => {
    hooks.useBasket.mockReturnValue({ isPending: false, isError: false, data: result });
    render(<BasketCard iso3="BGD" commodities={["rice", "wheat"]} />);
    fireEvent.change(screen.getByLabelText("Rice per month"), { target: { value: "30" } });
    fireEvent.click(screen.getByRole("button", { name: "Price this basket" }));
    expect(hooks.useBasket).toHaveBeenLastCalledWith("BGD", "rice:30");
    expect(screen.getByText(/Not included in the totals/)).toHaveTextContent("no price data");
    expect(screen.getByText("v-test", { exact: false })).toBeInTheDocument();
    expect(JSON.parse(localStorage.getItem("foodguard:basket:BGD") ?? "{}")).toEqual({
      rice: "30",
    });
  });
});
