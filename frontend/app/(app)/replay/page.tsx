"use client";

import { AlertTriangle, CheckCircle2, History, LineChart, XCircle } from "lucide-react";
import * as React from "react";

import { ChartCard } from "@/components/charts/chart-card";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Select } from "@/components/ui/form";
import { EmptyState, ErrorState, LoadingBlock, QueryState } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { useReplay, useReplays } from "@/lib/api/hooks";
import type { ReplayEpisode, Replays } from "@/lib/api/types";
import { formatDateTime, formatMonth, formatNumber, formatPct } from "@/lib/format";
import { bandTone, leadLabel, replayChartOption, trimPath } from "@/lib/replay";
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

function Headline({ data }: { data: Replays }) {
  const ahead3 = data.lead_counts["3"] ?? 0;
  return (
    <Card>
      <CardHeader
        icon={History}
        title="Would FoodGuard have warned?"
        description={
          <>
            Every past price-spike episode in the back-test (the ALPS band reaching Alert or Crisis
            after a calmer month), replayed with the spike probabilities the model gave{" "}
            <em>before</em> it, using only data available at the time. A warning means a probability
            of at least {formatPct(data.threshold)} one to three months ahead.
          </>
        }
      />
      <CardBody>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label="Spike episodes" value={String(data.episodes)} />
          <Stat
            label="Warned in advance"
            value={formatPct(data.warned_share)}
            note={`${data.warned} of ${data.episodes} episodes`}
          />
          <Stat
            label="Warned 3 months ahead"
            value={String(ahead3)}
            note="The earliest lead the replay checks"
          />
          <Stat
            label="Missed"
            value={String(data.lead_counts["0"] ?? data.episodes - data.warned)}
            note="No warning in the 3 months before onset"
          />
        </dl>
        <p className="text-muted mt-3 text-xs">
          Back-test replay (pseudo-out-of-sample): each probability comes from a model trained only
          on data before that month. This is not a record of warnings that were actually issued.
          {data.evaluated_at && <> Evaluated {formatDateTime(data.evaluated_at)}.</>}
          {data.data_hash && (
            <>
              {" "}
              Data hash <code className="font-mono">{data.data_hash.slice(0, 12)}</code>.
            </>
          )}
        </p>
      </CardBody>
    </Card>
  );
}

