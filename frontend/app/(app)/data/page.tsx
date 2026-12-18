"use client";

import { Database, FlaskConical, Grid3x3, History } from "lucide-react";

import { ChartCard } from "@/components/charts/chart-card";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardBody, CardHeader, IconCircle } from "@/components/ui/card";
import { EmptyState, QueryState } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { useCountries, useDataStatus } from "@/lib/api/hooks";
import type { DataStatus } from "@/lib/api/types";
import type { ChartTheme } from "@/lib/chart-theme";
import type { EChartsOption } from "@/lib/echarts";
import { formatDateTime, formatMonth, formatNumber } from "@/lib/format";
import { COMMODITIES, commodityLabel } from "@/lib/risk";

const SOURCE_NAMES: Record<string, string> = {
  demo: "Demo Mode (synthetic)",
  wfp_hdx: "WFP market prices (HDX)",
  pinksheet: "World Bank Pink Sheet",
  faostat: "FAOSTAT",
  fpma_manual: "FAO GIEWS FPMA (manual export)",
  era5: "Copernicus ERA5 climate",
  open_meteo: "Open-Meteo climate",
  acled: "ACLED conflict events",
  acled_api: "ACLED conflict events (API)",
  acled_hdx: "ACLED conflict events (HDX)",
  wdi_fx: "World Bank exchange rates",
};
const sourceName = (s: string) => SOURCE_NAMES[s] ?? s;

function statusTone(s: string | null | undefined) {
  if (s === "success") return "leaf" as const;
  if (s === "failed") return "crimson" as const;
  if (s === "skipped") return "outline" as const;
  return "neutral" as const;
}

function Freshness({ d }: { d: DataStatus }) {
  if (!d.freshness.length)
    return (
      <EmptyState title="No ingestion has run yet">Run an ingest from the Admin page.</EmptyState>
    );
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {d.freshness.map((f) => (
        <Card key={f.source}>
          <CardBody className="flex items-start gap-3">
            <IconCircle icon={Database} tone={f.last_status === "failed" ? "crimson" : "navy"} />
            <div className="min-w-0 flex-1">
              <p className="text-ink font-medium">{sourceName(f.source)}</p>
              <p className="text-muted text-sm">
                Last success: {f.last_success ? formatDateTime(f.last_success) : "never"}
              </p>
              <p className="text-muted text-sm">
                Last run: {f.last_run ? formatDateTime(f.last_run) : "—"}
              </p>
            </div>
            {f.last_status && <Badge tone={statusTone(f.last_status)}>{f.last_status}</Badge>}
          </CardBody>
        </Card>
      ))}
    </div>
  );
}

function coverageOption(
  d: DataStatus,
  names: Record<string, string>,
  t: ChartTheme,
): EChartsOption {
  const isos = [...new Set(d.coverage.map((c) => c.iso3))].sort((a, b) =>
    (names[a] ?? a).localeCompare(names[b] ?? b),
  );
  const max = Math.max(1, ...d.coverage.map((c) => c.months));
  // Label ink follows the cell: light text on the dark end of the ramp, dark text on the light end.
  const ink = (months: number) => {
    const deep = months / max > (t.dark ? 0.6 : 0.5);
    return t.dark ? (deep ? "#0b1526" : "#e8eef7") : deep ? "#ffffff" : "#1a2433";
  };
  const data = d.coverage.map((c) => ({
    value: [
      COMMODITIES.indexOf(c.commodity as (typeof COMMODITIES)[number]),
      isos.indexOf(c.iso3),
      c.months,
    ],
    label: { color: ink(c.months) },
  }));
  return {
    grid: { left: 120, right: 16, top: 8, bottom: 72 },
    tooltip: {
      formatter: (p: unknown) => {
        const v = (p as { value: number[] }).value;
        return `${names[isos[v[1]]] ?? isos[v[1]]} · ${commodityLabel(COMMODITIES[v[0]])}<br/>${v[2]} months of prices`;
      },
    },
    xAxis: {
      type: "category",
      data: COMMODITIES.map(commodityLabel),
      axisLabel: { color: t.text },
      splitArea: { show: false },
    },
    yAxis: {
      type: "category",
      data: isos.map((i) => names[i] ?? i),
      axisLabel: { color: t.text, width: 110, overflow: "truncate" },
      inverse: true,
    },
    visualMap: {
      min: 0,
      max,
      calculable: false,
      orient: "horizontal",
      left: "center",
      bottom: 0,
      text: [`${max} months`, "0"],
      textStyle: { color: t.muted },
      inRange: { color: t.dark ? ["#16294a", "#6fa8ec"] : ["#e6eef9", "#0a3b74"] },
    },
    series: [
      {
        type: "heatmap",
        data,
        label: {
          show: true,
          formatter: (p: unknown) => String((p as { value: number[] }).value[2]),
        },
        itemStyle: { borderColor: t.surface, borderWidth: 2, borderRadius: 4 },
        emphasis: { itemStyle: { borderColor: t.navy } },
      },
    ],
  };
}

