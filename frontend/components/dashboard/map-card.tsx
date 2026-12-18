"use client";

import dynamic from "next/dynamic";
import { Map as MapIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import * as React from "react";

import { ChartCard } from "@/components/charts/chart-card";
import type { ColourBy } from "@/components/map/world-map";
import { Segmented } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/states";
import type { Overview } from "@/lib/api/types";
import { formatPct } from "@/lib/format";
import {
  ALPS_BANDS,
  alpsInfo,
  commodityLabel,
  RISK_LABEL,
  riskLevel,
  SPIKE_STEPS,
  STALE_FILL,
} from "@/lib/risk";

const WorldMap = dynamic(() => import("@/components/map/world-map").then((m) => m.WorldMap), {
  ssr: false,
  loading: () => <Skeleton className="h-[420px] w-full" />,
});

export function MapLegend({ colourBy }: { colourBy: ColourBy }) {
  if (colourBy === "alps")
    return (
      <ul className="flex flex-wrap gap-x-4 gap-y-1" aria-label="ALPS band legend">
        {ALPS_BANDS.map((b) => (
          <li key={b.band} className="flex items-center gap-1.5">
            <span
              aria-hidden
              className="inline-block size-3 rounded-sm"
              style={{ background: b.color }}
            />
            {b.label}
          </li>
        ))}
        <li className="flex items-center gap-1.5">
          <span
            aria-hidden
            className="inline-block size-3 rounded-sm bg-[#d9e2ee] dark:bg-[#1b2a42]"
          />{" "}
          No forecast
        </li>
        <StaleSwatch />
      </ul>
    );
  return (
    <div aria-label="Spike probability legend">
      <div className="flex max-w-md overflow-hidden rounded" aria-hidden>
        {SPIKE_STEPS.map((s) => (
          <span key={s.from} className="h-3 flex-1" style={{ background: s.color }} />
        ))}
      </div>
      <div className="flex max-w-md justify-between text-[11px]">
        <span>0% · Low</span>
        <span>30% · Moderate</span>
        <span>60%+ · High</span>
      </div>
      <ul className="mt-1.5 flex text-[11px]">
        <StaleSwatch />
      </ul>
    </div>
  );
}

function StaleSwatch() {
  return (
    <li className="flex items-center gap-1.5">
      <span
        aria-hidden
        className="inline-block size-3 rounded-sm"
        style={{ background: STALE_FILL }}
      />
      Out of date (no prices for over 6 months)
    </li>
  );
}

export function MapCard({ overview }: { overview: Overview }) {
  const router = useRouter();
  const [colourBy, setColourBy] = React.useState<ColourBy>("spike");
  const mapRef = React.useRef<{ toPng: () => string | null }>(null);
  const items = overview.items;
  const current = items.filter((i) => !i.stale);
  const high = current.filter((i) => i.spike_prob >= 0.6).map((i) => i.name);
  const label = `World map of ${commodityLabel(overview.commodity)} spike probability within 3 months, ${current.length} countries${
    items.length > current.length ? ` (${items.length - current.length} more out of date)` : ""
  }. ${
    high.length ? `High risk: ${high.join(", ")}.` : "No country at high risk."
  } Use the table below the map to open a country.`;

  return (
    <ChartCard
      title={`${commodityLabel(overview.commodity)}: spike risk by country`}
      description="Calibrated probability that the price reaches ALPS Alert or Crisis within 3 months. Click a country for details."
      icon={MapIcon}
      label={label}
      toPng={() => mapRef.current?.toPng() ?? null}
      action={
        <Segmented
          label="Colour the map by"
          value={colourBy}
          onChange={setColourBy}
          options={[
            { value: "spike", label: "Spike %" },
            { value: "alps", label: "ALPS" },
          ]}
          className="hidden md:inline-flex"
        />
      }
      table={{
        columns: ["Country", "Spike probability", "Risk", "ALPS band", "Data as of"],
        rows: [...items]
          .sort((a, b) => b.spike_prob - a.spike_prob)
          .map((i) => [
            i.name,
            formatPct(i.spike_prob),
            i.stale ? "Out of date" : RISK_LABEL[riskLevel(i.spike_prob)],
            alpsInfo(i.alps_band)?.label ?? "—",
            i.data_as_of,
          ]),
      }}
      footer={<MapLegend colourBy={colourBy} />}
    >
      <WorldMap
        ref={mapRef}
        items={items}
        colourBy={colourBy}
        label={label}
        onSelect={(iso3) => router.push(`/country/${iso3}?commodity=${overview.commodity}`)}
      />
    </ChartCard>
  );
}
