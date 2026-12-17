import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { BriefCard } from "@/components/forecast/brief-card";

const hooks = vi.hoisted(() => ({ useBrief: vi.fn() }));
vi.mock("@/lib/api/hooks", () => hooks);

const brief = (lang: string, text: string) => ({
  data: {
    iso3: "BGD",
    lang,
    text,
    chars: text.length,
    sms_parts: 2,
    model_version: "v-test",
    data_as_of: "2026-11-15",
    languages: [],
  },
  isPending: false,
  isError: false,
});

describe("BriefCard", () => {
  it("shows the brief, its size, and switches language", () => {
    hooks.useBrief.mockImplementation((_iso3: string, lang: string) =>
      lang === "bn"
        ? brief("bn", "FoodGuard AI: Bangladesh\nচাল: এখন 50.0")
        : brief("en", "FoodGuard AI: Bangladesh\nRice: now 50.0 BDT/KG."),
    );
    render(<BriefCard iso3="BGD" />);
    expect(screen.getByText(/Rice: now 50.0/)).toBeInTheDocument();
    expect(screen.getByText(/about 2 SMS messages/)).toBeInTheDocument();
    expect(screen.queryByText(/native speaker/)).toBeNull();

    fireEvent.change(screen.getByLabelText("Language"), { target: { value: "bn" } });
    expect(hooks.useBrief).toHaveBeenLastCalledWith("BGD", "bn");
    expect(screen.getByText(/চাল/)).toHaveAttribute("lang", "bn");
    expect(screen.getByText(/native speaker/)).toBeInTheDocument();
  });
});
