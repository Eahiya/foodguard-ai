"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { BarChart3, CheckCircle2, Clock, Crosshair, Layers, TrendingDown } from "lucide-react";
import * as React from "react";

import { hasRole, useAuth } from "@/components/auth/auth-provider";
import { ChartCard } from "@/components/charts/chart-card";
import { PageHeader } from "@/components/layout/page-header";
import { DriftCard } from "@/components/models/drift-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Segmented } from "@/components/ui/segmented";
import { EmptyState, ErrorState, LoadingBlock, QueryState } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { api, unwrap } from "@/lib/api/client";
import { useModelMetrics, useModels } from "@/lib/api/hooks";
import type { ModelMetrics } from "@/lib/api/types";
import type { ChartTheme } from "@/lib/chart-theme";
import type { EChartsOption } from "@/lib/echarts";
import { featureLabel } from "@/lib/features";
import { formatDateTime, formatMonth, formatNumber, formatPct } from "@/lib/format";

type Row = Record<string, number>;
type Reliability = {
  bin_lo: number;
  bin_hi: number;
  n: number;
  observed: number;
  mean_pred: number;
};
type OverTime = {
  fold: number;
  origin: string;
  holdout?: boolean;
  horizon: number;
  model: string;
  n: number;
  mae_log: number;
  mase: number;
};

const MODEL_NAMES: Record<string, string> = {
  seasonal_naive: "Seasonal naive (baseline)",
  elastic_net: "Elastic net",
  random_forest: "Random forest",
  xgboost: "XGBoost",
  lightgbm: "LightGBM",
  lightgbm_per_commodity: "LightGBM per commodity",
  lightgbm_quantile: "LightGBM quantile (intervals)",
};
const modelName = (m: string) => MODEL_NAMES[m] ?? m;

