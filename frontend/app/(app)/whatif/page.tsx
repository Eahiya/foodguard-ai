"use client";

import { useMutation } from "@tanstack/react-query";
import { FlaskConical, Play, RotateCcw, Sigma } from "lucide-react";
import * as React from "react";

import { RequireAuth } from "@/components/auth/require-auth";
import { ChartCard } from "@/components/charts/chart-card";
import { Provenance } from "@/components/forecast/provenance";
import { groupedRows } from "@/components/forecast/shap-panel";
import { PageHeader } from "@/components/layout/page-header";
import { SpikeChip } from "@/components/risk-badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Select } from "@/components/ui/form";
import { Slider } from "@/components/ui/slider";
import { EmptyState, ErrorState, LoadingBlock } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { api, unwrap } from "@/lib/api/client";
import { useCountries } from "@/lib/api/hooks";
import type { Adjustments, ScenarioForecast, WhatIfResponse } from "@/lib/api/types";
import type { ChartTheme } from "@/lib/chart-theme";
import type { EChartsOption } from "@/lib/echarts";
import { featureLabel } from "@/lib/features";
import { formatChange, formatMonth, formatNumber, formatPp, formatPrice } from "@/lib/format";
import { COMMODITIES, commodityLabel } from "@/lib/risk";

const ZERO: Required<Adjustments> = {
  fuel_pct: 0,
  fx_pct: 0,
  rainfall_sigma: 0,
  conflict_pct: 0,
  intl_price_pct: 0,
};

const SLIDERS: {
  key: keyof Adjustments;
  label: string;
  min: number;
  max: number;
  step: number;
  fmt: (v: number) => string;
}[] = [
  {
    key: "fuel_pct",
    label: "Fuel price (Brent)",
    min: -50,
    max: 100,
    step: 5,
    fmt: (v) => `${v > 0 ? "+" : ""}${v}%`,
  },
  {
    key: "fx_pct",
    label: "Currency vs US$ (+ = weaker)",
    min: -30,
    max: 60,
    step: 5,
    fmt: (v) => `${v > 0 ? "+" : ""}${v}%`,
  },
  {
    key: "rainfall_sigma",
    label: "Rainfall anomaly",
    min: -3,
    max: 3,
    step: 0.5,
    fmt: (v) => `${v > 0 ? "+" : ""}${v} σ`,
  },
  {
    key: "conflict_pct",
    label: "Conflict level (events)",
    min: -100,
    max: 300,
    step: 25,
    fmt: (v) => `${v > 0 ? "+" : ""}${v}%`,
  },
  {
    key: "intl_price_pct",
    label: "World price of this commodity",
    min: -50,
    max: 100,
    step: 5,
    fmt: (v) => `${v > 0 ? "+" : ""}${v}%`,
  },
];

function shapChange(res: WhatIfResponse) {
  const base = (res.baseline[0]?.grouped as { spike?: Record<string, number> }).spike ?? {};
  const scen = (res.scenario[0]?.grouped as { spike?: Record<string, number> }).spike ?? {};
  const keys = Array.from(new Set([...Object.keys(base), ...Object.keys(scen)]));
  return groupedRows(Object.fromEntries(keys.map((k) => [k, (scen[k] ?? 0) - (base[k] ?? 0)])));
}

function changeOption(rows: [string, number][], t: ChartTheme): EChartsOption {
  const ordered = [...rows].reverse();
  const up = t.dark ? "#f08a80" : "#B83227";
  const down = t.dark ? "#338ced" : "#257de0";
  return {
    grid: { left: 150, right: 24, top: 8, bottom: 28 },
    tooltip: { trigger: "item", valueFormatter: (v) => formatNumber(v as number, 3) },
    xAxis: {
      type: "value",
      axisLabel: { color: t.muted, hideOverlap: true },
      splitLine: { lineStyle: { color: t.grid } },
    },
    yAxis: {
      type: "category",
      data: ordered.map((r) => r[0]),
      axisLabel: { color: t.text },
      axisTick: { show: false },
    },
    series: [
      {
        type: "bar",
        barMaxWidth: 18,
        data: ordered.map(([, v]) => ({
          value: v,
          itemStyle: { color: v >= 0 ? up : down, borderRadius: 4 },
        })),
      },
    ],
  };
}

