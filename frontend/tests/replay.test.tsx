import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import "./echarts-mock";

import type { ReplayEpisode, ReplayEpisodeDetail, Replays } from "@/lib/api/types";
import { chartTheme } from "@/lib/chart-theme";
import { bandTone, leadLabel, replayChartOption, trimPath } from "@/lib/replay";

const episode = (over: Partial<ReplayEpisode>): ReplayEpisode => ({
  id: 1,
  iso3: "BGD",
  country: "Bangladesh",
  commodity: "rice",
  onset_month: "2022-05-01",
  end_month: "2022-07-01",
  duration_months: 3,
  peak_band: "Crisis",
  warned: true,
  lead_months: 2,
  max_prob_before: 0.71,
  shocks: [],
  ...over,
});

const detail: ReplayEpisodeDetail = {
  ...episode({}),
  unit: "KG",
  currency: "BDT",
  path: [
    { month: "2022-02-01", offset: -3, prob: 0.2, band: "Normal", price: 40 },
    { month: "2022-03-01", offset: -2, prob: 0.55, band: "Stress", price: 42 },
    { month: "2022-04-01", offset: -1, prob: 0.71, band: "Stress", price: 45 },
    { month: "2022-05-01", offset: 0, prob: 0.8, band: "Crisis", price: 55 },
    { month: "2022-06-01", offset: 1, prob: null, band: "Alert", price: 54 },
    { month: "2022-07-01", offset: 2, prob: 0.4, band: "Alert", price: null },
  ],
};

const replays: Replays = {
  is_demo: false,
  evaluated_at: "2026-12-16T12:00:00Z",
  data_hash: "abcdef0123456789",
  threshold: 0.5,
  episodes: 2,
  warned: 1,
  warned_share: 0.5,
  lead_counts: { "0": 1, "2": 1 },
  shocks: [
    {
      key: "india-rice-ban-2023",
      title: "India rice export ban",
      start: "2023-07-01",
      episodes: 1,
      warned: 0,
    },
  ],
  items: [
    episode({
      id: 2,
      iso3: "KEN",
      country: "Kenya",
      commodity: "maize",
      warned: false,
      lead_months: 0,
      max_prob_before: 0.3,
      peak_band: "Alert",
    }),
    episode({}),
  ],
};

const hooks = vi.hoisted(() => ({
  useReplays: vi.fn(),
  useReplay: vi.fn(),
}));
vi.mock("@/lib/api/hooks", () => hooks);

describe("replay helpers", () => {
  it("words the lead time", () => {
    expect(leadLabel(0)).toBe("No warning");
    expect(leadLabel(1)).toBe("1 month ahead");
    expect(leadLabel(3)).toBe("3 months ahead");
    expect(bandTone("Crisis")).toBe("crimson");
    expect(bandTone("Alert")).toBe("amber");
  });

  it("trims months after the last data, and a one-month episode still has width", () => {
    const tail = {
      ...detail,
      onset_month: "2022-07-01",
      end_month: "2022-07-01",
      path: [
        ...detail.path,
        { month: "2022-08-01", offset: 3, prob: null, band: null, price: null },
        { month: "2022-09-01", offset: 4, prob: null, band: null, price: null },
      ],
    };
    expect(trimPath(tail)).toHaveLength(6);
    const opt = replayChartOption(tail, 0.5, chartTheme(true));
    const area = (opt.series as { markArea: { data: { xAxis: string }[][] } }[])[0].markArea;
    expect(area.data[0].map((d) => d.xAxis)).toEqual(["2022-07-01", "2022-08-01"]);
  });

  it("stacks price and probability on one month axis, without a dual y-axis", () => {
    const opt = replayChartOption(detail, 0.5, chartTheme(false));
    const grids = opt.grid as unknown[];
    const yAxes = opt.yAxis as { gridIndex: number; max?: number }[];
    const series = opt.series as {
      xAxisIndex: number;
      yAxisIndex: number;
      data: [string, number | null][];
      markLine?: { data: { yAxis: number }[] };
      markArea: { data: { xAxis: string }[][] };
    }[];
    expect(grids).toHaveLength(2);
    expect(yAxes.map((a) => a.gridIndex)).toEqual([0, 1]);
    expect(yAxes[1].max).toBe(1);
    expect(series.map((s) => [s.xAxisIndex, s.yAxisIndex])).toEqual([
      [0, 0],
      [1, 1],
    ]);
    // gaps stay gaps
    expect(series[0].data.map((d) => d[1])).toEqual([40, 42, 45, 55, 54, null]);
    expect(series[0].data[0][0]).toBe("2022-02-01");
    expect(series[1].data[4][1]).toBeNull();
    expect(series[1].markLine?.data[0].yAxis).toBe(0.5);
    expect(series[0].markArea.data[0].map((d) => d.xAxis)).toEqual(["2022-05-01", "2022-08-01"]);
  });
});

describe("Crisis replay page", () => {
  beforeEach(() => {
    hooks.useReplays.mockReturnValue({ isPending: false, isError: false, data: replays });
    hooks.useReplay.mockImplementation((id: number) => ({
      isPending: false,
      isError: false,
      data: { ...detail, ...replays.items.find((e) => e.id === id) },
    }));
  });

  it("shows the headline, labels it as a back-test and lists known shocks", async () => {
    const { default: Page } = await import("@/app/(app)/replay/page");
    render(<Page />);
    expect(screen.getByText("Would FoodGuard have warned?")).toBeInTheDocument();
    expect(screen.getByText("1 of 2 episodes")).toBeInTheDocument();
    expect(screen.getByText(/pseudo-out-of-sample\): each probability/)).toBeInTheDocument();
    expect(screen.getByText("India rice export ban")).toBeInTheDocument();
    // the newest episode is replayed first
    expect(hooks.useReplay).toHaveBeenLastCalledWith(2);
  });

  it("filters episodes and opens a replay", async () => {
    const { default: Page } = await import("@/app/(app)/replay/page");
    render(<Page />);
    const table = screen.getByRole("table", { name: "Spike episodes in the back-test" });
    expect(within(table).getAllByRole("row")).toHaveLength(3);
    await userEvent.selectOptions(screen.getByLabelText("Outcome"), "warned");
    expect(within(table).getAllByRole("row")).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: /Replay Bangladesh Rice/ }));
    expect(hooks.useReplay).toHaveBeenLastCalledWith(1);
    expect(screen.getByText(/Warned 2 months ahead/)).toBeInTheDocument();
  });

  it("hides shock matching in Demo Mode", async () => {
    hooks.useReplays.mockReturnValue({
      isPending: false,
      isError: false,
      data: { ...replays, is_demo: true, shocks: [] },
    });
    const { default: Page } = await import("@/app/(app)/replay/page");
    render(<Page />);
    expect(screen.getByText("Not matched in Demo Mode")).toBeInTheDocument();
  });
});
