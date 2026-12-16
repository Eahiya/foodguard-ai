import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { SpikeGauge } from "@/components/forecast/spike-gauge";

describe("SpikeGauge", () => {
  it("shows the probability and risk level as text", () => {
    render(<SpikeGauge p={0.49} horizon={3} />);
    expect(screen.getByTestId("gauge-value")).toHaveTextContent("49%");
    expect(
      screen.getByLabelText("Spike probability within 3 months: 49%, moderate risk"),
    ).toBeInTheDocument();
  });

  it("clamps values outside 0–1", () => {
    render(<SpikeGauge p={1.7} />);
    expect(screen.getByTestId("gauge-value")).toHaveTextContent("100%");
    expect(screen.getByLabelText("Spike probability: 100%, high risk")).toBeInTheDocument();
  });

  it("uses the low level under 30%", () => {
    render(<SpikeGauge p={0.05} />);
    expect(screen.getByLabelText(/5%, low risk/)).toBeInTheDocument();
  });
});
