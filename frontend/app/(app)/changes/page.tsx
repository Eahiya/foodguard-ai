"use client";

import { ArrowDownRight, ArrowUpRight, Globe2, History, TrendingUp } from "lucide-react";
import Link from "next/link";

import { PageHeader } from "@/components/layout/page-header";
import { RiskBadge } from "@/components/risk-badge";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingBlock } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { useChanges } from "@/lib/api/hooks";
import type { Changes } from "@/lib/api/types";
import { DRIVER_LABELS } from "@/lib/features";
import {
  formatChange,
  formatMonth,
  formatNumber,
  formatPct,
  formatPp,
  formatPrice,
} from "@/lib/format";
import { commodityLabel } from "@/lib/risk";

const TOP = 6;

function Change({ pct }: { pct: number | null | undefined }) {
  if (pct == null) return <span className="text-muted">—</span>;
  const Icon = pct > 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <span className="inline-flex items-center gap-0.5 font-medium tabular-nums">
      {pct !== 0 && <Icon className="size-3.5" aria-hidden />}
      {formatChange(pct / 100)}
    </span>
  );
}

function SeriesLink({
  iso3,
  country,
  commodity,
}: {
  iso3: string;
  country: string;
  commodity: string;
}) {
  return (
    <Link
      href={`/country/${iso3}?commodity=${commodity}`}
      className="text-navy font-medium underline-offset-2 hover:underline dark:text-[#8fbaf0]"
    >
      {commodityLabel(commodity)} in {country}
    </Link>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="border-line rounded-lg border p-4">
      <dt className="text-muted text-xs">{label}</dt>
      <dd className="text-ink font-serif text-2xl font-semibold tabular-nums">{value}</dd>
    </div>
  );
}

