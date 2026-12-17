"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import * as React from "react";

import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { EmptyState, QueryState } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { api, unwrap } from "@/lib/api/client";
import { useFeedback } from "@/lib/api/hooks";
import type { Feedback } from "@/lib/api/types";
import { verdictLabel } from "@/lib/feedback";
import { formatMonth, formatPct, formatPrice } from "@/lib/format";
import { commodityLabel } from "@/lib/risk";

function ResolveButton({ fb }: { fb: Feedback }) {
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: () =>
      unwrap(
        api.PATCH("/api/v1/feedback/{feedback_id}", {
          params: { path: { feedback_id: fb.id } },
          body: { resolved: !fb.resolved },
        }),
      ),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["feedback"] }),
  });
  return (
    <Button size="sm" variant="secondary" onClick={() => m.mutate()} disabled={m.isPending}>
      {fb.resolved ? "Reopen" : "Mark dealt with"}
    </Button>
  );
}

export default function FeedbackPage() {
  const [showResolved, setShowResolved] = React.useState(false);
  const q = useFeedback({ include_resolved: showResolved });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Feedback"
        description="What users say about published forecasts. Read it before promoting a new model: repeated 'too high' or 'missing context' answers for one series point to something the model can't see."
      />
      <QueryState query={q}>
        {(d) => (
          <>
            <ul className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6" aria-label="Feedback counts">
              <li className="bg-card border-line rounded-xl border p-4">
                <p className="text-muted text-xs">Open</p>
                <p className="text-ink font-serif text-2xl font-semibold">{d.open}</p>
              </li>
              {d.summary.map((s) => (
                <li key={s.verdict} className="bg-card border-line rounded-xl border p-4">
                  <p className="text-muted text-xs">{verdictLabel(s.verdict)}</p>
                  <p className="text-ink font-serif text-2xl font-semibold">{s.count}</p>
                </li>
              ))}
            </ul>
            <Card>
              <CardHeader
                title={showResolved ? "All feedback" : "Open feedback"}
                description="Newest first. Each answer keeps a copy of the forecast it was about."
                action={
                  <label className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={showResolved}
                      onChange={(e) => setShowResolved(e.target.checked)}
                    />
                    Show dealt with
                  </label>
                }
              />
              <CardBody>
                {d.items.length === 0 ? (
                  <EmptyState title="No feedback yet">
                    Users give feedback from the bottom of each country&apos;s forecast tab.
                  </EmptyState>
                ) : (
                  <Table caption="Feedback on published forecasts">
                    <thead>
                      <tr>
                        <Th>Series</Th>
                        <Th>Forecast</Th>
                        <Th>Verdict</Th>
                        <Th>Comment</Th>
                        <Th>Given</Th>
                        <Th>
                          <span className="sr-only">Action</span>
                        </Th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.items.map((fb) => (
                        <tr key={fb.id}>
                          <Td>
                            <Link
                              className="underline"
                              href={`/country/${fb.iso3}?commodity=${fb.commodity}`}
                            >
                              {commodityLabel(fb.commodity)} in {fb.country}
                            </Link>
                          </Td>
                          <Td className="text-sm">
                            {fb.horizon}-month from {formatMonth(fb.origin_month)}:{" "}
                            {formatPrice(fb.p50)}, spike {formatPct(fb.spike_prob)}
                            <span className="text-muted block text-xs">
                              model {fb.model_version}
                            </span>
                          </Td>
                          <Td>
                            <Badge
                              tone={
                                fb.verdict === "useful"
                                  ? "leaf"
                                  : fb.verdict === "data_problem"
                                    ? "crimson"
                                    : "amber"
                              }
                            >
                              {verdictLabel(fb.verdict)}
                            </Badge>
                          </Td>
                          <Td className="max-w-md text-sm">
                            {fb.comment || <span className="text-muted">—</span>}
                          </Td>
                          <Td className="text-sm">
                            {new Date(fb.created_at).toLocaleDateString()}
                          </Td>
                          <Td>
                            <ResolveButton fb={fb} />
                          </Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                )}
              </CardBody>
            </Card>
          </>
        )}
      </QueryState>
    </div>
  );
}
