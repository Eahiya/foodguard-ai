"use client";

import { useQueries } from "@tanstack/react-query";
import { ListOrdered } from "lucide-react";
import Link from "next/link";

import { RiskBadge, SpikeChip } from "@/components/risk-badge";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingBlock } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { api, unwrap } from "@/lib/api/client";
import { formatMonth } from "@/lib/format";
import { COMMODITIES, commodityLabel } from "@/lib/risk";

/** The ten riskiest country × commodity pairs across all four commodities. */
export function TopRiskTable({ horizon, month }: { horizon: number; month?: string }) {
  const results = useQueries({
    queries: COMMODITIES.map((c) => ({
      queryKey: ["overview", c, horizon, month ?? null],
      queryFn: () =>
        unwrap(
          api.GET("/api/v1/overview", {
            params: { query: { commodity: c, horizon, ...(month ? { month } : {}) } },
          }),
        ),
    })),
  });
  const pending = results.some((r) => r.isPending);
  const failed = results.find((r) => r.isError);
  const rows = results
    .flatMap((r) =>
      r.data
        ? r.data.items
            .filter((i) => !i.stale) // no prices for over 6 months: not a current risk
            .map((i) => ({ ...i, commodity: r.data.commodity }))
        : [],
    )
    .sort((a, b) => b.spike_prob - a.spike_prob)
    .slice(0, 10);
  const version = results.find((r) => r.data)?.data?.model_version;

  return (
    <Card>
      <CardHeader
        icon={ListOrdered}
        title="Top 10 risks"
        description={`Country × commodity pairs ranked by spike probability (within 3 months). ALPS band projected ${horizon} month${horizon > 1 ? "s" : ""} ahead.`}
      />
      <CardBody>
        {pending ? (
          <LoadingBlock />
        ) : failed ? (
          <ErrorState
            error={failed.error}
            onRetry={() => results.forEach((r) => void r.refetch())}
          />
        ) : rows.length === 0 ? (
          <EmptyState title="No forecasts published yet">
            Run the pipeline to publish forecasts.
          </EmptyState>
        ) : (
          <>
            <Table caption="Top 10 country and commodity pairs by spike probability">
              <thead>
                <tr>
                  <Th>#</Th>
                  <Th>Country</Th>
                  <Th>Commodity</Th>
                  <Th>Spike risk</Th>
                  <Th>ALPS</Th>
                  <Th className="hidden md:table-cell">Data as of</Th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr
                    key={`${r.iso3}-${r.commodity}`}
                    className="hover:bg-navy/[0.03] dark:hover:bg-white/[0.03]"
                  >
                    <Td className="text-muted tabular-nums">{i + 1}</Td>
                    <Td>
                      <Link
                        href={`/country/${r.iso3}?commodity=${r.commodity}`}
                        className="text-navy font-medium underline-offset-2 hover:underline dark:text-[#8fbaf0]"
                      >
                        {r.name}
                      </Link>
                    </Td>
                    <Td>{commodityLabel(r.commodity)}</Td>
                    <Td>
                      <SpikeChip p={r.spike_prob} />
                    </Td>
                    <Td>
                      <RiskBadge band={r.alps_band} />
                    </Td>
                    <Td className="text-muted hidden md:table-cell">{formatMonth(r.data_as_of)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <p className="text-muted mt-3 text-xs">
              Model <code className="font-mono">{version}</code>. Spike probability is calibrated on
              hold-out data; see Models.
            </p>
          </>
        )}
      </CardBody>
    </Card>
  );
}