function ForecastChanges({ data }: { data: Changes }) {
  const up = data.forecast_changes.filter((c) => c.direction === "up");
  const down = data.forecast_changes.filter((c) => c.direction === "down");
  return (
    <Card>
      <CardHeader
        icon={History}
        title="Risk since the last update"
        description="Each current 1-month forecast next to the one published before it for the same series. A change means a new risk band, or a spike probability at least 10 points higher or lower."
      />
      <CardBody>
        {data.previous_model == null ? (
          <EmptyState title="Nothing to compare with yet" icon={History}>
            This is the first published update with this data. From the next monthly update, the
            countries whose risk went up or down will be listed here.
          </EmptyState>
        ) : (
          <>
            <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Stat label="Risk went up" value={up.length} />
              <Stat label="Risk went down" value={down.length} />
              <Stat label="About the same" value={data.unchanged} />
              <Stat label="New series" value={data.new_series} />
            </dl>
            {data.forecast_changes.length > 0 && (
              <div className="mt-4 overflow-x-auto">
                <Table>
                  <thead>
                    <tr>
                      <Th>Series</Th>
                      <Th>Before</Th>
                      <Th>Now</Th>
                      <Th className="text-right">Spike probability</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.forecast_changes.map((c) => (
                      <tr key={`${c.iso3}-${c.commodity}`}>
                        <Td>
                          <SeriesLink {...c} />
                          <span className="text-muted ml-2 text-xs">
                            {c.direction === "up" ? "Risk up" : "Risk down"}
                          </span>
                        </Td>
                        <Td>
                          <RiskBadge band={c.before_band} />{" "}
                          <span className="text-muted text-xs">
                            {formatPct(c.before_spike)} · {formatMonth(c.before_origin)}
                          </span>
                        </Td>
                        <Td>
                          <RiskBadge band={c.after_band} />{" "}
                          <span className="text-muted text-xs">
                            {formatPct(c.after_spike)} · {formatMonth(c.after_origin)}
                          </span>
                        </Td>
                        <Td className="text-right tabular-nums">
                          {formatPp(c.after_spike - c.before_spike)}
                        </Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              </div>
            )}
            <p className="text-muted mt-3 text-xs">Compared with model {data.previous_model}.</p>
          </>
        )}
      </CardBody>
    </Card>
  );
}

function MovesTable({ title, moves }: { title: string; moves: Changes["price_moves"] }) {
  return (
    <div className="min-w-0">
      <h3 className="text-ink mb-2 text-sm font-semibold">{title}</h3>
      {moves.length === 0 ? (
        <p className="text-muted text-sm">None this month.</p>
      ) : (
        <div className="overflow-x-auto">
          <Table>
            <thead>
              <tr>
                <Th>Series</Th>
                <Th>Price</Th>
                <Th className="text-right">Change</Th>
                <Th>Risk now</Th>
              </tr>
            </thead>
            <tbody>
              {moves.map((m) => (
                <tr key={`${m.iso3}-${m.commodity}`}>
                  <Td>
                    <SeriesLink {...m} />
                    <div className="text-muted text-xs">{formatMonth(m.month)}</div>
                  </Td>
                  <Td className="text-sm whitespace-nowrap tabular-nums">
                    {formatPrice(m.price, m.currency, m.unit)}
                    <div className="text-muted text-xs">
                      from {formatPrice(m.previous_price, m.currency, m.unit)}
                    </div>
                  </Td>
                  <Td className="text-right">
                    <Change pct={m.change_pct} />
                  </Td>
                  <Td>
                    <RiskBadge band={m.band} />
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
      )}
    </div>
  );
}

function PriceMoves({ data }: { data: Changes }) {
  const rising = data.price_moves.filter((m) => m.change_pct > 0).slice(0, TOP);
  const falling = data.price_moves.filter((m) => m.change_pct < 0).slice(0, TOP);
  return (
    <Card>
      <CardHeader
        icon={TrendingUp}
        title="Biggest price moves"
        description="Each series' latest month against the month before, in local currency. Only observed prices count: months filled in for gaps are left out."
      />
      <CardBody>
        {data.price_moves.length === 0 ? (
          <EmptyState title="No price moves to show">
            No current series has observed prices for two months in a row.
          </EmptyState>
        ) : (
          <div className="grid gap-6 xl:grid-cols-2">
            <MovesTable title="Rising" moves={rising} />
            <MovesTable title="Falling" moves={falling} />
          </div>
        )}
      </CardBody>
    </Card>
  );
}

function WorldMarkets({ data }: { data: Changes }) {
  return (
    <Card>
      <CardHeader
        icon={Globe2}
        title="World markets"
        description="Global prices the model uses as drivers, latest month against the month before."
      />
      <CardBody>
        {data.drivers.length === 0 ? (
          <EmptyState title="No world market data" />
        ) : (
          <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {data.drivers.map((d) => {
              const info = DRIVER_LABELS[d.key] ?? { label: d.key, unit: "" };
              return (
                <div key={d.key} className="border-line rounded-lg border p-4">
                  <dt className="text-muted text-xs">{info.label}</dt>
                  <dd className="text-ink mt-1 text-lg font-semibold tabular-nums">
                    {formatNumber(d.value, 1)}
                    {info.unit && <span className="text-muted ml-1 text-xs">{info.unit}</span>}
                  </dd>
                  <dd className="text-muted mt-1 flex items-center justify-between text-xs">
                    <span>{formatMonth(d.month)}</span>
                    <span className="text-ink">
                      <Change pct={d.change_pct} />
                    </span>
                  </dd>
                </div>
              );
            })}
          </dl>
        )}
      </CardBody>
    </Card>
  );
}

export default function ChangesPage() {
  const changes = useChanges();
  const data = changes.data;
  return (
    <>
      <PageHeader
        eyebrow="Monthly update"
        title="What changed"
        description={
          data?.model_version
            ? `Model ${data.model_version} · data to ${formatMonth(data.data_as_of)}`
            : "Risk, prices and world markets since the last update."
        }
      />
      {changes.isPending ? (
        <LoadingBlock />
      ) : changes.isError ? (
        <ErrorState error={changes.error} onRetry={() => void changes.refetch()} />
      ) : !data?.model_version ? (
        <EmptyState title="No forecasts published yet" />
      ) : (
        <div className="space-y-6">
          <ForecastChanges data={data} />
          <PriceMoves data={data} />
          <WorldMarkets data={data} />
        </div>
      )}
    </>
  );
}
