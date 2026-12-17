import { TriangleAlert } from "lucide-react";

import { RiskBadge } from "@/components/risk-badge";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import type { Forecast } from "@/lib/api/types";
import { formatChange, formatMonth, formatPrice } from "@/lib/format";

import { SpikeGauge } from "./spike-gauge";

/** One horizon: median with its 80% interval, change vs the last price, projected band. */
export function ForecastSummary({
  forecast: f,
  lastPrice,
  currency,
  unit,
}: {
  forecast: Forecast;
  lastPrice: number | null | undefined;
  currency?: string | null;
  unit?: string | null;
}) {
  const change = lastPrice ? f.p50 / lastPrice - 1 : null;
  return (
    <Card className="p-4 sm:p-6">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-muted text-sm">
            {f.horizon}-month forecast · {formatMonth(f.target_month)}
          </p>
          <p className="text-ink font-serif text-2xl font-semibold tabular-nums">
            {formatPrice(f.p50, currency, unit)}
          </p>
          <p className="text-muted text-sm">
            80% interval {formatPrice(f.p10)} – {formatPrice(f.p90)}
            {change != null && <> · {formatChange(change)} vs latest</>}
          </p>
        </div>
        <RiskBadge band={f.alps_band} prefix="ALPS" />
      </div>
    </Card>
  );
}

/** Spike risk (the classifier looks 3 months ahead) with the anomaly flag. */
export function SpikeCard({ forecast: f }: { forecast: Forecast }) {
  return (
    <Card className="p-4 sm:p-6">
      <div className="flex items-center justify-between gap-2">
        <p className="text-ink text-sm font-medium">Spike risk</p>
        {f.anomaly_flag ? (
          <Badge tone="amber" title={f.anomaly_source ?? undefined}>
            <TriangleAlert className="size-3" aria-hidden /> Anomaly detected
          </Badge>
        ) : (
          <Badge tone="outline">No anomaly</Badge>
        )}
      </div>
      <SpikeGauge p={f.spike_prob} horizon={3} className="mt-2" />
      <p className="text-muted mt-2 text-xs">
        Calibrated probability that the price reaches ALPS Alert or Crisis within 3 months.
        {f.anomaly_flag && f.anomaly_source ? ` Anomaly flagged by: ${f.anomaly_source}.` : ""}
      </p>
    </Card>
  );
}