function MetricsTable({ metrics, point }: { metrics: Record<string, unknown>; point?: string }) {
  const [h, setH] = React.useState<"h1" | "h3">("h1");
  const pooled =
    (metrics.pooled as { holdout?: Record<string, Record<string, Row>> } | undefined)?.holdout?.[
      h
    ] ?? {};
  const cls = (metrics.classification as { holdout?: Row } | undefined)?.holdout;
  const models = Object.keys(pooled).sort((a, b) => (pooled[a].mase ?? 9) - (pooled[b].mase ?? 9));
  return (
    <Card>
      <CardHeader
        icon={BarChart3}
        title="Baseline vs advanced models"
        description="Hold-out period, never seen in training or tuning. Lower is better for errors; MASE below 1 beats the seasonal-naive baseline."
        action={
          <Segmented
            label="Horizon"
            value={h}
            onChange={setH}
            options={[
              { value: "h1", label: "1 month" },
              { value: "h3", label: "3 months" },
            ]}
          />
        }
      />
      <CardBody className="space-y-6">
        {models.length === 0 ? (
          <EmptyState title="No back-test metrics for this version">
            The back-test runs in the background after the first start (several minutes), or with{" "}
            <code>make evaluate</code>.
          </EmptyState>
        ) : (
          <Table
            caption={`Price forecast errors, ${h === "h1" ? "1" : "3"}-month horizon, hold-out`}
          >
            <thead>
              <tr>
                <Th>Model</Th>
                <Th>MAE (log)</Th>
                <Th>RMSE (log)</Th>
                <Th>MAPE</Th>
                <Th>MASE</Th>
                <Th>80% coverage</Th>
                <Th className="hidden sm:table-cell">n</Th>
              </tr>
            </thead>
            <tbody>
              {models.map((m) => (
                <tr key={m} className={m === point ? "bg-leaf/5" : undefined}>
                  <Td>
                    {modelName(m)}{" "}
                    {m === point && (
                      <Badge tone="leaf" className="ml-1">
                        in use
                      </Badge>
                    )}
                  </Td>
                  <Td className="tabular-nums">{formatNumber(pooled[m].mae_log, 4)}</Td>
                  <Td className="tabular-nums">{formatNumber(pooled[m].rmse_log, 4)}</Td>
                  <Td className="tabular-nums">{formatNumber(pooled[m].mape, 2)}%</Td>
                  <Td className="font-semibold tabular-nums">{formatNumber(pooled[m].mase, 3)}</Td>
                  <Td className="tabular-nums">
                    {pooled[m].coverage_80 != null ? formatPct(pooled[m].coverage_80, 1) : "—"}
                  </Td>
                  <Td className="hidden tabular-nums sm:table-cell">{pooled[m].n}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
        {cls && (
          <div>
            <h3 className="text-ink mb-2 font-serif text-base font-semibold">
              Spike classifier (3-month window, hold-out)
            </h3>
            <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {[
                ["ROC-AUC", formatNumber(cls.roc_auc, 3)],
                ["PR-AUC", formatNumber(cls.pr_auc, 3)],
                ["Brier (calibrated)", formatNumber(cls.brier, 3)],
                ["Brier (raw)", formatNumber(cls.brier_raw, 3)],
                [`Precision @ ${cls.threshold}`, formatPct(cls.precision)],
                [`Recall @ ${cls.threshold}`, formatPct(cls.recall)],
              ].map(([k, v]) => (
                <div key={k} className="border-line rounded-lg border p-3">
                  <dt className="text-muted text-xs">{k}</dt>
                  <dd className="text-ink font-serif text-xl font-semibold tabular-nums">{v}</dd>
                </div>
              ))}
            </dl>
            <p className="text-muted mt-2 text-xs">
              {cls.n} hold-out rows, {cls.positives} spikes (base rate {formatPct(cls.base_rate)}).
              PR-AUC should be read against the base rate.
            </p>
          </div>
        )}
      </CardBody>
    </Card>
  );
}

function calibrationOption(rel: Reliability[], t: ChartTheme): EChartsOption {
  return {
    grid: { left: 56, right: 16, top: 56, bottom: 48 },
    legend: { top: 0, right: 0, textStyle: { color: t.text } },
    tooltip: {
      trigger: "item",
      formatter: (p: unknown) => {
        const d = (p as { data: [number, number, number] }).data;
        return `Predicted ${formatPct(d[0])} → observed ${formatPct(d[1])} (${d[2]} rows)`;
      },
    },
    xAxis: {
      type: "value",
      min: 0,
      max: 1,
      name: "Predicted probability",
      nameLocation: "middle",
      nameGap: 28,
      axisLabel: { color: t.muted, formatter: (v: number) => formatPct(v) },
      splitLine: { lineStyle: { color: t.grid } },
    },
    yAxis: {
      type: "value",
      min: 0,
      max: 1,
      name: "Observed frequency",
      nameTextStyle: { align: "left", color: t.muted },
      nameGap: 12,
      axisLabel: { color: t.muted, formatter: (v: number) => formatPct(v) },
      splitLine: { lineStyle: { color: t.grid } },
    },
    series: [
      {
        name: "Perfect calibration",
        type: "line",
        data: [
          [0, 0],
          [1, 1],
        ],
        showSymbol: false,
        lineStyle: { type: "dashed", color: t.muted, width: 1 },
        itemStyle: { color: t.muted },
        tooltip: { show: false },
      },
      {
        name: "Spike classifier",
        type: "line",
        data: rel.filter((r) => r.n > 0).map((r) => [r.mean_pred, r.observed, r.n]),
        symbolSize: (d: number[]) => Math.max(8, Math.min(20, Math.sqrt(d[2]))),
        lineStyle: { width: 2, color: t.series[0] },
        itemStyle: { color: t.series[0], borderColor: t.surface, borderWidth: 2 },
      },
    ],
  };
}

function overTimeOption(rows: OverTime[], models: string[], t: ChartTheme): EChartsOption {
  return {
    grid: { left: 56, right: 16, top: 56, bottom: 40 },
    legend: { top: 0, right: 0, textStyle: { color: t.text } },
    tooltip: { trigger: "axis", valueFormatter: (v) => formatNumber(v as number, 3) },
    xAxis: { type: "time", axisLabel: { color: t.muted } },
    yAxis: {
      type: "value",
      name: "MASE",
      nameTextStyle: { align: "left", color: t.muted },
      nameGap: 12,
      scale: true,
      axisLabel: { color: t.muted },
      splitLine: { lineStyle: { color: t.grid } },
    },
    series: models.map((m, i) => ({
      name: modelName(m),
      type: "line",
      data: rows
        .filter((r) => r.model === m)
        .sort((a, b) => a.origin.localeCompare(b.origin))
        .map((r) => [r.origin, r.mase]),
      lineStyle: { width: 2, color: t.series[i], type: i === 1 ? "dashed" : "solid" },
      itemStyle: { color: t.series[i] },
      symbolSize: 8,
      markLine:
        i === 0
          ? {
              silent: true,
              symbol: "none",
              data: [{ yAxis: 1 }],
              lineStyle: { color: t.muted, type: "dotted" },
              label: { formatter: "naive = 1", position: "insideEndTop", color: t.muted },
            }
          : undefined,
    })),
  };
}

function leadOption(counts: Record<string, number>, t: ChartTheme): EChartsOption {
  const keys = Object.keys(counts).sort((a, b) => Number(a) - Number(b));
  return {
    grid: { left: 56, right: 16, top: 16, bottom: 48 },
    tooltip: { trigger: "axis" },
    xAxis: {
      type: "category",
      data: keys.map((k) => (k === "0" ? "No warning" : `${k} month${k === "1" ? "" : "s"}`)),
      name: "Warning lead time",
      nameLocation: "middle",
      nameGap: 32,
      axisLabel: { color: t.muted },
    },
    yAxis: {
      type: "value",
      name: "Spike episodes",
      axisLabel: { color: t.muted },
      splitLine: { lineStyle: { color: t.grid } },
    },
    series: [
      {
        type: "bar",
        barMaxWidth: 48,
        data: keys.map((k) => ({
          value: counts[k],
          itemStyle: { color: k === "0" ? t.muted : t.series[2], borderRadius: [4, 4, 0, 0] },
        })),
      },
    ],
  };
}

function importanceOption(rows: [string, number][], t: ChartTheme): EChartsOption {
  const ordered = [...rows].reverse();
  return {
    grid: { left: 180, right: 24, top: 8, bottom: 28 },
    tooltip: { trigger: "item", valueFormatter: (v) => formatNumber(v as number, 4) },
    xAxis: {
      type: "value",
      name: "mean |SHAP|",
      nameLocation: "middle",
      nameGap: 22,
      axisLabel: { color: t.muted },
      splitLine: { lineStyle: { color: t.grid } },
    },
    yAxis: {
      type: "category",
      data: ordered.map((r) => r[0]),
      axisLabel: { color: t.text, width: 170, overflow: "truncate" },
      axisTick: { show: false },
    },
    series: [
      {
        type: "bar",
        barMaxWidth: 16,
        data: ordered.map(([, v]) => ({
          value: v,
          itemStyle: { color: t.series[0], borderRadius: [0, 4, 4, 0] },
        })),
      },
    ],
  };
}

function Charts({ m }: { m: ModelMetrics }) {
  const metrics = m.metrics as Record<string, unknown>;
  const cal = m.calibration as {
    holdout?: { reliability?: Reliability[] };
    method?: { method?: string };
  };
  const rel = cal.holdout?.reliability ?? [];
  const over = (metrics.over_time as OverTime[] | null | undefined) ?? [];
  const lead = metrics.lead_time as
    | {
        lead_counts?: Record<string, number>;
        warned_share?: number;
        median_lead_months?: number;
        episodes?: number;
      }
    | undefined;
  const point = (m.config as { point_model?: string }).point_model ?? "lightgbm";
  const [target, setTarget] = React.useState<"spike" | "price_h1" | "price_h3">("spike");
  const [level, setLevel] = React.useState<"families" | "features">("families");
  const gi =
    (m.global_importance as Record<string, { families?: Row; features?: Row }>)[target]?.[level] ??
    {};
  const giRows = Object.entries(gi)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 15)
    .map(([k, v]) => [level === "features" ? featureLabel(k) : k, v] as [string, number]);
  const overModels = [point, "seasonal_naive"].filter((x) => over.some((r) => r.model === x));
  const overRows = over.filter((r) => r.horizon === 1);

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {rel.length ? (
        <ChartCard
          title="Calibration curve"
          icon={Crosshair}
          description={`Hold-out reliability of the spike probability (${cal.method?.method ?? "calibrated"}). Points near the diagonal mean “40%” happens about 40% of the time.`}
          label={`Calibration curve with ${rel.length} bins. ${rel
            .filter((r) => r.n)
            .map((r) => `predicted ${formatPct(r.mean_pred)} observed ${formatPct(r.observed)}`)
            .slice(0, 4)
            .join("; ")}.`}
          option={(t) => calibrationOption(rel, t)}
          table={{
            columns: ["Bin", "Rows", "Mean predicted", "Observed"],
            rows: rel.map((r) => [
              `${formatPct(r.bin_lo)}–${formatPct(r.bin_hi)}`,
              r.n,
              formatPct(r.mean_pred, 1),
              formatPct(r.observed, 1),
            ]),
          }}
        />
      ) : (
        <Card>
          <EmptyState title="No calibration data for this version" />
        </Card>
      )}
      {lead?.lead_counts ? (
        <ChartCard
          title="Lead time"
          icon={Clock}
          description={`Spike episodes in the back-test by how many months ahead the model first warned (probability ≥ threshold). ${formatPct(lead.warned_share)} of ${lead.episodes} episodes were warned; median lead ${lead.median_lead_months} months.`}
          label={`Lead-time chart: ${Object.entries(lead.lead_counts)
            .map(([k, v]) => `${v} episodes at ${k} months`)
            .join(", ")}.`}
          option={(t) => leadOption(lead.lead_counts!, t)}
          height={280}
          table={{
            columns: ["Lead (months)", "Episodes"],
            rows: Object.entries(lead.lead_counts).map(([k, v]) => [
              k === "0" ? "No warning" : k,
              v,
            ]),
          }}
        />
      ) : (
        <Card>
          <EmptyState title="No lead-time data for this version" />
        </Card>
      )}
      {overRows.length ? (
        <ChartCard
          title="Back-test error over time"
          icon={TrendingDown}
          description="MASE of 1-month forecasts per rolling origin (lower is better; below 1 beats seasonal naive)."
          label={`Back-test MASE over ${new Set(overRows.map((r) => r.origin)).size} origins for ${overModels.map(modelName).join(" and ")}.`}
          option={(t) => overTimeOption(overRows, overModels, t)}
          table={{
            columns: ["Origin", "Model", "MASE", "MAE (log)", "Rows", "Hold-out"],
            rows: overRows
              .filter((r) => overModels.includes(r.model))
              .map((r) => [
                formatMonth(r.origin),
                modelName(r.model),
                formatNumber(r.mase, 3),
                formatNumber(r.mae_log, 4),
                r.n,
                r.holdout ? "yes" : "no",
              ]),
          }}
        />
      ) : (
        <Card>
          <CardHeader icon={TrendingDown} title="Back-test error over time" />
          <EmptyState title="Not stored for this version">
            This version has no per-origin errors. Run the back-test again (
            <code>make evaluate</code>) to add them.
          </EmptyState>
        </Card>
      )}
      <ChartCard
        title="Global SHAP importance"
        icon={Layers}
        description="Mean absolute SHAP value over the training data."
        label={`Global importance for ${target}: ${giRows
          .slice(0, 3)
          .map(([k]) => k)
          .join(", ")} matter most.`}
        option={(t) => importanceOption(giRows, t)}
        height={Math.max(260, giRows.length * 24 + 40)}
        action={
          <div className="hidden gap-1 xl:flex">
            <Segmented
              label="Target"
              value={target}
              onChange={setTarget}
              options={[
                { value: "spike", label: "Spike" },
                { value: "price_h1", label: "Price 1m" },
                { value: "price_h3", label: "Price 3m" },
              ]}
            />
            <Segmented
              label="Level"
              value={level}
              onChange={setLevel}
              options={[
                { value: "families", label: "Families" },
                { value: "features", label: "Features" },
              ]}
            />
          </div>
        }
        table={{
          columns: [level === "families" ? "Driver family" : "Feature", "mean |SHAP|"],
          rows: giRows.map(([k, v]) => [k, formatNumber(v, 5)]),
        }}
      />
    </div>
  );
}

function Versions() {
  const { user } = useAuth();
  const models = useModels();
  const qc = useQueryClient();
  const promote = useMutation({
    mutationFn: (version: string) =>
      unwrap(api.POST("/api/v1/models/{version}/promote", { params: { path: { version } } })),
    onSuccess: () => void qc.invalidateQueries(),
  });
  const admin = hasRole(user, "admin");
  return (
    <Card>
      <CardHeader
        title="Model versions"
        description={
          admin
            ? "Promote a version to make it serve forecasts. The change is audited."
            : "Only administrators can promote a version."
        }
      />
      <CardBody>
        {promote.isError && <ErrorState error={promote.error} />}
        <QueryState
          query={models}
          isEmpty={(d) => d.length === 0}
          empty={<EmptyState title="No model trained yet" />}
        >
          {(list) => (
            <Table caption="Model versions">
              <thead>
                <tr>
                  <Th>Version</Th>
                  <Th>Trained</Th>
                  <Th>Point model</Th>
                  <Th>MASE 1m</Th>
                  <Th>ROC-AUC</Th>
                  <Th>Status</Th>
                </tr>
              </thead>
              <tbody>
                {list.map((v) => {
                  const ho = v.holdout as { h1?: { mase?: number }; spike?: { roc_auc?: number } };
                  return (
                    <tr key={v.version}>
                      <Td>
                        <code className="font-mono text-xs">{v.version}</code>
                      </Td>
                      <Td className="text-muted">{formatDateTime(v.created_at)}</Td>
                      <Td>{v.point_model ? modelName(v.point_model) : "—"}</Td>
                      <Td className="tabular-nums">{formatNumber(ho.h1?.mase, 3)}</Td>
                      <Td className="tabular-nums">{formatNumber(ho.spike?.roc_auc, 3)}</Td>
                      <Td>
                        {v.is_active ? (
                          <Badge tone="leaf">
                            <CheckCircle2 className="size-3" aria-hidden /> Active
                          </Badge>
                        ) : admin ? (
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={promote.isPending}
                            onClick={() => {
                              if (
                                window.confirm(`Promote ${v.version}? It will serve all forecasts.`)
                              )
                                promote.mutate(v.version);
                            }}
                          >
                            Promote
                          </Button>
                        ) : (
                          <span className="text-muted">Inactive</span>
                        )}
                      </Td>
                    </tr>
                  );
                })}
              </tbody>
            </Table>
          )}
        </QueryState>
      </CardBody>
    </Card>
  );
}

export default function ModelsPage() {
  const models = useModels();
  const active = models.data?.find((m) => m.is_active) ?? models.data?.[0];
  const metrics = useModelMetrics(active?.version);
  return (
    <>
      <PageHeader
        title="Model performance"
        description="How well the active model did on data it never saw, against simple baselines."
      />
      {models.isPending ? (
        <LoadingBlock />
      ) : models.isError ? (
        <ErrorState error={models.error} onRetry={() => void models.refetch()} />
      ) : !active ? (
        <Card>
          <EmptyState title="No model trained yet" />
        </Card>
      ) : (
        <div className="space-y-6">
          <QueryState query={metrics}>
            {(m) => (
              <>
                <MetricsTable
                  metrics={m.metrics as Record<string, unknown>}
                  point={(m.config as { point_model?: string }).point_model}
                />
                <Charts m={m} />
              </>
            )}
          </QueryState>
          <DriftCard />
          <Versions />
        </div>
      )}
    </>
  );
}
