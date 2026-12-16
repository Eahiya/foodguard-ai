import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Provenance } from "@/components/forecast/provenance";
import { coverageSummary } from "@/lib/coverage";

function series(n: number, opts: { imputed?: number[]; gaps?: number[] } = {}) {
  const out = [];
  for (let i = 0; i < n; i++) {
    if (opts.gaps?.includes(i)) continue;
    const y = 2010 + Math.floor(i / 12);
    const m = String((i % 12) + 1).padStart(2, "0");
    out.push({ month: `${y}-${m}-15`, imputed: opts.imputed?.includes(i) ?? false });
  }
  return out;
}

describe("coverageSummary", () => {
  it("rates a long complete series as good", () => {
    expect(coverageSummary(series(150))).toMatchObject({ level: "good", observed: 150, span: 150 });
  });

  it("counts gaps and filled-in months as missing", () => {
    const gaps = Array.from({ length: 8 }, (_, i) => 20 + i);
    const c = coverageSummary(series(100, { imputed: [10, 11], gaps }));
    expect(c).toMatchObject({ level: "fair", observed: 90, span: 100 });
    expect(c.missingShare).toBeCloseTo(0.1);
  });

  it("rates short or patchy series as thin", () => {
    expect(coverageSummary(series(40)).level).toBe("thin");
    expect(coverageSummary([]).level).toBe("thin");
  });
});

describe("Provenance", () => {
  it("shows model version, data date and coverage together", () => {
    render(
      <Provenance
        modelVersion="v2026.12-demo"
        dataAsOf="2026-11-15"
        coverage={coverageSummary(series(70, { imputed: [3] }))}
      />,
    );
    expect(screen.getByText("v2026.12-demo")).toBeInTheDocument();
    expect(screen.getByText(/Data as of/)).toBeInTheDocument();
    expect(screen.getByText(/Coverage: fair/)).toBeInTheDocument();
    expect(screen.getByText(/69 of 70 months observed/)).toBeInTheDocument();
  });
});
