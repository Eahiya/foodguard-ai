"use client";

import { CalendarRange, Info } from "lucide-react";

import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/states";
import type { Iks } from "@/lib/api/types";
import { MONTH_NAMES } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Crop calendar strip (sowing / harvest / lean season) and credited IKS notes. */
export function SeasonalContext({ iks, currentMonth }: { iks: Iks; currentMonth?: number }) {
  const hasCalendar = iks.calendar.some(
    (m) => m.sowing.length || m.harvest.length || m.lean_season,
  );
  const rows: { label: string; cell: (i: number) => string[]; className: string }[] = [
    {
      label: "Sowing",
      cell: (i) => iks.calendar[i].sowing,
      className: "bg-leaf/15 text-leaf-dark dark:text-[#6fd08b]",
    },
    {
      label: "Harvest",
      cell: (i) => iks.calendar[i].harvest,
      className: "bg-amber/25 text-on-amber dark:text-amber",
    },
    {
      label: "Lean season",
      cell: (i) => (iks.calendar[i].lean_season ? ["Lean"] : []),
      className: "bg-crimson/10 text-crimson dark:text-[#f08a80]",
    },
  ];
  return (
    <Card>
      <CardHeader
        icon={CalendarRange}
        iconTone="leaf"
        title={`Seasonal context: ${iks.country}`}
        description="Crop calendar seasons and traditional knowledge, shown as context only."
      />
      <CardBody className="space-y-5">
        {hasCalendar ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] table-fixed border-separate border-spacing-1 text-xs">
              <caption className="sr-only">Crop calendar for {iks.country}, by month</caption>
              <thead>
                <tr>
                  <th scope="col" className="text-muted w-24 text-left font-semibold">
                    <span className="sr-only">Activity</span>
                  </th>
                  {MONTH_NAMES.map((m, i) => (
                    <th
                      key={m}
                      scope="col"
                      className={cn(
                        "text-muted font-semibold",
                        currentMonth === i + 1 && "text-navy dark:text-white",
                      )}
                      aria-current={currentMonth === i + 1 ? "date" : undefined}
                    >
                      {m}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.label}>
                    <th scope="row" className="text-ink text-left font-medium">
                      {r.label}
                    </th>
                    {MONTH_NAMES.map((m, i) => {
                      const v = r.cell(i);
                      return (
                        <td
                          key={m}
                          className={cn(
                            "h-8 rounded text-center font-medium",
                            v.length ? r.className : "bg-line/30",
                          )}
                        >
                          {v.length ? v.join(", ") : <span className="sr-only">none</span>}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState icon={CalendarRange} title="No crop calendar for this country yet">
            Calendars are seeded for India (Kharif and Rabi) and lean seasons for some countries.
            Add notes for other countries with credit to their source.
          </EmptyState>
        )}
        {iks.notes.length > 0 && (
          <ul className="space-y-3">
            {iks.notes.map((n) => (
              <li key={n.season} className="border-line rounded-lg border p-4">
                <p className="text-ink font-medium">{n.season}</p>
                <p className="text-ink mt-1 text-sm">{n.note}</p>
                <p className="text-muted mt-2 text-xs">
                  Credit: {n.credit} · Source: {n.source}
                </p>
              </li>
            ))}
          </ul>
        )}
        <p className="text-muted flex gap-2 text-xs">
          <Info className="size-4 shrink-0" aria-hidden /> {iks.disclaimer}
        </p>
      </CardBody>
    </Card>
  );
}
