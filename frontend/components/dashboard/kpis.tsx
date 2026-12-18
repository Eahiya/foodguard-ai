"use client";

import { AlertOctagon, BellRing, Percent } from "lucide-react";
import * as React from "react";

import { Card, IconCircle, type IconTone } from "@/components/ui/card";
import type { Overview } from "@/lib/api/types";
import { CountUp, FadeUp } from "@/lib/motion";
import { RISK_LABEL, riskLevel } from "@/lib/risk";

export function Kpis({ overview, unread }: { overview: Overview; unread: number | null }) {
  // Out-of-date series (no prices for over 6 months) are not current risks.
  const items = overview.items.filter((i) => !i.stale);
  const severe = items.filter((i) => i.alps_band === "alert" || i.alps_band === "crisis");
  const avg = items.length ? items.reduce((s, i) => s + i.spike_prob, 0) / items.length : 0;
  const cards: {
    label: string;
    value: React.ReactNode;
    note: string;
    icon: typeof Percent;
    tone: IconTone;
  }[] = [
    {
      label: "Countries in Alert or Crisis",
      value: <CountUp value={severe.length} />,
      note: `of ${items.length} with a forecast${severe.length ? `: ${severe.map((i) => i.name).join(", ")}` : ""}`,
      icon: AlertOctagon,
      tone: severe.length ? "crimson" : "leaf",
    },
    {
      label: "Average spike probability",
      value: <CountUp value={avg * 100} format={(v) => `${Math.round(v)}%`} />,
      note: `${RISK_LABEL[riskLevel(avg)]} on average across countries`,
      icon: Percent,
      tone: avg >= 0.6 ? "crimson" : avg >= 0.3 ? "amber" : "leaf",
    },
    {
      label: "New alerts",
      value: unread == null ? "—" : <CountUp value={unread} />,
      note: unread == null ? "Alerts need the analyst role" : "unread in your inbox",
      icon: BellRing,
      tone: "navy",
    },
  ];
  return (
    <ul className="grid gap-4 sm:grid-cols-3" aria-label="Key indicators">
      {cards.map((c, i) => (
        <li key={c.label}>
          <FadeUp delay={i * 0.05} className="h-full">
            <Card className="flex h-full items-start gap-3 p-4 sm:gap-4 sm:p-6">
              <IconCircle icon={c.icon} tone={c.tone} />
              <div className="min-w-0">
                <p className="text-muted text-sm">{c.label}</p>
                <p className="text-ink font-serif text-3xl font-semibold tabular-nums">{c.value}</p>
                <p className="text-muted mt-0.5 text-xs">{c.note}</p>
              </div>
            </Card>
          </FadeUp>
        </li>
      ))}
    </ul>
  );
}
