import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { RiskBadge, SpikeChip } from "@/components/risk-badge";

describe("RiskBadge", () => {
  it.each([
    ["normal", "Normal"],
    ["stress", "Stress"],
    ["alert", "Alert"],
    ["crisis", "Crisis"],
  ] as const)("shows a text label for the %s band", (band, label) => {
    render(<RiskBadge band={band} />);
    const badge = screen.getByLabelText(`Risk band: ${label}`);
    expect(badge).toHaveTextContent(label);
  });
});

describe("SpikeChip", () => {
  it.each([
    [0.1, "10% · Low", "low"],
    [0.45, "45% · Moderate", "moderate"],
    [0.62, "62% · High", "high"],
  ])("never relies on colour alone (p=%s)", (p, text, level) => {
    render(<SpikeChip p={p} />);
    const chip = screen.getByLabelText(`Spike probability ${Math.round(p * 100)}%, ${level} risk`);
    expect(chip).toHaveTextContent(text);
  });
});
