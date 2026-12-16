import { CalendarRange, Database, GitBranch } from "lucide-react";

import type { Coverage } from "@/lib/coverage";
import { formatMonth } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Model version, data freshness and coverage, shown with every forecast. */
export function Provenance({
  modelVersion,
  dataAsOf,
  isDemo,
  coverage,
  className,
}: {
  modelVersion?: string | null;
  dataAsOf?: string | null;
  isDemo?: boolean;
  coverage?: Coverage;
  className?: string;
}) {
  return (
    <p className={cn("text-muted flex flex-wrap items-center gap-x-4 gap-y-1 text-xs", className)}>
      <span className="inline-flex items-center gap-1">
        <GitBranch className="size-3.5" aria-hidden /> Model{" "}
        <code className="bg-navy/5 text-ink rounded px-1 font-mono text-[11px] dark:bg-white/10">
          {modelVersion ?? "none"}
        </code>
      </span>
      <span className="inline-flex items-center gap-1">
        <Database className="size-3.5" aria-hidden /> Data as of {formatMonth(dataAsOf)}
        {isDemo ? " (synthetic)" : ""}
      </span>
      {coverage && (
        <span
          className="inline-flex items-center gap-1"
          title="Data-poor series get less accurate forecasts. Fair = the minimum the models accept (60 months, at most 20% missing); good = 120 months and at most 5% missing."
        >
          <CalendarRange className="size-3.5" aria-hidden />
          {coverage.span === 0 ? (
            "Coverage: no price history"
          ) : (
            <span>
              <span className={coverage.level === "thin" ? "text-ink font-semibold" : undefined}>
                Coverage: {coverage.level}
              </span>{" "}
              ({coverage.observed} of {coverage.span} months observed since{" "}
              {formatMonth(coverage.firstMonth)}, {Math.round(coverage.missingShare * 100)}% missing
              or filled in)
            </span>
          )}
        </span>
      )}
    </p>
  );
}
