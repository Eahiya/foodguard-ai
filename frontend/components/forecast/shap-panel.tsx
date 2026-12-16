"use client";

import { Lightbulb } from "lucide-react";
import * as React from "react";

import { ChartCard } from "@/components/charts/chart-card";
import { Segmented } from "@/components/ui/segmented";
import type { Grouped, ShapBlock, ShapPayload } from "@/lib/api/types";
import type { ChartTheme } from "@/lib/chart-theme";
import type { EChartsOption } from "@/lib/echarts";
import { featureLabel } from "@/lib/features";
import { formatNumber } from "@/lib/format";

type Target = "spike" | "price";

/** Diverging pair: raises the output / lowers it (never the risk-band colours alone). */
const UP = { light: "#B83227", dark: "#f08a80" };
const DOWN = { light: "#257de0", dark: "#338ced" };

export function groupedRows(grouped: Record<string, number>): [string, number][] {
  return Object.entries(grouped).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
}

export interface WaterfallStep {
  label: string;
  start: number;
  end: number;
  kind: "base" | "up" | "down" | "total";
}

/** Base value → each listed contribution → "other features" → model output. */
export function waterfallSteps(block: ShapBlock): WaterfallStep[] {
  const steps: WaterfallStep[] = [
    { label: "Average prediction", start: 0, end: block.base, kind: "base" },
  ];
  let acc = block.base;
  for (const item of block.top) {
    steps.push({
      label: featureLabel(item.feature),
      start: acc,
      end: acc + item.shap,
      kind: item.shap >= 0 ? "up" : "down",
    });
    acc += item.shap;
  }
  const rest = block.output - acc;
  if (Math.abs(rest) > 1e-9) {
    steps.push({
      label: "All other features",
      start: acc,
      end: block.output,
      kind: rest >= 0 ? "up" : "down",
    });
  }
  steps.push({ label: "This forecast", start: 0, end: block.output, kind: "total" });
  return steps;
}

function groupedOption(rows: [string, number][], t: ChartTheme): EChartsOption {
  const up = t.dark ? UP.dark : UP.light;
  const down = t.dark ? DOWN.dark : DOWN.light;
  const ordered = [...rows].reverse();
  return {
    grid: { left: 150, right: 24, top: 8, bottom: 28 },
    tooltip: {
      trigger: "item",
      formatter: (p: unknown) => {
        const { name, value } = p as { name: string; value: number };
        return `${name}: ${value >= 0 ? "raises" : "lowers"} it by ${formatNumber(Math.abs(value), 3)}`;
      },
    },
    xAxis: {
      type: "value",
      axisLabel: { color: t.muted, hideOverlap: true },
      splitLine: { lineStyle: { color: t.grid } },
    },
    yAxis: {
      type: "category",
      data: ordered.map((r) => r[0]),
      axisLabel: { color: t.text, width: 140, overflow: "truncate" },
      axisTick: { show: false },
      axisLine: { lineStyle: { color: t.grid } },
    },
    series: [
      {
        type: "bar",
        barMaxWidth: 18,
        data: ordered.map(([, v]) => ({
          value: v,
          itemStyle: {
            color: v >= 0 ? up : down,
            borderRadius: v >= 0 ? [0, 4, 4, 0] : [4, 0, 0, 4],
          },
        })),
      },
    ],
  };
}

/** Horizontal waterfall. Bars are stacked on a transparent spacer, shifted by `offset` so
 * every stacked value is positive even when log-odds are negative. */
function waterfallOption(steps: WaterfallStep[], t: ChartTheme): EChartsOption {
  const up = t.dark ? UP.dark : UP.light;
  const down = t.dark ? DOWN.dark : DOWN.light;
  const lo = Math.min(0, ...steps.flatMap((s) => [s.start, s.end]));
  const offset = -lo;
  const ordered = [...steps].reverse();
  const color = (s: WaterfallStep) => (s.kind === "up" ? up : s.kind === "down" ? down : t.navy);
  return {
    grid: { left: 170, right: 24, top: 8, bottom: 28 },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      formatter: (ps: unknown) => {
        const p = (ps as { dataIndex: number }[])[0];
        const s = ordered[p.dataIndex];
        if (s.kind === "base" || s.kind === "total") return `${s.label}: ${formatNumber(s.end, 3)}`;
        const d = s.end - s.start;
        return `${s.label}: ${d >= 0 ? "+" : "−"}${formatNumber(Math.abs(d), 3)}`;
      },
    },
    xAxis: {
      type: "value",
      axisLabel: {
        color: t.muted,
        hideOverlap: true,
        formatter: (v: number) => formatNumber(v - offset, 2),
      },
      splitLine: { lineStyle: { color: t.grid } },
    },
    yAxis: {
      type: "category",
      data: ordered.map((s) => s.label),
      axisLabel: { color: t.text, width: 160, overflow: "truncate" },
      axisTick: { show: false },
    },
    series: [
      {
        type: "bar",
        stack: "w",
        silent: true,
        itemStyle: { color: "transparent" },
        data: ordered.map((s) => Math.min(s.start, s.end) + offset),
      },
      {
        type: "bar",
        stack: "w",
        barMaxWidth: 16,
        data: ordered.map((s) => ({
          value: Math.max(Math.abs(s.end - s.start), 1e-6),
          itemStyle: { color: color(s), borderRadius: 4 },
        })),
      },
    ],
  };
}

