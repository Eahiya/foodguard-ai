import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import FeedbackPage from "@/app/(app)/feedback/page";
import { FeedbackCard } from "@/components/forecast/feedback-card";
import type { Feedback, Forecast } from "@/lib/api/types";

const hooks = vi.hoisted(() => ({ useFeedback: vi.fn() }));
vi.mock("@/lib/api/hooks", () => hooks);
const client = vi.hoisted(() => ({
  api: { POST: vi.fn(), PATCH: vi.fn() },
  unwrap: async (p: Promise<{ data: unknown }>) => (await p).data,
}));
vi.mock("@/lib/api/client", () => client);

const wrap = (ui: React.ReactNode) =>
  render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

const fc = (id: number, horizon: number) => ({ id, horizon }) as unknown as Forecast;

describe("FeedbackCard", () => {
  it("sends the chosen verdict and comment for the chosen horizon", async () => {
    client.api.POST.mockResolvedValue({ data: { id: 9 } });
    wrap(<FeedbackCard forecasts={[fc(11, 1), fc(13, 3)]} context="Rice in Bangladesh" />);
    const send = screen.getByRole("button", { name: /send feedback/i });
    expect(send).toBeDisabled();
    fireEvent.click(screen.getByLabelText("3-month"));
    fireEvent.click(screen.getByRole("radio", { name: /too high/i }));
    fireEvent.change(screen.getByLabelText(/comment/i), { target: { value: "Harvest early" } });
    fireEvent.click(send);
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(/thank you/i));
    expect(client.api.POST).toHaveBeenCalledWith("/api/v1/feedback", {
      body: { forecast_id: 13, verdict: "too_high", comment: "Harvest early" },
    });
  });
});

const item: Feedback = {
  id: 1,
  iso3: "BGD",
  country: "Bangladesh",
  commodity: "rice",
  origin_month: "2026-11-15",
  horizon: 3,
  model_version: "v-test",
  p50: 52.5,
  spike_prob: 0.4,
  verdict: "missing_context",
  comment: "Import duty was cut last week",
  resolved: false,
  created_at: "2026-12-17T10:00:00Z",
  mine: false,
};

describe("FeedbackPage", () => {
  it("shows counts and the open feedback", () => {
    hooks.useFeedback.mockReturnValue({
      data: {
        items: [item],
        open: 1,
        summary: [
          { verdict: "useful", count: 0 },
          { verdict: "missing_context", count: 1 },
        ],
      },
      isPending: false,
      isError: false,
    });
    wrap(<FeedbackPage />);
    expect(screen.getByText("Import duty was cut last week")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Rice in Bangladesh" })).toHaveAttribute(
      "href",
      "/country/BGD?commodity=rice",
    );
    expect(screen.getByRole("button", { name: /mark dealt with/i })).toBeInTheDocument();
    expect(screen.getAllByText("Missing context").length).toBe(2);
  });
});
