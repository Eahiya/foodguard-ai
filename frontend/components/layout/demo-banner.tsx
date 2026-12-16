"use client";

import { useQuery } from "@tanstack/react-query";
import { FlaskConical } from "lucide-react";
import Link from "next/link";

import { api, unwrap } from "@/lib/api/client";

export function useSummary() {
  return useQuery({
    queryKey: ["summary"],
    queryFn: () => unwrap(api.GET("/api/v1/summary")),
    staleTime: 5 * 60_000,
  });
}

/** Shown on every page while the data is synthetic (Demo Mode). */
export function DemoBanner() {
  const { data } = useSummary();
  if (!data?.data_is_demo) return null;
  return (
    <div
      role="note"
      className="border-amber/50 bg-amber/15 text-on-amber dark:bg-amber/10 dark:text-amber border-b"
    >
      <div className="mx-auto flex max-w-7xl items-center gap-2 px-4 py-2 text-sm sm:px-6">
        <FlaskConical className="size-4 shrink-0" aria-hidden />
        <p>
          <strong>Demo Mode:</strong> all prices, forecasts and alerts are synthetic. They show how
          the system works and are not real market data.{" "}
          <Link href="/data" className="font-medium underline underline-offset-2">
            Data status
          </Link>
        </p>
      </div>
    </div>
  );
}
