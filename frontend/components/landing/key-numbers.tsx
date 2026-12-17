"use client";

import { CalendarClock, Gauge, Globe2, Wheat } from "lucide-react";

import { useSummary } from "@/components/layout/demo-banner";
import { Card, IconCircle } from "@/components/ui/card";
import { ErrorState, Skeleton } from "@/components/ui/states";
import { formatMonth } from "@/lib/format";
import { CountUp, FadeUp } from "@/lib/motion";

export function KeyNumbers() {
  const q = useSummary();
  if (q.isError) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  const d = q.data;
  const gain =
    d?.mase_h1 != null && d.mase_h1_seasonal_naive
      ? 1 - d.mase_h1 / d.mase_h1_seasonal_naive
      : null;
  const tiles = [
    {
      icon: Globe2,
      label: "Countries covered",
      value: d ? <CountUp value={d.countries} /> : null,
      note: d?.data_is_demo ? "synthetic demo panel" : "with monthly prices",
    },
    {
      icon: Wheat,
      label: "Staple commodities",
      value: d ? <CountUp value={d.commodities} /> : null,
      note: "rice, wheat, maize, vegetable oil",
    },
    {
      icon: CalendarClock,
      label: "Latest data",
      value: d ? formatMonth(d.latest_month) : null,
      note: d?.data_is_demo ? "Demo Mode" : "most recent month in the panel",
    },
    {
      icon: Gauge,
      label: "1-month forecast error",
      value:
        gain != null ? (
          <CountUp value={gain * 100} format={(v) => `${Math.round(v)}% lower`} />
        ) : d ? (
          "Pending"
        ) : null,
      note:
        gain != null
          ? `MASE ${d!.mase_h1!.toFixed(2)} vs ${d!.mase_h1_seasonal_naive!.toFixed(2)} for the seasonal-naive baseline (hold-out${d!.data_is_demo ? ", demo data" : ""})`
          : "back-test metrics appear when the evaluation finishes",
    },
  ];
  return (
    <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-label="Key numbers">
      {tiles.map((t, i) => (
        <li key={t.label}>
          <FadeUp delay={i * 0.06} className="h-full">
            <Card className="h-full p-4 sm:p-6">
              <IconCircle icon={t.icon} />
              <p className="text-muted mt-3 text-sm">{t.label}</p>
              <p className="text-ink font-serif text-3xl font-semibold tabular-nums">
                {t.value ?? <Skeleton className="mt-1 h-8 w-20" />}
              </p>
              <p className="text-muted mt-1 text-xs">{t.note}</p>
            </Card>
          </FadeUp>
        </li>
      ))}
    </ul>
  );
}
