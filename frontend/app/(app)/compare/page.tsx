"use client";

import { useQueries } from "@tanstack/react-query";
import { GitCompare, X } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { ChartCard } from "@/components/charts/chart-card";
import { PageHeader } from "@/components/layout/page-header";
import { RiskBadge, SpikeChip } from "@/components/risk-badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Select } from "@/components/ui/form";
import { Segmented } from "@/components/ui/segmented";
import { EmptyState, ErrorState, LoadingBlock } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { api, unwrap } from "@/lib/api/client";
import { useCountries } from "@/lib/api/hooks";
import type { Country, Forecasts, Series } from "@/lib/api/types";
import type { ChartTheme } from "@/lib/chart-theme";
import type { EChartsOption } from "@/lib/echarts";
import { formatChange, formatMonth, formatNumber } from "@/lib/format";
import { COMMODITIES, commodityLabel } from "@/lib/risk";

type Mode = "countries" | "commodities";
type Scale = "index" | "usd";
type Pick = { iso3: string; commodity: string };
const MAX = 4;
const YEARS = 5;

function label(p: Pick, countries: Country[], mode: Mode) {
  const name = countries.find((c) => c.iso3 === p.iso3)?.name ?? p.iso3;
  return mode === "countries" ? name : commodityLabel(p.commodity);
}

/** Last YEARS years; "index" rebases each series to 100 at its first month in the window. */
function lines(series: Series[], scale: Scale) {
  return series.map((s) => {
    const pts = s.points.slice(-YEARS * 12);
    const v = (p: (typeof pts)[number]) => (scale === "usd" ? p.price_usd : p.price_local);
    const base = pts.map(v).find((x) => x != null && x > 0) ?? null;
    return pts.map((p) => {
      const x = v(p);
      return [p.month, x == null ? null : scale === "index" && base ? (x / base) * 100 : x] as [
        string,
        number | null,
      ];
    });
  });
}

function option(
  names: string[],
  data: [string, number | null][][],
  scale: Scale,
  t: ChartTheme,
): EChartsOption {
  return {
    grid: { left: 56, right: 96, top: 64, bottom: 40 },
    legend: { top: 0, left: 0, textStyle: { color: t.text } },
    tooltip: { trigger: "axis", valueFormatter: (v) => formatNumber(v as number, 2) },
    xAxis: {
      type: "time",
      axisLabel: { color: t.muted, hideOverlap: true },
      axisLine: { lineStyle: { color: t.grid } },
    },
    yAxis: {
      type: "value",
      scale: true,
      name: scale === "index" ? "Index (first month = 100)" : "USD per unit",
      nameGap: 14,
      nameTextStyle: { color: t.muted, align: "left" },
      axisLabel: { color: t.muted },
      splitLine: { lineStyle: { color: t.grid } },
    },
    series: names.map((n, i) => ({
      name: n,
      type: "line",
      showSymbol: false,
      connectNulls: false,
      data: data[i],
      lineStyle: {
        width: 2,
        color: t.series[i],
        type: i === 1 ? "dashed" : i === 3 ? "dotted" : "solid",
      },
      itemStyle: { color: t.series[i] },
      endLabel: {
        show: true,
        formatter: n,
        color: t.text,
        fontSize: 11,
        width: 88,
        overflow: "truncate",
      },
    })),
  };
}

