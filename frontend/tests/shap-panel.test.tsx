import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import "./echarts-mock";

import { groupedRows, ShapPanel, waterfallSteps } from "@/components/forecast/shap-panel";
import type { ShapBlock, ShapPayload } from "@/lib/api/types";

const spike: ShapBlock = {
  base: -1,
  output: 0.2,
  units: "log-odds",
  top: [
    { feature: "alps_lag1", family: "Price momentum", value: 1.9, shap: 1.5 },
    { feature: "brent_usd_lag1", family: "Fuel", value: 80, shap: -0.4 },
  ],
} as ShapBlock;
const price: ShapBlock = {
  base: 0,
  output: 0.01,
  units: "log price change",
  top: [{ feature: "brent_usd_lag1", family: "Fuel", value: 80, shap: 0.01 }],
} as ShapBlock;
const shap = { spike, price } as ShapPayload;
const grouped = {
  spike: { Fuel: -0.4, "Price momentum": 1.5, Weather: 0.1 },
  price: { Fuel: 0.01 },
};

describe("waterfallSteps", () => {
  it("walks from the base value to the output, adding the remainder", () => {
    const steps = waterfallSteps(spike);
    expect(steps[0]).toMatchObject({ kind: "base", end: -1 });
    expect(steps[1]).toMatchObject({ kind: "up", start: -1, end: 0.5 });
    expect(steps[2]).toMatchObject({ kind: "down", start: 0.5 });
    expect(steps[3]).toMatchObject({ label: "All other features", end: 0.2 });
    expect(steps.at(-1)).toMatchObject({ kind: "total", start: 0, end: 0.2 });
  });

  it("adds no remainder when the listed features explain everything", () => {
    expect(waterfallSteps(price).map((s) => s.kind)).toEqual(["base", "up", "total"]);
  });
});

describe("groupedRows", () => {
  it("orders families by absolute contribution", () => {
    expect(groupedRows(grouped.spike).map(([k]) => k)).toEqual([
      "Price momentum",
      "Fuel",
      "Weather",
    ]);
  });
});

describe("ShapPanel", () => {
  it("shows the narrative and switches between spike and price explanations", async () => {
    render(
      <ShapPanel
        shap={shap}
        grouped={grouped}
        narrative="Rice in Bangladesh: moderate risk."
        context="Rice in Bangladesh"
      />,
    );
    expect(screen.getByTestId("narrative")).toHaveTextContent("moderate risk");
    expect(
      screen.getByRole("heading", { name: /Spike risk: drivers by family/ }),
    ).toBeInTheDocument();

    await userEvent.click(screen.getByRole("radio", { name: "Price forecast" }));
    expect(
      screen.getByRole("heading", { name: /Price change: drivers by family/ }),
    ).toBeInTheDocument();

    const [groupedToggle] = screen.getAllByRole("button", { name: /view data/i });
    await userEvent.click(groupedToggle);
    const table = screen.getByRole("table");
    expect(within(table).getByText("Fuel")).toBeInTheDocument();
    expect(within(table).queryByText("Price momentum")).not.toBeInTheDocument();
  });
});
