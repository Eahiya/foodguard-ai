"use client";

import { Activity, AlertTriangle, CheckCircle2, CircleDashed } from "lucide-react";
import * as React from "react";

import { Badge } from "@/components/ui/badge";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { QueryState } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { useDrift } from "@/lib/api/hooks";
import type { Drift } from "@/lib/api/types";
import { formatMonth, formatNumber, formatPct } from "@/lib/format";

export const DRIFT = {
  stable: { label: "Stable", tone: "leaf", icon: CheckCircle2 },
  moderate: { label: "Moderate shift", tone: "amber", icon: AlertTriangle },
  major: { label: "Major shift", tone: "crimson", icon: AlertTriangle },
  not_scored: { label: "Too little data", tone: "neutral", icon: CircleDashed },
} as const;

type Key = keyof typeof DRIFT;
const key = (s: string): Key => (s in DRIFT ? (s as Key) : "not_scored");

function StatusBadge({ status }: { status: string }) {
  const s = DRIFT[key(status)];
  const Icon = s.icon;
  return (
    <Badge tone={s.tone}>
      <Icon className="size-3.5" aria-hidden /> {s.label}
    </Badge>
  );
}

/** Features whose data stopped arriving (mostly missing recently, mostly present before). */
export function goneQuiet(d: Drift) {
  return d.features.filter(
    (f) => (f.missing_recent ?? 0) >= 0.5 && (f.missing_reference ?? 1) < 0.5,
  );
}

function Body({ d }: { d: Drift }) {
  const [all, setAll] = React.useState(false);
  const quiet = goneQuiet(d);
  const never = d.features.filter((f) => (f.missing_reference ?? 0) >= 0.99);
  const rows = all ? d.features : d.features.filter((f) => f.status !== "stable").slice(0, 10);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <StatusBadge status={d.status} />
        <p className="text-ink text-sm">
          {d.recent && d.reference ? (
            <>
              Last 12 months ({formatMonth(d.recent.start)}–{formatMonth(d.recent.end)}) against{" "}
              {formatMonth(d.reference.start)}–{formatMonth(d.reference.end)}: {d.counts.major ?? 0}{" "}
              major and {d.counts.moderate ?? 0} moderate shifts, {d.counts.stable ?? 0} stable.
            </>
          ) : (
            "No features in this build yet."
          )}
        </p>
      </div>
      {quiet.length > 0 && (
        <p role="alert" className="bg-amber/15 text-ink rounded-lg p-3 text-sm">
          <strong>Data stopped arriving:</strong> {quiet.map((f) => f.description).join("; ")}. The
          model fills these in as unknown, so forecasts lean on the other inputs. Check the Data
          page for the source.
        </p>
      )}
      {never.length > 0 && (
        <p className="text-muted text-sm">
          Never available in this build: {never.map((f) => f.description).join("; ")}.
        </p>
      )}
      {rows.length > 0 && (
        <div className="overflow-x-auto">
          <Table caption="Input features by how far they have shifted">
            <thead>
              <tr>
                <Th>Input</Th>
                <Th>Shift (PSI)</Th>
                <Th>Status</Th>
                <Th>Median before → recently</Th>
                <Th>Missing before → recently</Th>
              </tr>
            </thead>
            <tbody>
              {rows.map((f) => (
                <tr key={f.feature}>
                  <Td>
                    {f.description}
                    <span className="text-muted"> · {f.family}</span>
                  </Td>
                  <Td className="tabular-nums">{f.psi == null ? "—" : formatNumber(f.psi, 2)}</Td>
                  <Td>
                    <StatusBadge status={f.status} />
                  </Td>
                  <Td className="tabular-nums">
                    {formatNumber(f.reference_median, 3)} → {formatNumber(f.recent_median, 3)}
                  </Td>
                  <Td className="tabular-nums">
                    {formatPct(f.missing_reference)} → {formatPct(f.missing_recent)}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-muted text-xs">
          The Population Stability Index compares each input&rsquo;s recent distribution with the
          earlier one: under 0.1 is stable, 0.1–0.25 a moderate shift, 0.25 or more a major shift.
          Price levels and the calendar are left out because they always move. A shift is a reason
          to watch the live track record, not proof the forecasts are wrong.
        </p>
        <button
          type="button"
          className="text-navy text-sm font-semibold underline dark:text-[#8fb8ea]"
          onClick={() => setAll((v) => !v)}
        >
          {all ? "Show shifts only" : `Show all ${d.features.length} inputs`}
        </button>
      </div>
    </div>
  );
}

export function DriftCard() {
  const q = useDrift();
  return (
    <Card>
      <CardHeader
        icon={Activity}
        title="Data drift"
        description="Are the model's inputs still like the data it learnt from?"
      />
      <CardBody>
        <QueryState query={q}>{(d) => <Body d={d} />}</QueryState>
      </CardBody>
    </Card>
  );
}
