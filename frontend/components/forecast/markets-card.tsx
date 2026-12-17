"use client";

import { Store } from "lucide-react";
import * as React from "react";

import { ChartCard, type DataTable } from "@/components/charts/chart-card";
import { Provenance } from "@/components/forecast/provenance";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { EmptyState, QueryState } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { useMarkets } from "@/lib/api/hooks";
import type { Markets } from "@/lib/api/types";
import type { ChartTheme } from "@/lib/chart-theme";
import type { EChartsOption } from "@/lib/echarts";
import { formatChange, formatMonth, formatNumber } from "@/lib/format";
import { commodityLabel } from "@/lib/risk";

export function marketsOption(d: Markets, t: ChartTheme): EChartsOption {
  const pts = d.path.filter((p) => p.markets > 0);
  const unit = `${d.currency ?? ""}${d.unit ? `/${d.unit.toLowerCase()}` : ""}`;
  return {
    grid: { left: 56, right: 16, top: 48, bottom: 32 },
    legend: { top: 0, left: 0, textStyle: { color: t.muted } },
    tooltip: {
      trigger: "axis",
      valueFormatter: (v) => (typeof v === "number" ? formatNumber(v) : String(v)),
    },
    xAxis: {
      type: "time",
      axisLine: { lineStyle: { color: t.grid } },
      axisLabel: { color: t.muted, hideOverlap: true },
      splitLine: { show: false },
    },
    yAxis: {
      type: "value",
      scale: true,
      name: unit,
      nameTextStyle: { color: t.muted, align: "right" },
      axisLabel: { color: t.muted },
      splitLine: { lineStyle: { color: t.grid } },
    },
    series: [
      {
        name: "Middle half of markets",
        type: "line",
        data: pts.map((p) => [p.month, p.p25]),
        stack: "iqr",
        lineStyle: { opacity: 0 },
        showSymbol: false,
        tooltip: { show: false },
        itemStyle: { color: t.band },
      },
      {
        name: "Middle half of markets",
        type: "line",
        data: pts.map((p) => [p.month, (p.p75 ?? 0) - (p.p25 ?? 0)]),
        stack: "iqr",
        lineStyle: { opacity: 0 },
        showSymbol: false,
        areaStyle: { color: t.band },
        itemStyle: { color: t.band },
        tooltip: { show: false },
      },
      {
        name: "Cheapest and dearest market",
        type: "line",
        data: pts.map((p) => [p.month, p.low]),
        showSymbol: false,
        lineStyle: { width: 1, type: "dotted", color: t.muted },
        itemStyle: { color: t.muted },
      },
      {
        name: "Cheapest and dearest market",
        type: "line",
        data: pts.map((p) => [p.month, p.high]),
        showSymbol: false,
        lineStyle: { width: 1, type: "dotted", color: t.muted },
        itemStyle: { color: t.muted },
      },
      {
        name: "National median",
        type: "line",
        data: d.path.filter((p) => p.national != null).map((p) => [p.month, p.national]),
        showSymbol: false,
        lineStyle: { width: 2, color: t.navy },
        itemStyle: { color: t.navy },
      },
    ],
  };
}

function spreadTable(d: Markets): DataTable {
  return {
    columns: [
      "Month",
      "National median",
      "25th percentile",
      "75th percentile",
      "Lowest",
      "Highest",
      "Markets",
    ],
    rows: d.path.map((p) => [
      formatMonth(p.month),
      p.national == null ? null : formatNumber(p.national),
      p.p25 == null ? null : formatNumber(p.p25),
      p.p75 == null ? null : formatNumber(p.p75),
      p.low == null ? null : formatNumber(p.low),
      p.high == null ? null : formatNumber(p.high),
      p.markets,
    ]),
  };
}

function Body({ d }: { d: Markets }) {
  const [q, setQ] = React.useState("");
  const name = commodityLabel(d.commodity).toLowerCase();
  if (d.markets.length === 0) {
    return (
      <Card>
        <EmptyState title="No market-level prices">
          There are no market-level {name} prices for {d.country} in this build.
        </EmptyState>
      </Card>
    );
  }
  const current = d.markets.filter((m) => m.months_behind === 0);
  const cheapest = current[0];
  const dearest = current[current.length - 1];
  const shown = d.markets.filter((m) =>
    `${m.name} ${m.admin1}`.toLowerCase().includes(q.trim().toLowerCase()),
  );
  const price = (v: number | null | undefined) => (v == null ? "—" : formatNumber(v));
  const hasForecast = Object.keys(d.forecast_change).length > 0;

  return (
    <div className="space-y-6">
      <ChartCard
        title={`${commodityLabel(d.commodity)} prices across markets`}
        description={
          cheapest && dearest && cheapest !== dearest
            ? `In ${formatMonth(d.latest_month)}, ${dearest.name} was ${formatNumber(dearest.price / cheapest.price, 2)}× the price of ${cheapest.name}.`
            : `Each month's spread across the ${d.markets.length} markets that report ${name}.`
        }
        icon={Store}
        label={`${commodityLabel(d.commodity)} prices in ${d.country}: national median and the spread across markets`}
        option={(t) => marketsOption(d, t)}
        table={spreadTable(d)}
        footer={
          <Provenance modelVersion={d.model_version} dataAsOf={d.data_as_of} isDemo={d.is_demo} />
        }
      />
      <Card>
        <CardHeader
          icon={Store}
          title="Markets"
          description={`Latest price in ${d.currency ?? ""}${d.unit ? ` per ${d.unit.toLowerCase()}` : ""}, cheapest first.${hasForecast ? " Projected prices assume the market moves like the national forecast median; the model does not forecast single markets." : ""}`}
          action={
            <Field label="Find a market" htmlFor="market-search">
              <Input
                id="market-search"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                className="w-48"
              />
            </Field>
          }
        />
        <CardBody>
          <div className="overflow-x-auto">
            <Table caption={`${commodityLabel(d.commodity)} prices by market in ${d.country}`}>
              <thead>
                <tr>
                  <Th>Market</Th>
                  <Th>Latest price</Th>
                  <Th>Against national</Th>
                  <Th>3-month change</Th>
                  {hasForecast && <Th>Projected in 1 month</Th>}
                  {hasForecast && <Th>Projected in 3 months</Th>}
                </tr>
              </thead>
              <tbody>
                {shown.map((m) => (
                  <tr key={m.id}>
                    <Td>
                      {m.name}
                      {m.admin1 && <span className="text-muted"> · {m.admin1}</span>}
                    </Td>
                    <Td className="tabular-nums">
                      {price(m.price)}{" "}
                      {m.months_behind > 0 && (
                        <span className="text-muted">({formatMonth(m.latest_month)})</span>
                      )}
                    </Td>
                    <Td className="tabular-nums">{formatChange(m.vs_national)}</Td>
                    <Td className="tabular-nums">{formatChange(m.change_3m)}</Td>
                    {hasForecast && <Td className="tabular-nums">{price(m.projected["1"])}</Td>}
                    {hasForecast && <Td className="tabular-nums">{price(m.projected["3"])}</Td>}
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
          <p className="text-muted mt-3 text-xs">
            Markets that have not reported since an earlier month show that month and get no
            projection.
            {d.is_demo &&
              " Demo Mode markets are synthetic and named “Demo market 1–5”; they are not real places."}
          </p>
        </CardBody>
      </Card>
    </div>
  );
}

export function MarketsCard({ iso3, commodity }: { iso3: string; commodity: string }) {
  const q = useMarkets(iso3, commodity);
  return <QueryState query={q}>{(d) => <Body d={d} />}</QueryState>;
}
