"use client";

import { AlertTriangle, FileDown, FileText } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import * as React from "react";

import { hasRole, useAuth } from "@/components/auth/auth-provider";
import { BasketCard } from "@/components/forecast/basket-card";
import { MarketsCard } from "@/components/forecast/markets-card";
import { DriversChart } from "@/components/forecast/drivers-chart";
import { ForecastChart } from "@/components/forecast/forecast-chart";
import { ForecastSummary, SpikeCard } from "@/components/forecast/forecast-summary";
import { BriefCard } from "@/components/forecast/brief-card";
import { FeedbackCard } from "@/components/forecast/feedback-card";
import { Provenance } from "@/components/forecast/provenance";
import { SeasonalContext } from "@/components/forecast/seasonal-context";
import { ShapPanel } from "@/components/forecast/shap-panel";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Segmented } from "@/components/ui/segmented";
import { EmptyState, ErrorState, LoadingBlock, QueryState } from "@/components/ui/states";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { download } from "@/lib/api/client";
import {
  useCountries,
  useDrivers,
  useExplanation,
  useForecasts,
  useIks,
  useSeries,
} from "@/lib/api/hooks";
import type { Grouped, ShapPayload } from "@/lib/api/types";
import { coverageSummary } from "@/lib/coverage";
import { formatChange, formatMonth, formatPrice } from "@/lib/format";
import { COMMODITIES, commodityLabel } from "@/lib/risk";

function CommodityView({
  iso3,
  commodity,
  country,
}: {
  iso3: string;
  commodity: string;
  country: string;
}) {
  const series = useSeries(iso3, commodity);
  const fc = useForecasts(iso3, commodity);
  const [h, setH] = React.useState<"1" | "3">("1");
  const chosen = fc.data?.forecasts.find((f) => f.horizon === Number(h));
  const expl = useExplanation(chosen?.id);

  if (series.isPending || fc.isPending) return <LoadingBlock className="bg-card rounded-xl p-6" />;
  if (series.isError || fc.isError)
    return (
      <Card>
        <ErrorState
          error={series.error ?? fc.error}
          onRetry={() => {
            void series.refetch();
            void fc.refetch();
          }}
        />
      </Card>
    );
  const s = series.data!;
  const f = fc.data!;
  const name = `${commodityLabel(commodity)} in ${country}`;
  const first = f.forecasts[0];
  const h1 = f.forecasts.find((x) => x.horizon === 1);

  return (
    <div className="space-y-6">
      <Provenance
        modelVersion={first?.model_version}
        dataAsOf={first?.data_as_of ?? f.last_month}
        isDemo={s.is_demo}
        coverage={coverageSummary(s.points)}
      />
      {first?.stale ? (
        <div
          role="note"
          className="border-amber/50 bg-amber/15 text-on-amber dark:bg-amber/10 dark:text-amber flex items-start gap-2 rounded-xl border px-4 py-3 text-sm"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          <p>
            <strong>Out of date:</strong> WFP has published no{" "}
            {commodityLabel(commodity).toLowerCase()} prices for {country} since{" "}
            {formatMonth(first.data_as_of)}. The forecast below is for{" "}
            {formatMonth(first.target_month)} and says nothing about prices today, so this series is
            left out of the dashboard, the risk rankings and alerts.
          </p>
        </div>
      ) : null}
      {f.forecasts.length === 0 ? (
        <Card>
          <EmptyState title="No forecast for this series">
            The series has prices but too little history or coverage for the model to forecast it.
          </EmptyState>
        </Card>
      ) : null}
      <div className="grid gap-6 xl:grid-cols-[1fr_340px]">
        <ForecastChart
          title={`${commodityLabel(commodity)} price and forecast`}
          points={s.points}
          forecasts={f.forecasts}
          currency={f.currency}
          unit={f.unit}
          label={`${name}: monthly price history to ${s.points.at(-1)?.month ?? "—"}, latest ${formatPrice(f.last_price, f.currency, f.unit)}${
            h1
              ? `. 1-month forecast ${formatPrice(h1.p50)} (80% interval ${formatPrice(h1.p10)} to ${formatPrice(h1.p90)}), ${formatChange(f.last_price ? h1.p50 / f.last_price - 1 : null)}.`
              : "."
          }`}
        />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-1">
          {first && <SpikeCard forecast={first} />}
          {f.forecasts.map((x) => (
            <ForecastSummary
              key={x.id}
              forecast={x}
              lastPrice={f.last_price}
              currency={f.currency}
              unit={f.unit}
            />
          ))}
        </div>
      </div>
      {f.forecasts.length > 0 && (
        <div className="space-y-3">
          <Segmented
            label="Explain the forecast for"
            value={h}
            onChange={setH}
            options={f.forecasts.map((x) => ({
              value: String(x.horizon) as "1" | "3",
              label: `${x.horizon}-month forecast`,
            }))}
          />
          <QueryState query={expl}>
            {(e) => (
              <ShapPanel
                shap={e.shap as unknown as ShapPayload}
                grouped={e.grouped as unknown as Grouped}
                narrative={e.narrative}
                context={`${name}, ${h}-month forecast`}
              />
            )}
          </QueryState>
        </div>
      )}
      <FeedbackCard key={`${iso3}-${commodity}`} forecasts={f.forecasts} context={name} />
    </div>
  );
}

