"use client";

import ReactEChartsCore from "echarts-for-react/lib/core";
import { useTheme } from "next-themes";
import * as React from "react";

import { chartTheme, type ChartTheme } from "@/lib/chart-theme";
import { echarts, type EChartsOption } from "@/lib/echarts";

export interface EChartHandle {
  toPng: () => string | null;
}

export function useChartTheme(): ChartTheme {
  const { resolvedTheme } = useTheme();
  return chartTheme(resolvedTheme === "dark");
}

/**
 * One ECharts canvas. The canvas is hidden from assistive tech; the wrapper carries
 * role="img" with `label`, and every chart has a data table next to it (ChartCard).
 */
export const EChart = React.forwardRef<
  EChartHandle,
  {
    option: (t: ChartTheme) => EChartsOption;
    label: string;
    height?: number;
    className?: string;
    onEvents?: Record<string, (params: unknown) => void>;
  }
>(function EChart({ option, label, height = 320, className, onEvents }, ref) {
  const t = useChartTheme();
  const inner = React.useRef<ReactEChartsCore>(null);
  const reduce =
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const opt = React.useMemo<EChartsOption>(
    () => ({
      animation: !reduce,
      textStyle: {
        fontFamily: "Inter Variable, ui-sans-serif, system-ui, sans-serif",
        color: t.text,
      },
      ...option(t),
    }),
    [option, t, reduce],
  );

  React.useImperativeHandle(ref, () => ({
    toPng: () =>
      inner.current
        ?.getEchartsInstance()
        .getDataURL({ type: "png", pixelRatio: 2, backgroundColor: t.surface }) ?? null,
  }));

  return (
    <div role="img" aria-label={label} className={className}>
      <ReactEChartsCore
        ref={inner}
        echarts={echarts}
        option={opt}
        notMerge
        lazyUpdate
        style={{ height, width: "100%" }}
        onEvents={onEvents}
        opts={{ renderer: "canvas" }}
      />
    </div>
  );
});
