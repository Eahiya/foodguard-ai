import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DriftCard, goneQuiet } from "@/components/models/drift-card";
import type { Drift } from "@/lib/api/types";

const hooks = vi.hoisted(() => ({ useDrift: vi.fn() }));
vi.mock("@/lib/api/hooks", () => hooks);

const feature = (name: string, psi: number | null, status: string, missRef = 0, missRec = 0) => ({
  feature: name,
  family: "Test",
  description: `Input ${name}`,
  psi,
  status,
  reference_median: 0.1,
  recent_median: 0.2,
  missing_reference: missRef,
  missing_recent: missRec,
});

const data: Drift = {
  is_demo: false,
  status: "major",
  reference: { start: "2010-01-15", end: "2025-11-15", rows: 9000 },
  recent: { start: "2025-12-15", end: "2026-11-15", rows: 600 },
  counts: { stable: 1, moderate: 0, major: 1, not_scored: 2 },
  features: [
    feature("n_markets_log", 1.7, "major"),
    feature("mom_3m", 0.02, "stable"),
    feature("brent_chg_3m", null, "not_scored", 0.04, 1),
    feature("rain_anom_l1", null, "not_scored", 1, 1),
  ],
};

describe("DriftCard", () => {
  it("flags shifts and sources that stopped arriving", () => {
    expect(goneQuiet(data).map((f) => f.feature)).toEqual(["brent_chg_3m"]);
    hooks.useDrift.mockReturnValue({ data, isPending: false, isError: false });
    render(<DriftCard />);
    expect(screen.getByText(/1 major and 0 moderate shifts, 1 stable/)).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Input brent_chg_3m");
    expect(
      screen.getByText(/Never available in this build: Input rain_anom_l1/),
    ).toBeInTheDocument();
    expect(screen.getByText("Input n_markets_log")).toBeInTheDocument();
    expect(screen.queryByText("Input mom_3m")).toBeNull(); // stable rows hidden by default
  });
});