export default function CountryPage() {
  const { iso3: raw } = useParams<{ iso3: string }>();
  const iso3 = raw.toUpperCase();
  const params = useSearchParams();
  const router = useRouter();
  const { user } = useAuth();
  const countries = useCountries(false);
  const drivers = useDrivers(iso3, 120);
  const iks = useIks(iso3);
  const [section, setSection] = React.useState("forecast");
  const [busy, setBusy] = React.useState<string | null>(null);
  const [dlError, setDlError] = React.useState<string | null>(null);

  const country = countries.data?.find((c) => c.iso3 === iso3);
  const available = COMMODITIES.filter((c) => country?.coverage.some((v) => v.commodity === c));
  const requested = params.get("commodity") ?? "";
  const commodity = available.includes(requested as (typeof COMMODITIES)[number])
    ? requested
    : available[0];

  async function get(kind: "pdf" | "csv") {
    setBusy(kind);
    setDlError(null);
    try {
      if (kind === "pdf")
        await download(
          `/api/v1/reports/${iso3}.pdf?commodity=${commodity}`,
          `foodguard-${iso3}-${commodity}.pdf`,
        );
      else
        await download(
          `/api/v1/export/forecasts.csv?iso3=${iso3}&commodity=${commodity}`,
          `foodguard-${iso3}-${commodity}.csv`,
        );
    } catch (e) {
      setDlError(e instanceof Error ? e.message : "Download failed");
    } finally {
      setBusy(null);
    }
  }

  if (countries.isPending) return <LoadingBlock />;
  if (countries.isError)
    return <ErrorState error={countries.error} onRetry={() => void countries.refetch()} />;
  if (!country)
    return (
      <Card>
        <EmptyState title={`No country with code ${iso3}`}>
          <Link className="underline" href="/dashboard">
            Back to the dashboard
          </Link>
        </EmptyState>
      </Card>
    );

  return (
    <>
      <PageHeader
        eyebrow={
          <Link href="/dashboard" className="hover:underline">
            ← Global overview
          </Link>
        }
        title={country.name}
        description={`${country.region} · ${available.length} commodit${available.length === 1 ? "y" : "ies"} with prices`}
        actions={
          commodity && (
            <>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => get("pdf")}
                disabled={busy !== null}
              >
                <FileText /> {busy === "pdf" ? "Preparing…" : "Country brief (PDF)"}
              </Button>
              {hasRole(user, "analyst") && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => get("csv")}
                  disabled={busy !== null}
                >
                  <FileDown /> {busy === "csv" ? "Preparing…" : "Forecasts (CSV)"}
                </Button>
              )}
            </>
          )
        }
      />
      {dlError && (
        <p
          role="alert"
          className="bg-crimson/10 text-crimson mb-4 rounded-lg px-3 py-2 text-sm dark:text-[#f08a80]"
        >
          {dlError}
        </p>
      )}
      {available.length === 0 ? (
        <Card>
          <EmptyState title="No price data for this country" />
        </Card>
      ) : (
        <Tabs
          value={commodity}
          onValueChange={(c) =>
            router.replace(`/country/${iso3}?commodity=${c}`, { scroll: false })
          }
        >
          <TabsList aria-label="Commodity">
            {available.map((c) => (
              <TabsTrigger key={c} value={c}>
                {commodityLabel(c)}
              </TabsTrigger>
            ))}
          </TabsList>
          {available.map((c) => (
            <TabsContent key={c} value={c}>
              <Tabs value={section} onValueChange={setSection}>
                <TabsList aria-label="Section" className="mb-2">
                  <TabsTrigger value="forecast">Forecast &amp; why</TabsTrigger>
                  <TabsTrigger value="markets">Markets</TabsTrigger>
                  <TabsTrigger value="drivers">Drivers</TabsTrigger>
                  <TabsTrigger value="season">Seasonal context</TabsTrigger>
                  <TabsTrigger value="basket">Food basket</TabsTrigger>
                  <TabsTrigger value="brief">Text brief</TabsTrigger>
                </TabsList>
                <TabsContent value="forecast">
                  <CommodityView iso3={iso3} commodity={c} country={country.name} />
                </TabsContent>
                <TabsContent value="markets">
                  <MarketsCard iso3={iso3} commodity={c} />
                </TabsContent>
                <TabsContent value="drivers">
                  <QueryState query={drivers} isEmpty={(d) => d.points.length === 0}>
                    {(d) => <DriversChart drivers={d} />}
                  </QueryState>
                </TabsContent>
                <TabsContent value="basket">
                  <BasketCard iso3={iso3} commodities={available} />
                </TabsContent>
                <TabsContent value="brief">
                  <BriefCard iso3={iso3} />
                </TabsContent>
                <TabsContent value="season">
                  <QueryState query={iks}>
                    {(d) => <SeasonalContext iks={d} currentMonth={new Date().getUTCMonth() + 1} />}
                  </QueryState>
                </TabsContent>
              </Tabs>
            </TabsContent>
          ))}
        </Tabs>
      )}
    </>
  );
}