function Shocks({ data }: { data: Replays }) {
  return (
    <Card>
      <CardHeader
        icon={AlertTriangle}
        iconTone="amber"
        title="Known shocks"
        description="Episodes that began during a well-documented market shock, for context."
      />
      <CardBody>
        {data.is_demo ? (
          <EmptyState title="Not matched in Demo Mode">
            Demo Mode prices are synthetic, so they are not matched against real historical shocks.
          </EmptyState>
        ) : data.shocks.length === 0 ? (
          <EmptyState title="No episode overlaps a listed shock" />
        ) : (
          <Table caption="Known shocks and the episodes that overlap them">
            <thead>
              <tr>
                <Th>Shock</Th>
                <Th>Began</Th>
                <Th>Episodes</Th>
                <Th>Warned</Th>
              </tr>
            </thead>
            <tbody>
              {data.shocks.map((s) => (
                <tr key={s.key}>
                  <Td>{s.title}</Td>
                  <Td className="text-muted">{formatMonth(s.start)}</Td>
                  <Td className="tabular-nums">{s.episodes}</Td>
                  <Td className="tabular-nums">
                    {s.warned} of {s.episodes}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </CardBody>
    </Card>
  );
}

function Episodes({
  items,
  selected,
  onSelect,
}: {
  items: ReplayEpisode[];
  selected: number | undefined;
  onSelect: (id: number) => void;
}) {
  const [iso3, setIso3] = React.useState("");
  const [commodity, setCommodity] = React.useState("");
  const [outcome, setOutcome] = React.useState("");
  const countries = React.useMemo(
    () =>
      [...new Map(items.map((e) => [e.iso3, e.country])).entries()].sort((a, b) =>
        a[1].localeCompare(b[1]),
      ),
    [items],
  );
  const rows = items.filter(
    (e) =>
      (!iso3 || e.iso3 === iso3) &&
      (!commodity || e.commodity === commodity) &&
      (!outcome || (outcome === "warned") === e.warned),
  );
  const warned = rows.filter((e) => e.warned).length;

  return (
    <Card>
      <CardHeader
        title="Episodes"
        description={`${rows.length} shown, ${warned} warned in advance. Newest first.`}
      />
      <CardBody>
        <div className="mb-4 flex flex-wrap gap-3">
          <Field label="Country" htmlFor="rp-country">
            <Select id="rp-country" value={iso3} onChange={(e) => setIso3(e.target.value)}>
              <option value="">All countries</option>
              {countries.map(([code, name]) => (
                <option key={code} value={code}>
                  {name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Commodity" htmlFor="rp-commodity">
            <Select
              id="rp-commodity"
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
          <Field label="Outcome" htmlFor="rp-outcome">
            <Select id="rp-outcome" value={outcome} onChange={(e) => setOutcome(e.target.value)}>
              <option value="">Warned or missed</option>
              <option value="warned">Warned</option>
              <option value="missed">Missed</option>
            </Select>
          </Field>
        </div>
        {rows.length === 0 ? (
          <EmptyState title="No episode matches these filters" />
        ) : (
          <div className="max-h-[28rem] overflow-auto">
            <Table caption="Spike episodes in the back-test">
              <thead className="bg-card sticky top-0">
                <tr>
                  <Th>Country</Th>
                  <Th>Commodity</Th>
                  <Th>Onset</Th>
                  <Th>Months</Th>
                  <Th>Peak</Th>
                  <Th>Warning</Th>
                  <Th>Highest prob. before</Th>
                  <Th>
                    <span className="sr-only">Replay</span>
                  </Th>
                </tr>
              </thead>
              <tbody>
                {rows.map((e) => (
                  <tr
                    key={e.id}
                    aria-selected={e.id === selected}
                    className="aria-selected:bg-navy/5"
                  >
                    <Td>{e.country}</Td>
                    <Td>{commodityLabel(e.commodity)}</Td>
                    <Td className="text-muted">{formatMonth(e.onset_month)}</Td>
                    <Td className="tabular-nums">{e.duration_months}</Td>
                    <Td>
                      <Badge tone={bandTone(e.peak_band)}>{e.peak_band}</Badge>
                    </Td>
                    <Td>
                      {e.warned ? (
                        <span className="text-leaf-dark inline-flex items-center gap-1 dark:text-[#6fd08b]">
                          <CheckCircle2 className="size-4" aria-hidden /> {leadLabel(e.lead_months)}
                        </span>
                      ) : (
                        <span className="text-muted inline-flex items-center gap-1">
                          <XCircle className="size-4" aria-hidden /> Missed
                        </span>
                      )}
                    </Td>
                    <Td className="tabular-nums">{formatPct(e.max_prob_before)}</Td>
                    <Td>
                      <Button
                        size="sm"
                        variant={e.id === selected ? "secondary" : "ghost"}
                        aria-pressed={e.id === selected}
                        aria-label={`Replay ${e.country} ${commodityLabel(e.commodity)} from ${formatMonth(e.onset_month)}`}
                        onClick={() => onSelect(e.id)}
                      >
                        Replay
                      </Button>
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

function Detail({ id, threshold }: { id: number; threshold: number }) {
  const q = useReplay(id);
  return (
    <QueryState query={q}>
      {(ep) => {
        const title = `${ep.country} · ${commodityLabel(ep.commodity)} · ${formatMonth(ep.onset_month)}`;
        const verdict = ep.warned
          ? `Warned ${leadLabel(ep.lead_months)}`
          : `Missed: the highest probability in the 3 months before was ${formatPct(ep.max_prob_before)}`;
        return (
          <ChartCard
            title={title}
            icon={LineChart}
            description={
              <>
                {verdict}. The shaded months are the episode ({ep.duration_months} month
                {ep.duration_months === 1 ? "" : "s"}, peak {ep.peak_band}).
                {ep.shocks.length > 0 && (
                  <> Overlaps: {ep.shocks.map((s) => s.title).join("; ")}.</>
                )}
              </>
            }
            label={`Replay of ${title}. ${verdict}. Spike probability by month: ${trimPath(ep)
              .filter((p) => p.prob !== null)
              .map((p) => `${formatMonth(p.month)} ${formatPct(p.prob)}`)
              .join(", ")}.`}
            option={(t) => replayChartOption(ep, threshold, t)}
            height={420}
            table={{
              columns: ["Month", "Months from onset", "Price", "Spike probability", "Band"],
              rows: trimPath(ep).map((p) => [
                formatMonth(p.month),
                p.offset,
                p.price === null ? null : formatNumber(p.price, 2),
                p.prob === null ? null : formatPct(p.prob, 1),
                p.band,
              ]),
            }}
            footer={
              <>
                Prices in {[ep.currency, ep.unit].filter(Boolean).join(" per ")}. Probabilities are
                back-test (pseudo-out-of-sample) estimates for a spike within 3 months.
              </>
            }
          />
        );
      }}
    </QueryState>
  );
}

export default function ReplayPage() {
  const replays = useReplays({});
  const [selected, setSelected] = React.useState<number>();
  const first = replays.data?.items[0]?.id;
  const current = selected ?? first;

  return (
    <>
      <PageHeader
        eyebrow="Back-test"
        title="Crisis replay"
        description="Go back to past price spikes and see what the model would have said beforehand."
      />
      {replays.isPending ? (
        <LoadingBlock />
      ) : replays.isError ? (
        <ErrorState error={replays.error} onRetry={() => void replays.refetch()} />
      ) : replays.data.episodes === 0 ? (
        <Card>
          <EmptyState title="No replay yet">
            The replay comes from the back-test. On a new install it runs in the background for a
            few minutes (the Models page shows progress); you can also run{" "}
            <code>make evaluate</code>.
          </EmptyState>
        </Card>
      ) : (
        <div className="space-y-6">
          <Headline data={replays.data} />
          {current !== undefined && <Detail id={current} threshold={replays.data.threshold} />}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <div className="min-w-0 xl:col-span-2">
              <Episodes items={replays.data.items} selected={current} onSelect={setSelected} />
            </div>
            <Shocks data={replays.data} />
          </div>
        </div>
      )}
    </>
  );
}
