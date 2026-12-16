"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { BellRing, CheckCheck, Plus, Settings2, Trash2 } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { RequireAuth } from "@/components/auth/require-auth";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/form";
import { Segmented } from "@/components/ui/segmented";
import { Slider } from "@/components/ui/slider";
import { EmptyState, ErrorState, QueryState } from "@/components/ui/states";
import { api, unwrap } from "@/lib/api/client";
import { useAlertRules, useAlerts, useCountries } from "@/lib/api/hooks";
import type { AlertRule, AlertRuleIn } from "@/lib/api/types";
import { formatDateTime, formatPct } from "@/lib/format";
import { COMMODITIES, commodityLabel } from "@/lib/risk";
import { cn } from "@/lib/utils";
import { alertRuleSchema, fieldErrors, type FieldErrors } from "@/lib/validation";

const PAGE = 20;

function Inbox() {
  const qc = useQueryClient();
  const [filter, setFilter] = React.useState<"all" | "unread">("all");
  const [page, setPage] = React.useState(0);
  const q = useAlerts(filter === "unread", PAGE, page * PAGE);
  const refresh = () => void qc.invalidateQueries({ queryKey: ["alerts"] });
  const read = useMutation({
    mutationFn: (id: number) =>
      unwrap(api.POST("/api/v1/alerts/{alert_id}/read", { params: { path: { alert_id: id } } })),
    onSuccess: refresh,
  });
  const readAll = useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/alerts/read-all")),
    onSuccess: refresh,
  });

  return (
    <Card>
      <CardHeader
        icon={BellRing}
        iconTone="amber"
        title="Inbox"
        description={q.data ? `${q.data.unread} unread of ${q.data.total}` : undefined}
        action={
          <div className="flex flex-wrap items-center gap-2">
            <Segmented
              label="Show"
              value={filter}
              onChange={(v) => {
                setFilter(v);
                setPage(0);
              }}
              options={[
                { value: "all", label: "All" },
                { value: "unread", label: "Unread" },
              ]}
            />
            <Button
              variant="secondary"
              size="sm"
              onClick={() => readAll.mutate()}
              disabled={!q.data?.unread || readAll.isPending}
            >
              <CheckCheck /> Mark all read
            </Button>
          </div>
        }
      />
      <CardBody>
        {(read.isError || readAll.isError) && <ErrorState error={read.error ?? readAll.error} />}
        <QueryState
          query={q}
          isEmpty={(d) => d.items.length === 0}
          empty={
            <EmptyState title={filter === "unread" ? "No unread alerts" : "No alerts yet"}>
              Alerts arrive when a published forecast crosses one of your rules.
            </EmptyState>
          }
        >
          {(d) => (
            <>
              <ul className="divide-line divide-y">
                {d.items.map((a) => {
                  const det = a.details as { iso3?: string; commodity?: string };
                  return (
                    <li key={a.id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center">
                      <span
                        aria-hidden
                        className={cn(
                          "hidden size-2 shrink-0 rounded-full sm:block",
                          a.read_at ? "bg-line" : "bg-crimson",
                        )}
                      />
                      <div className="min-w-0 flex-1">
                        <p className={cn("text-ink text-sm", !a.read_at && "font-semibold")}>
                          {a.message}
                          {!a.read_at && <span className="sr-only"> (unread)</span>}
                        </p>
                        <p className="text-muted text-xs">{formatDateTime(a.created_at)}</p>
                      </div>
                      <div className="flex gap-2">
                        {det.iso3 && (
                          <Button asChild variant="ghost" size="sm">
                            <Link
                              href={`/country/${det.iso3}${det.commodity ? `?commodity=${det.commodity}` : ""}`}
                            >
                              Open
                            </Link>
                          </Button>
                        )}
                        {!a.read_at && (
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() => read.mutate(a.id)}
                            disabled={read.isPending}
                          >
                            Mark read
                          </Button>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
              {d.total > PAGE && (
                <nav
                  aria-label="Alert pages"
                  className="mt-4 flex items-center justify-between text-sm"
                >
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={page === 0}
                    onClick={() => setPage((p) => p - 1)}
                  >
                    Previous
                  </Button>
                  <span className="text-muted">
                    Page {page + 1} of {Math.ceil(d.total / PAGE)}
                  </span>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={(page + 1) * PAGE >= d.total}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </nav>
              )}
            </>
          )}
        </QueryState>
      </CardBody>
    </Card>
  );
}

function RuleBuilder() {
  const qc = useQueryClient();
  const countries = useCountries(true);
  const [threshold, setThreshold] = React.useState(0.5);
  const [errors, setErrors] = React.useState<FieldErrors>({});
  const [created, setCreated] = React.useState<string | null>(null);
  const formRef = React.useRef<HTMLFormElement>(null);
  const create = useMutation({
    mutationFn: (body: AlertRuleIn) => unwrap(api.POST("/api/v1/alert-rules", { body })),
    onSuccess: (r) => {
      setCreated(
        `Rule “${r.name}” saved${r.new_alerts ? `; ${r.new_alerts} current forecast${r.new_alerts > 1 ? "s" : ""} already cross it` : ""}.`,
      );
      formRef.current?.reset();
      setThreshold(0.5);
      void qc.invalidateQueries({ queryKey: ["alert-rules"] });
      void qc.invalidateQueries({ queryKey: ["alerts"] });
    },
  });

  function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setCreated(null);
    const f = new FormData(e.currentTarget);
    const parsed = alertRuleSchema.safeParse({
      name: String(f.get("name") ?? ""),
      iso3: (f.get("iso3") as string) || null,
      commodity: (f.get("commodity") as string) || null,
      threshold,
      horizon: Number(f.get("horizon")),
      email: f.get("email") === "on",
      is_active: true,
    });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error));
    setErrors({});
    create.mutate(parsed.data as AlertRuleIn);
  }

  return (
    <Card>
      <CardHeader
        icon={Plus}
        title="New alert rule"
        description="Get an alert when a forecast’s spike probability reaches the threshold."
      />
      <CardBody>
        <form ref={formRef} noValidate onSubmit={onSubmit} className="space-y-4">
          <Field label="Rule name" htmlFor="rule-name" error={errors.name}>
            <Input
              id="rule-name"
              name="name"
              placeholder="e.g. Rice in South Asia above 50%"
              aria-invalid={!!errors.name}
              aria-describedby={errors.name ? "rule-name-error" : undefined}
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Country" htmlFor="rule-iso3">
              <Select id="rule-iso3" name="iso3" className="w-full">
                <option value="">Any country</option>
                {(countries.data ?? []).map((c) => (
                  <option key={c.iso3} value={c.iso3}>
                    {c.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Commodity" htmlFor="rule-commodity">
              <Select id="rule-commodity" name="commodity" className="w-full">
                <option value="">Any commodity</option>
                {COMMODITIES.map((c) => (
                  <option key={c} value={c}>
                    {commodityLabel(c)}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <Slider
            id="rule-threshold"
            label="Spike probability threshold"
            value={threshold}
            onChange={setThreshold}
            min={0.05}
            max={0.95}
            step={0.05}
            format={(v) => formatPct(v)}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Forecast horizon" htmlFor="rule-horizon">
              <Select id="rule-horizon" name="horizon" defaultValue="3" className="w-full">
                <option value="1">1 month</option>
                <option value="3">3 months</option>
              </Select>
            </Field>
            <label className="text-ink mt-6 flex items-center gap-2 text-sm">
              <input type="checkbox" name="email" className="size-4 accent-[#0A3B74]" /> Also send
              by email
            </label>
          </div>
          {create.isError && (
            <p role="alert" className="text-crimson text-sm dark:text-[#f08a80]">
              {(create.error as Error).message}
            </p>
          )}
          {created && (
            <p role="status" className="text-leaf-dark text-sm dark:text-[#6fd08b]">
              {created}
            </p>
          )}
          <Button type="submit" disabled={create.isPending}>
            <Plus /> {create.isPending ? "Saving…" : "Save rule"}
          </Button>
        </form>
      </CardBody>
    </Card>
  );
}

function RuleList() {
  const qc = useQueryClient();
  const rules = useAlertRules();
  const refresh = () => void qc.invalidateQueries({ queryKey: ["alert-rules"] });
  const toggle = useMutation({
    mutationFn: (r: AlertRule) =>
      unwrap(
        api.PATCH("/api/v1/alert-rules/{rule_id}", {
          params: { path: { rule_id: r.id } },
          body: { is_active: !r.is_active },
        }),
      ),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: number) =>
      unwrap(api.DELETE("/api/v1/alert-rules/{rule_id}", { params: { path: { rule_id: id } } })),
    onSuccess: refresh,
  });
  return (
    <Card>
      <CardHeader icon={Settings2} title="Your rules" />
      <CardBody>
        {(toggle.isError || remove.isError) && <ErrorState error={toggle.error ?? remove.error} />}
        <QueryState
          query={rules}
          isEmpty={(d) => d.length === 0}
          empty={<EmptyState title="No rules yet">Create one with the form.</EmptyState>}
        >
          {(list) => (
            <ul className="divide-line divide-y">
              {list.map((r) => (
                <li key={r.id} className="flex flex-wrap items-center gap-3 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="text-ink text-sm font-medium">{r.name || "Untitled rule"}</p>
                    <p className="text-muted text-xs">
                      {r.iso3 ?? "Any country"} ·{" "}
                      {r.commodity ? commodityLabel(r.commodity) : "any commodity"} · spike ≥{" "}
                      {formatPct(r.threshold)} · {r.horizon}-month ·{" "}
                      {r.email ? "in-app + email" : "in-app"}
                    </p>
                  </div>
                  <Badge tone={r.is_active ? "leaf" : "outline"}>
                    {r.is_active ? "Active" : "Paused"}
                  </Badge>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => toggle.mutate(r)}
                    disabled={toggle.isPending}
                  >
                    {r.is_active ? "Pause" : "Resume"}
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Delete rule ${r.name}`}
                    onClick={() =>
                      window.confirm(`Delete rule “${r.name}”?`) && remove.mutate(r.id)
                    }
                  >
                    <Trash2 />
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </QueryState>
      </CardBody>
    </Card>
  );
}

export default function AlertsPage() {
  return (
    <RequireAuth role="analyst">
      <PageHeader
        title="Alerts"
        description="Your inbox, and the rules that decide when you are alerted."
      />
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Inbox />
        <div className="space-y-6">
          <RuleBuilder />
          <RuleList />
        </div>
      </div>
    </RequireAuth>
  );
}