function Side({
  title,
  f,
  last,
  currency,
  unit,
}: {
  title: string;
  f: ScenarioForecast;
  last: number;
  currency?: string;
  unit?: string;
}) {
  return (
    <div className="border-line rounded-lg border p-4">
      <p className="text-muted text-xs font-semibold tracking-wide uppercase">{title}</p>
      <p className="text-ink mt-1 font-serif text-xl font-semibold tabular-nums">
        {formatPrice(f.p50, currency, unit)}
      </p>
      <p className="text-muted text-xs">
        80% interval {formatPrice(f.p10)} – {formatPrice(f.p90)} · {formatChange(f.p50 / last - 1)}{" "}
        vs latest
      </p>
      <div className="mt-2">
        <SpikeChip p={f.spike_prob} />
      </div>
    </div>
  );
}

function Results({
  res,
  currency,
  unit,
}: {
  res: WhatIfResponse;
  currency?: string;
  unit?: string;
}) {
  const rows = React.useMemo(() => shapChange(res), [res]);
  const opt = React.useCallback((t: ChartTheme) => changeOption(rows, t), [rows]);
  return (
    <div className="space-y-6">
      <Provenance
        modelVersion={res.model_version}
        dataAsOf={res.origin_month}
        isDemo={res.is_demo}
      />
      {res.baseline.map((b, i) => {
        const s = res.scenario[i];
        const d = res.delta[i];
        return (
          <Card key={b.horizon}>
            <CardHeader
              as="h3"
              title={`${b.horizon}-month forecast · ${formatMonth(b.target_month)}`}
              description={`Median ${formatChange(d.p50_pct / 100)} · spike probability ${formatPp(d.spike_prob)} versus baseline`}
            />
            <CardBody className="grid gap-3 sm:grid-cols-2">
              <Side title="Baseline" f={b} last={res.last_price} currency={currency} unit={unit} />
              <Side title="Scenario" f={s} last={res.last_price} currency={currency} unit={unit} />
            </CardBody>
          </Card>
        );
      })}
      <ChartCard
        title="SHAP change: spike risk"
        description="Scenario minus baseline contribution of each driver family (log-odds). Red pushes risk up, blue down."
        icon={Sigma}
        label={`Change in spike-risk drivers under the scenario. Largest: ${rows
          .slice(0, 3)
          .map(([k, v]) => `${k} ${v >= 0 ? "+" : ""}${formatNumber(v, 2)}`)
          .join(", ")}.`}
        option={opt}
        height={Math.max(220, rows.length * 28 + 40)}
        table={{
          columns: ["Driver family", "Change (log-odds)"],
          rows: rows.map(([k, v]) => [k, formatNumber(v, 4)]),
        }}
      />
      <Card>
        <CardHeader as="h3" title="Scenario narrative" />
        <CardBody>
          <p className="text-ink text-sm">{res.scenario[0]?.narrative}</p>
        </CardBody>
      </Card>
      <Card>
        <CardHeader
          as="h3"
          title="Model inputs changed"
          description="Feature values before and after the shocks."
        />
        <CardBody>
          {res.feature_changes.length === 0 ? (
            <EmptyState title="No inputs changed">
              All sliders are at zero, or this series lacks those drivers.
            </EmptyState>
          ) : (
            <Table caption="Model inputs changed by the scenario">
              <thead>
                <tr>
                  <Th>Input</Th>
                  <Th>Before</Th>
                  <Th>After</Th>
                </tr>
              </thead>
              <tbody>
                {res.feature_changes.map((c) => (
                  <tr key={c.feature}>
                    <Td>{featureLabel(c.feature)}</Td>
                    <Td className="tabular-nums">{formatNumber(c.before, 3)}</Td>
                    <Td className="tabular-nums">{formatNumber(c.after, 3)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </CardBody>
      </Card>
      <p className="text-muted text-xs">
        A scenario changes the model’s inputs and re-runs it. It shows what the model would
        forecast, not what will happen; drivers outside the model are held fixed.
      </p>
    </div>
  );
}

function WhatIf() {
  const countries = useCountries(true);
  const [iso3, setIso3] = React.useState("");
  const [commodity, setCommodity] = React.useState("rice");
  const [adj, setAdj] = React.useState<Required<Adjustments>>(ZERO);
  const run = useMutation({
    mutationFn: (body: { iso3: string; commodity: string; adjustments: Adjustments }) =>
      unwrap(api.POST("/api/v1/whatif", { body })),
  });

  const list = countries.data ?? [];
  const country = list.find((c) => c.iso3 === iso3) ?? list[0];
  const available = COMMODITIES.filter((c) =>
    country?.coverage.some((v) => v.commodity === c && v.qualifies),
  );
  const com = available.includes(commodity as (typeof COMMODITIES)[number])
    ? commodity
    : available[0];

  if (countries.isPending) return <LoadingBlock />;
  if (countries.isError)
    return <ErrorState error={countries.error} onRetry={() => void countries.refetch()} />;

  return (
    <>
      <PageHeader
        title="What-if scenarios"
        description="Shock the drivers and see how the forecast and spike risk respond, next to the baseline."
      />
      <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
        <Card className="h-fit lg:sticky lg:top-24">
          <CardHeader icon={FlaskConical} title="Scenario" />
          <CardBody>
            <form
              className="space-y-5"
              onSubmit={(e) => {
                e.preventDefault();
                if (country && com)
                  run.mutate({ iso3: country.iso3, commodity: com, adjustments: adj });
              }}
            >
              <Field label="Country" htmlFor="wi-country">
                <Select
                  id="wi-country"
                  className="w-full"
                  value={country?.iso3 ?? ""}
                  onChange={(e) => setIso3(e.target.value)}
                >
                  {list.map((c) => (
                    <option key={c.iso3} value={c.iso3}>
                      {c.name}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Commodity" htmlFor="wi-commodity">
                <Select
                  id="wi-commodity"
                  className="w-full"
                  value={com ?? ""}
                  onChange={(e) => setCommodity(e.target.value)}
                >
                  {available.map((c) => (
                    <option key={c} value={c}>
                      {commodityLabel(c)}
                    </option>
                  ))}
                </Select>
              </Field>
              {SLIDERS.map((s) => (
                <Slider
                  key={s.key}
                  id={`wi-${s.key}`}
                  label={s.label}
                  value={adj[s.key]}
                  min={s.min}
                  max={s.max}
                  step={s.step}
                  format={s.fmt}
                  onChange={(v) => setAdj((a) => ({ ...a, [s.key]: v }))}
                />
              ))}
              <div className="flex gap-2">
                <Button type="submit" className="flex-1" disabled={run.isPending || !com}>
                  <Play /> {run.isPending ? "Running…" : "Run scenario"}
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => setAdj(ZERO)}
                  aria-label="Reset all sliders"
                >
                  <RotateCcw />
                </Button>
              </div>
            </form>
          </CardBody>
        </Card>
        <div aria-live="polite">
          {run.isPending ? (
            <LoadingBlock className="bg-card rounded-xl p-6" label="Running the scenario" />
          ) : run.isError ? (
            <Card>
              <ErrorState
                error={run.error}
                onRetry={() => run.variables && run.mutate(run.variables)}
              />
            </Card>
          ) : run.data ? (
            <Results res={run.data} />
          ) : (
            <Card>
              <EmptyState icon={FlaskConical} title="Set the sliders and run a scenario">
                With every slider at zero the scenario reproduces the published forecast.
              </EmptyState>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}

export default function WhatIfPage() {
  return (
    <RequireAuth role="analyst">
      <WhatIf />
    </RequireAuth>
  );
}
