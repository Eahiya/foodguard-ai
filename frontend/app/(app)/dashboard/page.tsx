"use client";

import * as React from "react";

import { hasRole, useAuth } from "@/components/auth/auth-provider";
import { AlertsFeed } from "@/components/dashboard/alerts-feed";
import { ExposureCard } from "@/components/dashboard/exposure-card";
import { Kpis } from "@/components/dashboard/kpis";
import { MapCard } from "@/components/dashboard/map-card";
import { TopRiskTable } from "@/components/dashboard/top-risk-table";
import { Provenance } from "@/components/forecast/provenance";
import { PageHeader } from "@/components/layout/page-header";
import { Card } from "@/components/ui/card";
import { Label, Select } from "@/components/ui/form";
import { Segmented } from "@/components/ui/segmented";
import { EmptyState, LoadingBlock, QueryState } from "@/components/ui/states";
import { useAlerts, useOverview } from "@/lib/api/hooks";
import { formatMonth, monthParam } from "@/lib/format";
import { COMMODITIES, commodityLabel } from "@/lib/risk";

export default function DashboardPage() {
  const { user } = useAuth();
  const [commodity, setCommodity] = React.useState<string>("rice");
  const [horizon, setHorizon] = React.useState<"1" | "3">("1");
  const [month, setMonth] = React.useState<string | undefined>();
  const overview = useOverview(commodity, Number(horizon), month);
  const analyst = hasRole(user, "analyst");
  const unread = useAlerts(true, 1, 0, analyst).data?.unread ?? null;
  const months = overview.data?.available_months ?? [];

  return (
    <>
      <PageHeader
        title="Global overview"
        description="Where staple food prices are most likely to spike next, and why."
        actions={
          overview.data && (
            <Provenance
              modelVersion={overview.data.model_version}
              dataAsOf={newest(overview.data.items.map((i) => i.data_as_of)) ?? overview.data.month}
              isDemo={overview.data.is_demo}
            />
          )
        }
      />
      <div className="mb-6 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <Segmented
          label="Commodity"
          value={commodity}
          onChange={(c) => {
            setCommodity(c);
          }}
          options={COMMODITIES.map((c) => ({ value: c, label: commodityLabel(c) }))}
        />
        <div className="flex flex-wrap items-center gap-3">
          <Segmented
            label="Projected ALPS band horizon"
            value={horizon}
            onChange={setHorizon}
            options={[
              { value: "1", label: "1 month" },
              { value: "3", label: "3 months" },
            ]}
          />
          <div className="flex items-center gap-2">
            <Label htmlFor="month">Forecast month</Label>
            <Select
              id="month"
              value={month ?? ""}
              onChange={(e) => setMonth(e.target.value || undefined)}
              disabled={months.length === 0}
            >
              <option value="">Latest</option>
              {[...months].reverse().map((m) => (
                <option key={m} value={monthParam(m)}>
                  {formatMonth(m)}
                </option>
              ))}
            </Select>
          </div>
        </div>
      </div>

      <QueryState
        query={overview}
        loading={<LoadingBlock className="bg-card rounded-xl p-6" label="Loading the overview" />}
        isEmpty={(d) => d.items.length === 0}
        empty={
          <Card>
            <EmptyState title={`No ${commodityLabel(commodity).toLowerCase()} forecasts yet`}>
              No model has published forecasts for this commodity and month. In Docker the first
              start publishes Demo Mode forecasts automatically.
            </EmptyState>
          </Card>
        }
      >
        {(d) => (
          <div className="space-y-6">
            <Kpis overview={d} unread={analyst ? unread : null} />
            <MapCard overview={d} />
            <ExposureCard horizon={Number(horizon)} />
            <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]">
              <TopRiskTable horizon={Number(horizon)} month={month} />
              <AlertsFeed enabled={analyst} />
            </div>
          </div>
        )}
      </QueryState>
    </>
  );
}

/** The newest of a list of ISO dates (they sort as text). */
function newest(dates: string[]): string | undefined {
  return dates.length ? dates.reduce((a, b) => (b > a ? b : a)) : undefined;
}
