"use client";

import { Activity } from "lucide-react";
import * as React from "react";

import { ChartCard } from "@/components/charts/chart-card";
import type { Drivers } from "@/lib/api/types";
import type { ChartTheme } from "@/lib/chart-theme";
import type { EChartsOption } from "@/lib/echarts";
import { formatMonth, formatNumber } from "@/lib/format";

type Row = {
  month: string;
  fuel: number | null;
  fx: number | null;
  rain: number | null;
  conflict: number | null;
};

/**
 * Rainfall anomaly as percent of the same calendar month's mean over the loaded window
 * (a descriptive view; the model's own anomaly features use the full climatology).
 */
export function driverRows(d: Drivers): Row[] {
  const byMonth: Record<number, number[]> = {};
  for (const p of d.points) {
    const v = p.values.precip_mm;
    if (typeof v === "number") (byMonth[new Date(p.month).getUTCMonth()] ??= []).push(v);
  }
  const mean = (a: number[]) => a.reduce((s, x) => s + x, 0) / a.length;
  return d.points.map((p) => {
    const v = p.values;
    const m = new Date(p.month).getUTCMonth();
    const norm = byMonth[m]?.length ? mean(byMonth[m]) : null;
    const num = (x: unknown) => (typeof x === "number" ? x : null);
    const rain = num(v.precip_mm);
    return {
      month: p.month,
      fuel: num(v.brent),
      fx: num(v.fx_implied),
      rain: rain != null && norm ? (rain / norm - 1) * 100 : null,
      conflict: num(v.conflict_events),
    };
  });
}

const PANELS: {
  key: keyof Omit<Row, "month">;
  title: string;
  unit: string;
  kind: "line" | "bar";
}[] = [
  { key: "fuel", title: "Crude oil (Brent)", unit: "USD/bbl", kind: "line" },
  { key: "fx", title: "Exchange rate", unit: "local per USD", kind: "line" },
  { key: "rain", title: "Rainfall anomaly", unit: "% vs same-month mean", kind: "bar" },
  { key: "conflict", title: "Conflict events", unit: "events/month", kind: "bar" },
];

function option(rows: Row[], t: ChartTheme): EChartsOption {
  const n = PANELS.length;
  const top = 28;
  const h = 100 / n;
  const start = rows.length > 36 ? rows[rows.length - 36].month : undefined;
  return {
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    tooltip: {
      trigger: "axis",
      valueFormatter: (v) => (typeof v === "number" ? formatNumber(v, 1) : String(v)),
    },
    dataZoom: [{ type: "inside", xAxisIndex: [0, 1, 2, 3], startValue: start }],
    title: undefined,
    grid: PANELS.map((_, i) => ({
      left: 64,
      right: 16,
      top: `${i * h + (i === 0 ? top / 10 : 2) + 4}%`,
      height: `${h - 9}%`,
    })),
    xAxis: PANELS.map((_, i) => ({
      type: "time" as const,
      gridIndex: i,
      axisLabel: { show: i === n - 1, color: t.muted, hideOverlap: true },
      axisLine: { lineStyle: { color: t.grid } },
      splitLine: { show: false },
    })),
    yAxis: PANELS.map((p, i) => ({
      type: "value" as const,
      gridIndex: i,
      scale: p.kind === "line",
      name: `${p.title} (${p.unit})`,
      nameLocation: "end" as const,
      nameGap: 6,
      nameTextStyle: { color: t.text, align: "left" as const, fontWeight: 600 },
      splitNumber: 2,
      axisLabel: { color: t.muted },
      splitLine: { lineStyle: { color: t.grid } },
    })),
    series: PANELS.map((p, i) => ({
      name: p.title,
      type: p.kind,
      xAxisIndex: i,
      yAxisIndex: i,
      showSymbol: false,
      data: rows.map((r) => [r.month, r[p.key]]),
      lineStyle: { width: 2, color: t.series[0] },
      itemStyle:
        p.key === "rain"
          ? {
              color: (x: { value: [string, number | null] }) =>
                (x.value[1] ?? 0) >= 0 ? t.series[0] : t.series[1],
            }
          : { color: p.kind === "bar" ? t.series[3] : t.series[0], borderRadius: 2 },
      barMaxWidth: 8,
    })) as EChartsOption["series"],
  };
}

export function DriversChart({ drivers }: { drivers: Drivers }) {
  const rows = React.useMemo(() => driverRows(drivers), [drivers]);
  const opt = React.useCallback((t: ChartTheme) => option(rows, t), [rows]);
  const last = rows[rows.length - 1];
  return (
    <ChartCard
      title={`Drivers in ${drivers.country}`}
      description="Fuel, exchange rate, rainfall anomaly and conflict, aligned on one time axis (scroll or pinch to zoom). Rainfall anomalies above the same-month mean are blue, below are orange."
      icon={Activity}
      label={`Driver history for ${drivers.country} to ${formatMonth(last?.month)}: crude oil ${formatNumber(last?.fuel, 1)} USD per barrel, exchange rate ${formatNumber(last?.fx, 2)} per USD, rainfall ${formatNumber(last?.rain, 0)}% versus the same-month mean, ${formatNumber(last?.conflict, 0)} conflict events.`}
      option={opt}
      height={520}
      table={{
        columns: [
          "Month",
          "Brent (USD/bbl)",
          "FX (local/USD)",
          "Rainfall anomaly (%)",
          "Conflict events",
        ],
        rows: [...rows]
          .reverse()
          .map((r) => [
            formatMonth(r.month),
            formatNumber(r.fuel, 1),
            formatNumber(r.fx, 2),
            formatNumber(r.rain, 0),
            formatNumber(r.conflict, 0),
          ]),
      }}
      footer={`Sources: global ${drivers.sources.global ?? "—"}, weather ${drivers.sources.weather ?? "—"}, conflict ${drivers.sources.conflict ?? "—"}${drivers.is_demo ? " (synthetic demo data)" : ""}.`}
    />
  );
}
