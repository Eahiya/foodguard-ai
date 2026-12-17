import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import TriggersPage from "@/app/(app)/triggers/page";
import type { Trigger, Triggers } from "@/lib/api/types";
import { ruleText } from "@/lib/triggers";

const hooks = vi.hoisted(() => ({
  useTriggers: vi.fn(),
  useCountries: vi.fn(() => ({ data: [{ iso3: "BGD", name: "Bangladesh" }] })),
}));
vi.mock("@/lib/api/hooks", () => hooks);
const auth = vi.hoisted(() => ({ role: "viewer" }));
vi.mock("@/components/auth/auth-provider", () => ({
  useAuth: () => ({ user: { role: auth.role } }),
  hasRole: (u: { role: string }, r: string) =>
    ["viewer", "analyst", "admin"].indexOf(u.role) >= ["viewer", "analyst", "admin"].indexOf(r),
}));

const point = (m: string, p: number, met: boolean) => ({
  origin_month: `2026-${m}-15`,
  target_month: "2027-01-15",
  spike_prob: p,
  model_version: "v-test",
  met,
});

const met: Trigger = {
  id: 1,
  name: "Rice in Bangladesh",
  iso3: "BGD",
  country: "Bangladesh",
  commodity: "rice",
  horizon: 3,
  threshold: 0.5,
  watch_threshold: null,
  consecutive: 2,
  action: "Release cash transfers",
  is_active: true,
  created_at: "2026-12-01T00:00:00Z",
  status: "met",
  latest: point("11", 0.62, true),
  streak: 2,
  met_since: "2026-11-15",
  history: [point("10", 0.55, false), point("11", 0.62, true)],
};

function page(data: Triggers) {
  hooks.useTriggers.mockReturnValue({ data, isPending: false, isError: false });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <TriggersPage />
    </QueryClientProvider>,
  );
}

globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
} as unknown as typeof ResizeObserver;

describe("triggers", () => {
  beforeEach(() => {
    auth.role = "viewer";
  });

  it("describes the rule in words", () => {
    expect(ruleText(met)).toBe(
      "3-month spike probability at or above 50% in 2 consecutive published forecasts",
    );
    expect(ruleText({ ...met, consecutive: 1 })).toContain("in the latest published forecast");
  });

  it("shows status, action and history; viewers cannot edit", () => {
    page({ is_demo: false, items: [met] });
    expect(screen.getAllByText("Met")[0]).toBeInTheDocument();
    expect(screen.getByText("Rice in Bangladesh").closest("div")?.parentElement).toHaveTextContent(
      "Met",
    );
    expect(screen.getByText("Release cash transfers")).toBeInTheDocument();
    expect(screen.getByText("2 of 2 forecasts")).toBeInTheDocument();
    expect(screen.getByText(/History \(2 published forecasts\)/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Delete/ })).toBeNull();
    expect(screen.queryByText("New trigger")).toBeNull();
  });

  it("lets analysts add and manage triggers and explains Demo Mode", () => {
    auth.role = "analyst";
    page({ is_demo: true, items: [] });
    expect(screen.getByText("No triggers yet")).toBeInTheDocument();
    expect(screen.getByText("New trigger")).toBeInTheDocument();
    expect(screen.getByText(/Demo Mode publishes one forecast per series/)).toBeInTheDocument();
  });
});