function Coverage({ d }: { d: DataStatus }) {
  const countries = useCountries(false);
  const names = Object.fromEntries((countries.data ?? []).map((c) => [c.iso3, c.name]));
  if (!d.coverage.length)
    return (
      <Card>
        <EmptyState title="No price series loaded yet" />
      </Card>
    );
  const isos = new Set(d.coverage.map((c) => c.iso3));
  return (
    <ChartCard
      title="Coverage"
      icon={Grid3x3}
      description="Months of price data per country and commodity. A series is modelled only when it has enough history."
      label={`Coverage heatmap of ${isos.size} countries by ${COMMODITIES.length} commodities.`}
      option={(t) => coverageOption(d, names, t)}
      height={Math.max(240, isos.size * 36 + 90)}
      table={{
        columns: ["Country", "Commodity", "Months", "First", "Last", "Modelled"],
        rows: d.coverage.map((c) => [
          names[c.iso3] ?? c.iso3,
          commodityLabel(c.commodity),
          c.months,
          c.first_month ? formatMonth(c.first_month) : "—",
          c.last_month ? formatMonth(c.last_month) : "—",
          c.qualifies ? "Yes" : "No",
        ]),
      }}
    />
  );
}

function Runs({ d }: { d: DataStatus }) {
  return (
    <Card>
      <CardHeader
        icon={History}
        title="Run log"
        description="The most recent ingestion runs, newest first."
      />
      <CardBody>
        {d.runs.length === 0 ? (
          <EmptyState title="No runs yet" />
        ) : (
          <Table caption="Ingestion runs">
            <thead>
              <tr>
                <Th>Source</Th>
                <Th>Started</Th>
                <Th className="hidden md:table-cell">Finished</Th>
                <Th>Status</Th>
                <Th className="text-right">Rows</Th>
                <Th className="hidden lg:table-cell">Note</Th>
              </tr>
            </thead>
            <tbody>
              {d.runs.map((r) => (
                <tr key={r.id}>
                  <Td>{sourceName(r.source)}</Td>
                  <Td>{formatDateTime(r.started_at)}</Td>
                  <Td className="hidden md:table-cell">
                    {r.finished_at ? formatDateTime(r.finished_at) : "running"}
                  </Td>
                  <Td>
                    <Badge tone={statusTone(r.status)}>{r.status}</Badge>
                  </Td>
                  <Td className="text-right tabular-nums">{formatNumber(r.rows, 0)}</Td>
                  <Td
                    className="text-muted hidden max-w-xs truncate lg:table-cell"
                    title={r.error ?? String(r.details?.note ?? "")}
                  >
                    {r.error ?? String(r.details?.note ?? "")}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </CardBody>
    </Card>
  );
}

export default function DataPage() {
  const q = useDataStatus();
  return (
    <>
      <PageHeader
        title="Data"
        description="Where the numbers come from, how fresh they are, and what each series covers."
      />
      <QueryState query={q}>
        {(d) => (
          <div className="space-y-6">
            {(d.data_is_demo || d.demo_mode) && (
              <Card className="border-amber/60">
                <CardBody className="flex items-start gap-3">
                  <IconCircle icon={FlaskConical} tone="amber" />
                  <div>
                    <p className="text-ink font-semibold">
                      Demo Mode {d.data_is_demo ? "data" : "is on"}
                    </p>
                    <p className="text-muted text-sm">
                      {d.data_is_demo
                        ? "Every price and forecast here comes from the synthetic generator, so the app works offline. They are not real market prices."
                        : "DEMO_MODE is on, but the database holds real ingested data."}
                    </p>
                  </div>
                </CardBody>
              </Card>
            )}
            <p className="text-muted text-sm">
              Latest month in the database: {d.latest_month ? formatMonth(d.latest_month) : "none"}
            </p>
            <Freshness d={d} />
            <Coverage d={d} />
            <Runs d={d} />
          </div>
        )}
      </QueryState>
    </>
  );
}
