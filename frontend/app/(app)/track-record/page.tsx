"use client";

import { CheckCircle2, ClipboardCheck, Hourglass, Scale, XCircle } from "lucide-react";
import * as React from "react";

import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Select } from "@/components/ui/form";
import { EmptyState, ErrorState, LoadingBlock } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { useCountries, useTrackRecord } from "@/lib/api/hooks";
import type { TrackRecord } from "@/lib/api/types";
import { formatDateTime, formatMonth, formatNumber, formatPct } from "@/lib/format";
import { commodityLabel, COMMODITIES } from "@/lib/risk";

function Stat({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="border-line rounded-lg border p-4">
      <dt className="text-muted text-xs">{label}</dt>
      <dd className="text-ink font-serif text-2xl font-semibold tabular-nums">{value}</dd>
      {note && <dd className="text-muted mt-1 text-xs">{note}</dd>}
    </div>
  );
}

function Status({ data }: { data: TrackRecord }) {
  return (
    <Card>
      <CardHeader
        icon={ClipboardCheck}
        title="Live record"
        description="Every forecast is archived when it is published and never changed afterwards. It is scored once the price for its target month comes in."
      />
      <CardBody>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label="Forecasts published" value={String(data.forecasts)} />
          <Stat
            label="Scored"
            value={String(data.matured)}
            note="Target month has an observed price"
          />
          <Stat
            label="Waiting for data"
            value={String(data.pending)}
            note={
              data.next_maturity
                ? `Next due with ${formatMonth(data.next_maturity)} prices`
                : undefined
            }
          />
          <Stat
            label="Not scorable"
            value={String(data.unscored)}
            note="No price for the target month, or the series stopped reporting"
          />
        </dl>
        {data.first_published && (
          <p className="text-muted mt-3 text-xs">
            Archive started {formatDateTime(data.first_published)}.
          </p>
        )}
        {data.matured === 0 && (
          <div className="bg-navy/5 text-ink mt-4 flex gap-3 rounded-lg p-4 text-sm">
            <Hourglass className="text-muted mt-0.5 size-4 shrink-0" aria-hidden />
            <p>
              No forecast has been scored yet, so there is no live accuracy to report.
              {data.is_demo
                ? " Demo Mode data is synthetic and never refreshed, so its forecasts never mature: the live record fills only with real data."
                : data.next_maturity
                  ? ` The first results come with the ${formatMonth(data.next_maturity)} prices.`
                  : ""}{" "}
              Until then, the back-test figures below are the only evidence of accuracy.
            </p>
          </div>
        )}
      </CardBody>
    </Card>
  );
}

function Comparison({ data }: { data: TrackRecord }) {
  const s = data.spike;
  return (
    <Card>
      <CardHeader
        icon={Scale}
        title="Live versus back-test"
        description="The same measures on published forecasts (live) and on the back-test hold-out (pseudo-out-of-sample: past data the model never saw). Live figures on few forecasts are noisy."
      />
      <CardBody>
        <Table caption="Live record against the back-test hold-out">
          <thead>
            <tr>
              <Th>Measure</Th>
              <Th>Horizon</Th>
              <Th>Live</Th>
              <Th>Back-test</Th>
              <Th>Scored live</Th>
            </tr>
          </thead>
          <tbody>
            {data.horizons.map((h) => (
              <React.Fragment key={h.horizon}>
                <tr>
                  <Td>Inside the 80% interval (target 80%)</Td>
                  <Td>{h.horizon} month</Td>
                  <Td className="tabular-nums">{formatPct(h.coverage_80)}</Td>
                  <Td className="text-muted tabular-nums">{formatPct(h.backtest_coverage_80)}</Td>
                  <Td className="tabular-nums">{h.matured}</Td>
                </tr>
                <tr>
                  <Td>Mean absolute error of the median</Td>
                  <Td>{h.horizon} month</Td>
                  <Td className="tabular-nums">{formatPct(h.mape, 1)}</Td>
                  <Td className="text-muted tabular-nums">{formatPct(h.backtest_mape, 1)}</Td>
                  <Td className="tabular-nums">{h.matured}</Td>
                </tr>
                <tr>
                  <Td>Closer than “price stays the same”</Td>
                  <Td>{h.horizon} month</Td>
                  <Td className="tabular-nums">{formatPct(h.beat_no_change)}</Td>
                  <Td className="text-muted">—</Td>
                  <Td className="tabular-nums">{h.matured}</Td>
                </tr>
              </React.Fragment>
            ))}
            <tr>
              <Td>Spike risk: Brier score (lower is better)</Td>
              <Td>3-month window</Td>
              <Td className="tabular-nums">{formatNumber(s.brier, 3)}</Td>
              <Td className="text-muted tabular-nums">{formatNumber(s.backtest_brier, 3)}</Td>
              <Td className="tabular-nums">{s.scored}</Td>
            </tr>
          </tbody>
        </Table>
        <p className="text-muted mt-3 text-sm">
          {s.scored === 0
            ? "No spike warning can be checked yet: that needs ALPS values for all three months after a forecast."
            : `Warnings (spike probability ≥ ${formatPct(data.threshold)}): ${s.warnings_followed_by_spike} of ${s.warnings} were followed by a spike. Spikes: ${s.spikes_warned} of ${s.spikes} had been warned.`}
        </p>
      </CardBody>
    </Card>
  );
}

