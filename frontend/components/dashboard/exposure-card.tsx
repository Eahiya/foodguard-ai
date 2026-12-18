"use client";

import { Users } from "lucide-react";
import * as React from "react";

import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Segmented } from "@/components/ui/segmented";
import { QueryState } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { useExposure } from "@/lib/api/hooks";
import type { Exposure } from "@/lib/api/types";
import { formatPct } from "@/lib/format";
import { commodityLabel } from "@/lib/risk";

/** 1,463,865,525 → "1.46 billion"; 175,686,899 → "176 million". */
export function people(n: number | null | undefined): string {
  if (n == null) return "—";
  if (n >= 1e9) return `${(n / 1e9).toLocaleString("en-GB", { maximumFractionDigits: 2 })} billion`;
  if (n >= 1e6)
    return `${(n / 1e6).toLocaleString("en-GB", { maximumFractionDigits: n >= 1e8 ? 0 : 1 })} million`;
  return n.toLocaleString("en-GB");
}

const THRESHOLDS = ["0.3", "0.5", "0.7"] as const;

function Body({ d }: { d: Exposure }) {
  const exposed = d.items.filter((i) => i.exposed);
  const line = d.poverty_line?.match(/\$[\d.]+ a day \([^)]*\)/)?.[0] ?? "the poverty line";
  return (
    <div className="space-y-4">
      <p className="text-ink text-lg">
        {exposed.length === 0 ? (
          <>
            No country has a staple at or above a {formatPct(d.threshold)} chance of a price spike
            within {d.horizon} month{d.horizon > 1 ? "s" : ""}.
          </>
        ) : (
          <>
            <strong className="tabular-nums">{people(d.people_exposed)}</strong> people live in{" "}
            {d.countries_exposed} of {d.countries_covered} countries where at least one staple has a{" "}
            {formatPct(d.threshold)} or higher chance of a price spike within {d.horizon} month
            {d.horizon > 1 ? "s" : ""}
            {d.poor_people_exposed > 0 && (
              <>
                ; about <strong className="tabular-nums">{people(d.poor_people_exposed)}</strong> of
                them live below {line}
              </>
            )}
            .
          </>
        )}
      </p>
      {exposed.length > 0 && (
        <div className="overflow-x-auto">
          <Table caption="Countries where a price spike is forecast">
            <thead>
              <tr>
                <Th>Country</Th>
                <Th>Staples at risk</Th>
                <Th>Population</Th>
                <Th>Below the poverty line</Th>
              </tr>
            </thead>
            <tbody>
              {exposed.map((i) => (
                <tr key={i.iso3}>
                  <Td>{i.country}</Td>
                  <Td>
                    {i.commodities
                      .map((c) => `${commodityLabel(c.commodity)} ${formatPct(c.spike_prob)}`)
                      .join(", ")}
                  </Td>
                  <Td className="tabular-nums">
                    {people(i.population)}{" "}
                    {i.population_year && <span className="text-muted">({i.population_year})</span>}
                  </Td>
                  <Td className="tabular-nums">
                    {i.poverty_share == null ? (
                      "No survey data"
                    ) : (
                      <>
                        {people(i.people_in_poverty)} ({formatPct(i.poverty_share, 1)}){" "}
                        <span className="text-muted">({i.poverty_year})</span>
                      </>
                    )}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
      )}
      <p className="text-muted text-xs">
        Everyone in a country is counted, so this is the population living with the risk, not a
        count of people who will go hungry. Population and poverty rates: {d.population_source}; the
        year of each figure is shown. Countries without a poverty survey are left out of that total.
        {d.series_out_of_date > 0 &&
          ` ${d.series_out_of_date} country × staple series ${d.series_out_of_date === 1 ? "is" : "are"} left out because their prices stopped over 6 months before the newest data.`}
        {d.is_demo &&
          " In Demo Mode the forecasts are synthetic while the population figures are real."}
      </p>
    </div>
  );
}

export function ExposureCard({ horizon }: { horizon: number }) {
  const [threshold, setThreshold] = React.useState<(typeof THRESHOLDS)[number]>("0.5");
  const q = useExposure(horizon, Number(threshold));
  return (
    <Card>
      <CardHeader
        icon={Users}
        title="People exposed"
        description="Who lives where a staple food price spike is forecast."
        action={
          <Segmented
            label="Spike probability at least"
            value={threshold}
            onChange={setThreshold}
            options={THRESHOLDS.map((t) => ({ value: t, label: formatPct(Number(t)) }))}
          />
        }
      />
      <CardBody>
        <QueryState query={q}>{(d) => <Body d={d} />}</QueryState>
      </CardBody>
    </Card>
  );
}
