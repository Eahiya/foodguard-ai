"use client";

import { LineChart as LineIcon } from "lucide-react";
import * as React from "react";

import { ChartCard, type DataTable } from "@/components/charts/chart-card";
import type { Forecast, SeriesPoint } from "@/lib/api/types";
import type { ChartTheme } from "@/lib/chart-theme";
import type { EChartsOption } from "@/lib/echarts";
import { formatMonth, formatNumber } from "@/lib/format";
import { alpsInfo, ALPS_BANDS } from "@/lib/risk";

/** Contiguous runs of the same non-normal ALPS band, for background shading. */
export function alpsRuns(points: SeriesPoint[]): { band: string; from: string; to: string }[] {
  const runs: { band: string; from: string; to: string }[] = [];
  for (const p of points) {
    const band = p.alps_band;
    const last = runs[runs.length - 1];
    if (!band || band === "normal") continue;
    if (last && last.band === band && last.to === prevMonth(p.month)) last.to = p.month;
    else runs.push({ band, from: p.month, to: p.month });
  }
  return runs;
}

function prevMonth(iso: string): string {
  const d = new Date(iso);
  d.setUTCMonth(d.getUTCMonth() - 1);
  return d.toISOString().slice(0, 10);
}

function shiftDays(iso: string, days: number): string {
  const d = new Date(iso);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

export interface ForecastChartProps {
  title?: string;
  points: SeriesPoint[];
  forecasts: Forecast[];
  currency?: string | null;
  unit?: string | null;
  label: string;
  height?: number;
}

export function buildForecastOption(
  { points, forecasts, currency, unit }: ForecastChartProps,
  t: ChartTheme,
): EChartsOption {
  const hist = points.map((p) => [p.month, p.price_local] as [string, number]);
  const last = points[points.length - 1];
  const fc = [...forecasts].sort((a, b) => a.horizon - b.horizon);
  const anchor = last ? [[last.month, last.price_local]] : [];
  const lower = [...anchor, ...fc.map((f) => [f.target_month, f.p10])];
  const width = [
    ...(last ? [[last.month, 0]] : []),
    ...fc.map((f) => [f.target_month, f.p90 - f.p10]),
  ];
  const median = [...anchor, ...fc.map((f) => [f.target_month, f.p50])];
  const shading = alpsRuns(points).map((r) => [
    {
      xAxis: shiftDays(r.from, -15),
      itemStyle: { color: (alpsInfo(r.band)?.color ?? "#999") + (t.dark ? "40" : "33") },
      name: alpsInfo(r.band)?.label,
    },
    { xAxis: shiftDays(r.to, 15) },
  ]);
  const unitLabel = `${currency ?? ""}${unit ? `/${unit.toLowerCase()}` : ""}`;
  const start = points.length > 72 ? points[points.length - 72].month : undefined;

  return {
    grid: { left: 56, right: 16, top: 64, bottom: 64 },
    legend: {
      type: "scroll",
      top: 0,
      left: 0,
      right: 0,
      textStyle: { color: t.muted },
      data: ["Price", "Forecast (median)", "80% interval"],
    },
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
      name: unitLabel,
      nameGap: 14,
      nameTextStyle: { color: t.muted, align: "right" },
      axisLabel: { color: t.muted },
      splitLine: { lineStyle: { color: t.grid } },
    },
    dataZoom: [
      { type: "inside", startValue: start },
      {
        type: "slider",
        startValue: start,
        height: 20,
        bottom: 8,
        borderColor: t.grid,
        textStyle: { color: t.muted },
      },
    ],
    series: [
      {
        name: "Price",
        type: "line",
        data: hist,
        showSymbol: false,
        lineStyle: { width: 2, color: t.navy },
        itemStyle: { color: t.navy },
        markArea: { silent: true, label: { show: false }, data: shading as never },
      },
      {
        name: "80% interval",
        type: "line",
        data: lower,
        stack: "band",
        lineStyle: { opacity: 0 },
        showSymbol: false,
        tooltip: { show: false },
        itemStyle: { color: t.band },
      },
      {
        name: "80% interval",
        type: "line",
        data: width,
        stack: "band",
        lineStyle: { opacity: 0 },
        showSymbol: false,
        areaStyle: { color: t.band },
        itemStyle: { color: t.band },
        tooltip: { show: false },
      },
      {
        name: "Forecast (median)",
        type: "line",
        data: median,
        lineStyle: { width: 2, type: "dashed", color: t.series[1] },
        itemStyle: { color: t.series[1] },
        symbolSize: 8,
      },
    ],
  };
}

export function forecastTable(points: SeriesPoint[], forecasts: Forecast[]): DataTable {
  return {
    columns: ["Month", "Price", "ALPS band", "Forecast p10", "Forecast p50", "Forecast p90"],
    rows: [
      ...[...points]
        .reverse()
        .slice(0, 36)
        .reverse()
        .map((p) => [
          formatMonth(p.month),
          formatNumber(p.price_local),
          alpsInfo(p.alps_band)?.label ?? "—",
          null,
          null,
          null,
        ]),
      ...[...forecasts]
        .sort((a, b) => a.horizon - b.horizon)
        .map((f) => [
          `${formatMonth(f.target_month)} (forecast)`,
          null,
          alpsInfo(f.alps_band)?.label ?? "—",
          formatNumber(f.p10),
          formatNumber(f.p50),
          formatNumber(f.p90),
        ]),
    ],
  };
}

export function ForecastChart(props: ForecastChartProps) {
  const option = React.useCallback((t: ChartTheme) => buildForecastOption(props, t), [props]);
  return (
    <ChartCard
      title={props.title ?? "Price and forecast"}
      description="History with the forecast fan: 80% interval (p10–p90) and median. Shading marks ALPS Stress, Alert and Crisis months."
      icon={LineIcon}
      label={props.label}
      option={option}
      height={props.height ?? 360}
      table={forecastTable(props.points, props.forecasts)}
      footer={<AlpsLegend />}
    />
  );
}

export function AlpsLegend() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1" aria-label="ALPS band colours">
      {ALPS_BANDS.map((b) => (
        <li key={b.band} className="flex items-center gap-1.5">
          <span
            aria-hidden
            className="inline-block size-3 rounded-sm"
            style={{ background: b.color }}
          />
          {b.label} <span className="text-muted">({b.range})</span>
        </li>
      ))}
    </ul>
  );
}
