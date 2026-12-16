import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { TrackRecord } from "@/lib/api/types";

const hooks = vi.hoisted(() => ({
  useTrackRecord: vi.fn(),
  useCountries: vi.fn(),
}));
vi.mock("@/lib/api/hooks", () => hooks);

const horizon = (h: number, matured: number, coverage: number | null) => ({
  horizon: h,
  matured,
  coverage_80: coverage,
  mape: coverage === null ? null : 0.05,
  beat_no_change: coverage === null ? null : 0.5,
  backtest_coverage_80: 0.8,
  backtest_mape: 0.036,
});

const record: TrackRecord = {
  is_demo: false,
  threshold: 0.5,
  forecasts: 50,
  matured: 2,
  pending: 46,
  unscored: 2,
  next_maturity: "2027-01-15",
  first_published: "2026-10-02T08:00:00Z",
  horizons: [horizon(1, 1, 1), horizon(3, 1, 0)],
  spike: {
    scored: 1,
    brier: 0.09,
    backtest_brier: 0.12,
    warnings: 1,
    warnings_followed_by_spike: 1,
    spikes: 1,
    spikes_warned: 1,
  },
  items: [
    {
      iso3: "BGD",
      country: "Bangladesh",
      commodity: "rice",
      model_version: "v2026.10",
      origin_month: "2026-09-15",
      horizon: 3,
      target_month: "2026-12-15",
      p10: 60,
      p50: 66,
      p90: 72,
      price_basis: "local",
      realised: 75,
      inside: false,
      abs_pct_error: 0.12,
      origin_price: 64,
      published_at: "2026-10-02T08:00:00Z",
    },
  ],
};

describe("Track record page", () => {
  beforeEach(() => {
    hooks.useCountries.mockReturnValue({ data: [{ iso3: "BGD", name: "Bangladesh" }] });
    hooks.useTrackRecord.mockReturnValue({ isPending: false, isError: false, data: record });
  });

  it("shows live figures next to the back-test, and the scored forecasts", async () => {
    const { default: Page } = await import("@/app/(app)/track-record/page");
    render(<Page />);
    expect(screen.getByText("Live record")).toBeInTheDocument();
    expect(screen.getByText("Next due with Jan 2027 prices")).toBeInTheDocument();
    const cmp = screen.getByRole("table", { name: "Live record against the back-test hold-out" });
    expect(within(cmp).getAllByText("80%")).toHaveLength(2); // back-test coverage, both horizons
    expect(screen.getByText(/1 of 1 were followed by a spike/)).toBeInTheDocument();
    const items = screen.getByRole("table", { name: "Published forecasts and the realised price" });
    expect(within(items).getByText("Outside")).toBeInTheDocument();
    expect(within(items).getByText("12.0%")).toBeInTheDocument();
  });

  it("says plainly when nothing has been scored yet", async () => {
    hooks.useTrackRecord.mockReturnValue({
      isPending: false,
      isError: false,
      data: { ...record, is_demo: true, matured: 0, items: [] },
    });
    const { default: Page } = await import("@/app/(app)/track-record/page");
    render(<Page />);
    expect(screen.getByText(/No forecast has been scored yet/)).toBeInTheDocument();
    expect(screen.getByText(/Demo Mode data is synthetic and never refreshed/)).toBeInTheDocument();
    expect(screen.getByText("Nothing scored yet")).toBeInTheDocument();
  });
});
