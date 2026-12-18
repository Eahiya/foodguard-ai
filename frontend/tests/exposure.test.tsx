import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ExposureCard, people } from "@/components/dashboard/exposure-card";
import type { Exposure } from "@/lib/api/types";

const hooks = vi.hoisted(() => ({ useExposure: vi.fn() }));
vi.mock("@/lib/api/hooks", () => hooks);

const data: Exposure = {
  horizon: 3,
  threshold: 0.5,
  model_version: "v-test",
  is_demo: true,
  data_as_of: "2026-11-15",
  countries_covered: 6,
  countries_exposed: 1,
  population_covered: 2_000_000_000,
  people_exposed: 175_686_899,
  series_out_of_date: 0,
  poor_people_exposed: 10_365_527,
  poverty_line: "Poverty headcount ratio at $3.00 a day (2021 PPP) (% of population)",
  population_source: "World Bank, World Development Indicators, CC BY 4.0",
  items: [
    {
      iso3: "BGD",
      country: "Bangladesh",
      exposed: true,
      max_spike_prob: 0.62,
      commodities: [
        { commodity: "rice", spike_prob: 0.62, alps_band: "alert", origin_month: "2026-11-15" },
      ],
      population: 175_686_899,
      population_year: 2025,
      poverty_share: 0.059,
      poverty_year: 2022,
      people_in_poverty: 10_365_527,
    },
    {
      iso3: "KEN",
      country: "Kenya",
      exposed: false,
      max_spike_prob: 0.2,
      commodities: [],
      population: 56_000_000,
      population_year: 2025,
      poverty_share: null,
      poverty_year: null,
      people_in_poverty: null,
    },
  ],
};

describe("people exposed", () => {
  it("formats large counts in words", () => {
    expect(people(1_463_865_525)).toBe("1.46 billion");
    expect(people(175_686_899)).toBe("176 million");
    expect(people(5_400_000)).toBe("5.4 million");
    expect(people(null)).toBe("—");
  });

  it("adds up exposed countries only and says the forecasts are synthetic in Demo Mode", () => {
    hooks.useExposure.mockReturnValue({ data, isPending: false, isError: false });
    render(<ExposureCard horizon={3} />);
    expect(screen.getByText(/live in 1 of 6 countries/)).toHaveTextContent(
      "176 million people live in 1 of 6 countries",
    );
    expect(screen.getByText(/below \$3\.00 a day \(2021 PPP\)/)).toBeInTheDocument();
    expect(screen.getByText("Bangladesh")).toBeInTheDocument();
    expect(screen.queryByText("Kenya")).toBeNull();
    expect(screen.getByText(/forecasts are synthetic while the population/)).toBeInTheDocument();
  });
});