export default function ComparePage() {
  const countries = useCountries(true);
  const [mode, setMode] = React.useState<Mode>("countries");
  const [scale, setScale] = React.useState<Scale>("index");
  const [commodity, setCommodity] = React.useState("rice");
  const [country, setCountry] = React.useState("");
  const [picked, setPicked] = React.useState<string[]>([]);
  const list = React.useMemo(() => countries.data ?? [], [countries.data]);

  // Defaults once countries load: first three countries / first country's commodities.
  React.useEffect(() => {
    if (!list.length || picked.length) return;
    setCountry(list[0].iso3);
    setPicked(list.slice(0, 3).map((c) => c.iso3));
  }, [list, picked.length]);

  const has = (c: Country, com: string) => c.coverage.some((v) => v.commodity === com);
  const picks: Pick[] =
    mode === "countries"
      ? picked
          .filter((i) => list.some((c) => c.iso3 === i && has(c, commodity)))
          .map((iso3) => ({ iso3, commodity }))
      : picked
          .filter((com) => COMMODITIES.includes(com as never))
          .map((com) => ({ iso3: country, commodity: com }));

  const seriesQ = useQueries({
    queries: picks.map((p) => ({
      queryKey: ["series", p.iso3, p.commodity, null],
      queryFn: () => unwrap(api.GET("/api/v1/series/{iso3}/{commodity}", { params: { path: p } })),
    })),
  });
  const fcQ = useQueries({
    queries: picks.map((p) => ({
      queryKey: ["forecasts", p.iso3, p.commodity],
      queryFn: () =>
        unwrap(api.GET("/api/v1/forecasts/{iso3}/{commodity}", { params: { path: p } })),
    })),
  });

  function switchMode(m: Mode) {
    setMode(m);
    if (m === "countries") setPicked(list.slice(0, 3).map((c) => c.iso3));
    else {
      const c = list.find((x) => x.iso3 === country) ?? list[0];
      setPicked(COMMODITIES.filter((com) => c && has(c, com)).slice(0, MAX));
    }
  }

  const options =
    mode === "countries"
      ? list.filter((c) => has(c, commodity)).map((c) => ({ value: c.iso3, label: c.name }))
      : COMMODITIES.filter((com) => list.find((c) => c.iso3 === country && has(c, com))).map(
          (c) => ({
            value: c,
            label: commodityLabel(c),
          }),
        );
  const addable = options.filter((o) => !picked.includes(o.value));

  if (countries.isPending) return <LoadingBlock />;
  if (countries.isError)
    return <ErrorState error={countries.error} onRetry={() => void countries.refetch()} />;

  const ready = seriesQ.every((q) => q.data) && picks.length > 0;
  const failed = [...seriesQ, ...fcQ].find((q) => q.isError);
  const names = picks.map((p) => label(p, list, mode));
  const series = seriesQ.map((q) => q.data).filter(Boolean) as Series[];
  const data = ready ? lines(series, scale) : [];
  const allMonths = Array.from(new Set(data.flatMap((d) => d.map((x) => x[0])))).sort();

  return (
    <>
      <PageHeader
        title="Compare"
        description={`Up to ${MAX} countries or commodities on one chart, with their current risk.`}
      />
      <Card className="mb-6">
        <CardBody className="flex flex-col gap-4 pt-5 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex flex-wrap items-end gap-4">
            <Segmented
              label="Compare"
              value={mode}
              onChange={switchMode}
              options={[
                { value: "countries", label: "Countries" },
                { value: "commodities", label: "Commodities" },
              ]}
            />
            {mode === "countries" ? (
              <Field label="Commodity" htmlFor="cmp-commodity">
                <Select
                  id="cmp-commodity"
                  value={commodity}
                  onChange={(e) => setCommodity(e.target.value)}
                >
                  {COMMODITIES.map((c) => (
                    <option key={c} value={c}>
                      {commodityLabel(c)}
                    </option>
                  ))}
                </Select>
              </Field>
            ) : (
              <Field label="Country" htmlFor="cmp-country">
                <Select
                  id="cmp-country"
                  value={country}
                  onChange={(e) => {
                    setCountry(e.target.value);
                    const c = list.find((x) => x.iso3 === e.target.value);
                    setPicked(COMMODITIES.filter((com) => c && has(c, com)).slice(0, MAX));
                  }}
                >
                  {list.map((c) => (
                    <option key={c.iso3} value={c.iso3}>
                      {c.name}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
            <Field label={`Add (${picks.length}/${MAX})`} htmlFor="cmp-add">
              <Select
                id="cmp-add"
                value=""
                disabled={picks.length >= MAX || addable.length === 0}
                onChange={(e) =>
                  e.target.value && setPicked((p) => [...p, e.target.value].slice(0, MAX))
                }
              >
                <option value="">Choose…</option>
                {addable.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <Segmented
            label="Scale"
            value={scale}
            onChange={setScale}
            options={[
              { value: "index", label: "Index = 100" },
              { value: "usd", label: "US$" },
            ]}
          />
        </CardBody>
        {picks.length > 0 && (
          <ul className="flex flex-wrap gap-2 px-5 pb-5" aria-label="Selected series">
            {picks.map((p, i) => (
              <li key={`${p.iso3}-${p.commodity}`}>
                <span className="border-line inline-flex items-center gap-1 rounded-full border py-0.5 pr-1 pl-3 text-sm">
                  {names[i]}
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-6"
                    aria-label={`Remove ${names[i]}`}
                    onClick={() =>
                      setPicked((x) =>
                        x.filter((v) => v !== (mode === "countries" ? p.iso3 : p.commodity)),
                      )
                    }
                  >
                    <X className="!size-3.5" />
                  </Button>
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {picks.length === 0 ? (
        <Card>
          <EmptyState icon={GitCompare} title="Pick up to four series to compare" />
        </Card>
      ) : failed ? (
        <Card>
          <ErrorState
            error={failed.error}
            onRetry={() => [...seriesQ, ...fcQ].forEach((q) => void q.refetch())}
          />
        </Card>
      ) : !ready ? (
        <LoadingBlock className="bg-card rounded-xl p-6" />
      ) : (
        <div className="space-y-6">
          <ChartCard
            title={scale === "index" ? "Price index, last 5 years" : "Price in US$, last 5 years"}
            description={
              scale === "index"
                ? "Each series rebased to 100 at its first month, so different currencies and units compare on one scale."
                : "Converted to US$ at the monthly exchange rate. Units differ between commodities (kg or litre)."
            }
            icon={GitCompare}
            label={`${names.join(", ")}: ${scale === "index" ? "price index" : "US dollar price"} over the last ${YEARS} years. Latest: ${names
              .map((n, i) => `${n} ${formatNumber(data[i].at(-1)?.[1] ?? null, 1)}`)
              .join(", ")}.`}
            option={(t) => option(names, data, scale, t)}
            height={400}
            table={{
              columns: ["Month", ...names],
              rows: allMonths
                .slice()
                .reverse()
                .map((m) => [
                  formatMonth(m),
                  ...data.map((d) => formatNumber(d.find((x) => x[0] === m)?.[1] ?? null, 2)),
                ]),
            }}
          />
          <Card>
            <CardHeader
              title="Risk table"
              description="Latest published forecasts for each series."
            />
            <CardBody>
              <Table caption="Risk for the compared series">
                <thead>
                  <tr>
                    <Th>Series</Th>
                    <Th>Spike risk (3 months)</Th>
                    <Th>1-month median (80% interval)</Th>
                    <Th>Change</Th>
                    <Th>ALPS in 1 month</Th>
                    <Th className="hidden md:table-cell">Data as of</Th>
                  </tr>
                </thead>
                <tbody>
                  {picks.map((p, i) => {
                    const f = fcQ[i].data as Forecasts | undefined;
                    const h1 = f?.forecasts.find((x) => x.horizon === 1);
                    return (
                      <tr key={`${p.iso3}-${p.commodity}`}>
                        <Td>
                          <Link
                            className="text-navy font-medium underline-offset-2 hover:underline dark:text-[#8fbaf0]"
                            href={`/country/${p.iso3}?commodity=${p.commodity}`}
                          >
                            {mode === "countries"
                              ? names[i]
                              : `${names[i]} (${list.find((c) => c.iso3 === p.iso3)?.name})`}
                          </Link>
                        </Td>
                        <Td>{h1 ? <SpikeChip p={h1.spike_prob} /> : "—"}</Td>
                        <Td className="tabular-nums">
                          {h1
                            ? `${formatNumber(h1.p50)} ${f?.currency ?? ""} (${formatNumber(h1.p10)}–${formatNumber(h1.p90)})`
                            : "No forecast"}
                        </Td>
                        <Td className="tabular-nums">
                          {h1 && f?.last_price ? formatChange(h1.p50 / f.last_price - 1) : "—"}
                        </Td>
                        <Td>{h1 ? <RiskBadge band={h1.alps_band} /> : "—"}</Td>
                        <Td className="text-muted hidden md:table-cell">
                          {formatMonth(h1?.data_as_of)}
                        </Td>
                      </tr>
                    );
                  })}
                </tbody>
              </Table>
              <p className="text-muted mt-3 text-xs">
                Model{" "}
                <code className="font-mono">
                  {(fcQ.find((q) => q.data?.forecasts[0])?.data as Forecasts | undefined)
                    ?.forecasts[0]?.model_version ?? "—"}
                </code>
              </p>
            </CardBody>
          </Card>
        </div>
      )}
    </>
  );
}
