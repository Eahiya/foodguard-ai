import { Database, GitBranch } from "lucide-react";

import { formatMonth } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Model version and data freshness, shown with every forecast. */
export function Provenance({
  modelVersion,
  dataAsOf,
  isDemo,
  className,
}: {
  modelVersion?: string | null;
  dataAsOf?: string | null;
  isDemo?: boolean;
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
    </p>
  );
}
