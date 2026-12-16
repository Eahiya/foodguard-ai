import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RiskBadge } from "@/components/risk-badge";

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
