/**
 * Crisis replay helpers: wording and the two-panel replay chart (price above, spike
 * probability below, one shared month axis; never a dual y-axis).
 */
import type { ReplayEpisodeDetail } from "@/lib/api/types";
import type { ChartTheme } from "@/lib/chart-theme";
import type { EChartsOption } from "@/lib/echarts";
import { formatMonth, formatNumber, formatPct } from "@/lib/format";

export function leadLabel(lead: number): string {
  if (lead <= 0) return "No warning";
  return `${lead} month${lead === 1 ? "" : "s"} ahead`;
}

export function bandTone(band: string): "amber" | "crimson" | "neutral" {
  if (band === "Crisis") return "crimson";
  if (band === "Alert") return "amber";
  return "neutral";
}

/** Drop trailing months with neither a price nor a probability (after the last data). */
export function trimPath(ep: ReplayEpisodeDetail): ReplayEpisodeDetail["path"] {
  let last = ep.path.length - 1;
  while (last >= 0 && ep.path[last].price === null && ep.path[last].prob === null) last--;
  return ep.path.slice(0, last + 1);
}

/** First day of the month after `iso` (UTC), so a one-month episode still has width. */
function nextMonth(iso: string): string {
  const d = new Date(`${iso.slice(0, 7)}-01T00:00:00Z`);
  d.setUTCMonth(d.getUTCMonth() + 1);
  return d.toISOString().slice(0, 10);
}

const monthStart = (iso: string) => `${iso.slice(0, 7)}-01`;

export function replayChartOption(
  ep: ReplayEpisodeDetail,
  threshold: number,
  t: ChartTheme,
): EChartsOption {
  const path = trimPath(ep);
  const priceUnit = [ep.currency, ep.unit].filter(Boolean).join("/");
  const episodeArea = {
    silent: true,
    itemStyle: { color: t.dark ? "rgba(199,122,6,0.2)" : "rgba(199,122,6,0.14)" },
    label: { show: false },
    data: [[{ xAxis: monthStart(ep.onset_month) }, { xAxis: nextMonth(ep.end_month) }]] as [
      { xAxis: string },
      { xAxis: string },
    ][],
  };
  const first = path.length ? monthStart(path[0].month) : undefined;
  const lastData = path.length ? path[path.length - 1].month : ep.end_month;
  const max = nextMonth(lastData > ep.end_month ? lastData : ep.end_month);
  const axis = (gridIndex: number, show: boolean) => ({
    type: "time" as const,
    gridIndex,
    min: first,
    max,
    axisLabel: {
      show,
      color: t.muted,
      formatter: (v: number) => formatMonth(new Date(v).toISOString()),
    },
    axisTick: { show },
    splitLine: { show: false },
  });
  return {
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    tooltip: {
      trigger: "axis",
      formatter: (params: unknown) => {
        const list = params as { seriesName: string; value: [string, number | null] }[];
        if (!list.length) return "";
        const month = list[0].value[0];
        const point = path.find((p) => monthStart(p.month) === month);
        const lines = [`<strong>${formatMonth(month)}</strong>`];
        for (const s of list) {
          if (s.seriesName === "Price") lines.push(`Price: ${formatNumber(s.value[1], 2)}`);
          else lines.push(`Spike probability: ${formatPct(s.value[1])}`);
        }
        if (point?.band) lines.push(`Band: ${point.band}`);
        return lines.join("<br/>");
      },
    },
    grid: [
      { left: 64, right: 40, top: 28, height: "44%" },
      { left: 64, right: 40, top: "62%", bottom: 36 },
    ],
    xAxis: [axis(0, false), axis(1, true)],
    yAxis: [
      {
        type: "value",
        gridIndex: 0,
        scale: true,
        name: priceUnit ? `Price (${priceUnit})` : "Price",
        nameTextStyle: { align: "left", color: t.muted },
        axisLabel: { color: t.muted },
        splitLine: { lineStyle: { color: t.grid } },
      },
      {
        type: "value",
        gridIndex: 1,
        min: 0,
        max: 1,
        name: "Spike probability",
        nameTextStyle: { align: "left", color: t.muted },
        axisLabel: { color: t.muted, formatter: (v: number) => formatPct(v) },
        splitLine: { lineStyle: { color: t.grid } },
      },
    ],
    series: [
      {
        name: "Price",
        type: "line",
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: path.map((p) => [monthStart(p.month), p.price]),
        connectNulls: false,
        showSymbol: false,
        lineStyle: { width: 2, color: t.navy },
        itemStyle: { color: t.navy },
        markArea: episodeArea,
      },
      {
        name: "Spike probability",
        type: "line",
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: path.map((p) => [monthStart(p.month), p.prob]),
        connectNulls: false,
        symbolSize: 8,
        lineStyle: { width: 2, color: t.series[1] },
        itemStyle: { color: t.series[1], borderColor: t.surface, borderWidth: 2 },
        markArea: episodeArea,
        markLine: {
          silent: true,
          symbol: "none",
          data: [{ yAxis: threshold }],
          lineStyle: { color: t.muted, type: "dashed" },
          label: {
            formatter: `Warning threshold ${formatPct(threshold)}`,
            position: "insideEndTop",
            color: t.muted,
          },
        },
      },
    ],
  };
}
