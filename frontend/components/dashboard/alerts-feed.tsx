"use client";

import { BellRing } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { EmptyState, QueryState } from "@/components/ui/states";
import { useAlerts } from "@/lib/api/hooks";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

export function AlertsFeed({ enabled }: { enabled: boolean }) {
  const q = useAlerts(false, 5, 0, enabled);
  return (
    <Card className="h-full">
      <CardHeader
        icon={BellRing}
        iconTone="amber"
        title="Recent alerts"
        action={
          enabled ? (
            <Button asChild variant="link" size="sm">
              <Link href="/alerts">All alerts</Link>
            </Button>
          ) : undefined
        }
      />
      <CardBody>
        {!enabled ? (
          <EmptyState title="Alerts need the analyst role">
            Analysts can set alert rules and receive alerts.
          </EmptyState>
        ) : (
          <QueryState
            query={q}
            isEmpty={(d) => d.items.length === 0}
            empty={
              <EmptyState title="No alerts yet">
                Create a rule on the{" "}
                <Link className="underline" href="/alerts">
                  Alerts
                </Link>{" "}
                page; you will be alerted when a forecast crosses it.
              </EmptyState>
            }
          >
            {(d) => (
              <ul className="divide-line divide-y">
                {d.items.map((a) => (
                  <li key={a.id} className="flex gap-3 py-3">
                    <span
                      aria-hidden
                      className={cn(
                        "mt-1.5 size-2 shrink-0 rounded-full",
                        a.read_at ? "bg-line" : "bg-crimson",
                      )}
                    />
                    <div className="min-w-0">
                      <p className={cn("text-ink text-sm", !a.read_at && "font-semibold")}>
                        {a.message}
                        {!a.read_at && <span className="sr-only"> (unread)</span>}
                      </p>
                      <p className="text-muted text-xs">{formatDateTime(a.created_at)}</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </QueryState>
        )}
      </CardBody>
    </Card>
  );
}