const TARGET_TEXT: Record<Target, { label: string; unit: string }> = {
  spike: { label: "Spike risk", unit: "log-odds" },
  price: { label: "Price change", unit: "log price change" },
};

/**
 * "Why?" panel: SHAP contributions grouped by driver family, the detailed waterfall for the
 * top features, and the model's plain-language narrative.
 */
export function ShapPanel({
  shap,
  grouped,
  narrative,
  context,
}: {
  shap: ShapPayload;
  grouped: Grouped;
  narrative: string;
  context: string;
}) {
  const [target, setTarget] = React.useState<Target>("spike");
  const rows = React.useMemo(() => groupedRows(grouped[target] ?? {}), [grouped, target]);
  const block = shap[target];
  const steps = React.useMemo(() => (block ? waterfallSteps(block) : []), [block]);
  const { label, unit } = TARGET_TEXT[target];
  const top = rows
    .slice(0, 3)
    .map(([k, v]) => `${k} ${v >= 0 ? "raises" : "lowers"} it`)
    .join("; ");

  const gOpt = React.useCallback((t: ChartTheme) => groupedOption(rows, t), [rows]);
  const wOpt = React.useCallback((t: ChartTheme) => waterfallOption(steps, t), [steps]);

  return (
    <section aria-labelledby="why-heading" className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <h2 id="why-heading" className="text-ink font-serif text-xl font-semibold">
          Why? <span className="text-muted text-base font-normal">{context}</span>
        </h2>
        <Segmented
          label="Explain"
          value={target}
          onChange={setTarget}
          options={[
            { value: "spike", label: "Spike risk" },
            { value: "price", label: "Price forecast" },
          ]}
        />
      </div>
      <div className="border-line bg-card shadow-card flex gap-3 rounded-xl border p-4">
        <Lightbulb className="text-amber-dark dark:text-amber mt-0.5 size-5 shrink-0" aria-hidden />
        <p className="text-ink text-sm leading-relaxed" data-testid="narrative">
          {narrative}
        </p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard
          title={`${label}: drivers by family`}
          description={`SHAP contribution in ${unit}. Red raises it, blue lowers it.`}
          label={`${label} drivers for ${context}. ${top}.`}
          option={gOpt}
          height={Math.max(220, rows.length * 28 + 40)}
          table={{
            columns: ["Driver family", "Contribution", "Effect"],
            rows: rows.map(([k, v]) => [k, formatNumber(v, 4), v >= 0 ? "raises" : "lowers"]),
          }}
        />
        <ChartCard
          title={`${label}: detailed waterfall`}
          description={`From the average prediction to this forecast, top ${block?.top.length ?? 0} features (${unit}).`}
          label={`Waterfall of the ${label.toLowerCase()} prediction for ${context}, from ${formatNumber(block?.base, 2)} to ${formatNumber(block?.output, 2)}.`}
          option={wOpt}
          height={Math.max(260, steps.length * 26 + 40)}
          table={{
            columns: ["Step", "Feature value", "Contribution", "Running total"],
            rows: steps.map((s, i) => {
              const item = i > 0 && i <= (block?.top.length ?? 0) ? block?.top[i - 1] : undefined;
              const delta =
                s.kind === "base" || s.kind === "total" ? null : formatNumber(s.end - s.start, 4);
              return [
                s.label,
                item?.value != null ? formatNumber(item.value, 3) : null,
                delta,
                formatNumber(s.end, 4),
              ];
            }),
          }}
          footer="These are the inputs the model relied on, not proven causes."
        />
      </div>
    </section>
  );
}
