import { CircleDashed, CircleSlash, Eye, ShieldCheck, Siren } from "lucide-react";

import type { Trigger } from "@/lib/api/types";
import { formatPct } from "@/lib/format";

export const STATUS = {
  met: { label: "Met", tone: "crimson", icon: Siren },
  watch: { label: "Watch", tone: "amber", icon: Eye },
  not_met: { label: "Not met", tone: "leaf", icon: ShieldCheck },
  no_data: { label: "No forecasts yet", tone: "neutral", icon: CircleDashed },
  inactive: { label: "Paused", tone: "outline", icon: CircleSlash },
} as const;

/** "3-month spike probability at or above 50% in 2 consecutive published forecasts". */
export function ruleText(t: Pick<Trigger, "horizon" | "threshold" | "consecutive">) {
  const run =
    t.consecutive === 1
      ? "in the latest published forecast"
      : `in ${t.consecutive} consecutive published forecasts`;
  return `${t.horizon}-month spike probability at or above ${formatPct(t.threshold)} ${run}`;
}