function Items({ data }: { data: TrackRecord }) {
  return (
    <Card>
      <CardHeader
        title="Scored forecasts"
        description={`Latest target month first${data.items.length < data.matured ? ` (the latest ${data.items.length} of ${data.matured})` : ""}. Prices in the currency the model forecasts in.`}
      />
      <CardBody>
        {data.items.length === 0 ? (
          <EmptyState title="Nothing scored yet" />
        ) : (
          <div className="max-h-[32rem] overflow-auto">
            <Table caption="Published forecasts and the realised price">
              <thead className="bg-card sticky top-0">
                <tr>
                  <Th>Country</Th>
                  <Th>Commodity</Th>
                  <Th>Target</Th>
                  <Th>Horizon</Th>
                  <Th>Forecast (80% interval)</Th>
                  <Th>Realised</Th>
                  <Th>Error</Th>
                  <Th>Result</Th>
                  <Th>Model</Th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((i) => (
                  <tr
                    key={`${i.model_version}-${i.iso3}-${i.commodity}-${i.origin_month}-${i.horizon}`}
                  >
                    <Td>{i.country}</Td>
                    <Td>{commodityLabel(i.commodity)}</Td>
                    <Td className="text-muted">{formatMonth(i.target_month)}</Td>
                    <Td className="tabular-nums">{i.horizon} m</Td>
                    <Td className="tabular-nums">
                      {formatNumber(i.p50)}{" "}
                      <span className="text-muted">
                        ({formatNumber(i.p10)}–{formatNumber(i.p90)})
                      </span>
                      {i.price_basis === "usd" && <span className="text-muted"> US$</span>}
                    </Td>
                    <Td className="tabular-nums">{formatNumber(i.realised)}</Td>
                    <Td className="tabular-nums">{formatPct(i.abs_pct_error, 1)}</Td>
                    <Td>
                      {i.inside ? (
                        <Badge tone="leaf">
                          <CheckCircle2 className="size-3" aria-hidden /> In interval
                        </Badge>
                      ) : (
                        <Badge tone="outline">
                          <XCircle className="size-3" aria-hidden /> Outside
                        </Badge>
                      )}
                    </Td>
                    <Td>
                      <code className="font-mono text-xs">{i.model_version}</code>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        )}
      </CardBody>
    </Card>
  );
}

export default function TrackRecordPage() {
  const [iso3, setIso3] = React.useState("");
  const [commodity, setCommodity] = React.useState("");
  const countries = useCountries();
  const record = useTrackRecord({ iso3, commodity });

  return (
    <>
      <PageHeader
        eyebrow="Published forecasts"
        title="Track record"
        description="Every forecast FoodGuard has published, checked against the price that came in."
        actions={
          <>
            <Field label="Country" htmlFor="tr-country">
              <Select id="tr-country" value={iso3} onChange={(e) => setIso3(e.target.value)}>
                <option value="">All countries</option>
                {(countries.data ?? []).map((c) => (
                  <option key={c.iso3} value={c.iso3}>
                    {c.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Commodity" htmlFor="tr-commodity">
              <Select
                id="tr-commodity"
                value={commodity}
                onChange={(e) => setCommodity(e.target.value)}
              >
                <option value="">All commodities</option>
                {COMMODITIES.map((c) => (
                  <option key={c} value={c}>
                    {commodityLabel(c)}
                  </option>
                ))}
              </Select>
            </Field>
          </>
        }
      />
      {record.isPending ? (
        <LoadingBlock />
      ) : record.isError ? (
        <ErrorState error={record.error} onRetry={() => void record.refetch()} />
      ) : record.data.forecasts === 0 ? (
        <Card>
          <EmptyState title="No forecast published yet">
            The record starts with the first published forecasts.
          </EmptyState>
        </Card>
      ) : (
        <div className="space-y-6">
          <Status data={record.data} />
          <Comparison data={record.data} />
          <Items data={record.data} />
        </div>
      )}
    </>
  );
}
