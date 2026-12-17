"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertOctagon, Pause, Play, Plus, Trash2 } from "lucide-react";
import * as React from "react";

import { useAuth, hasRole } from "@/components/auth/auth-provider";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/form";
import { Slider } from "@/components/ui/slider";
import { EmptyState, QueryState } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { api, unwrap } from "@/lib/api/client";
import { useCountries, useTriggers } from "@/lib/api/hooks";
import type { Trigger, TriggerIn } from "@/lib/api/types";
import { formatMonth, formatPct } from "@/lib/format";
import { STATUS, ruleText } from "@/lib/triggers";
import { COMMODITIES, commodityLabel } from "@/lib/risk";
import { fieldErrors, triggerSchema, type FieldErrors } from "@/lib/validation";

function TriggerCard({ t, canEdit }: { t: Trigger; canEdit: boolean }) {
  const qc = useQueryClient();
  const refresh = () => void qc.invalidateQueries({ queryKey: ["triggers"] });
  const toggle = useMutation({
    mutationFn: () =>
      unwrap(
        api.PATCH("/api/v1/triggers/{trigger_id}", {
          params: { path: { trigger_id: t.id } },
          body: { is_active: !t.is_active },
        }),
      ),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: () =>
      unwrap(
        api.DELETE("/api/v1/triggers/{trigger_id}", { params: { path: { trigger_id: t.id } } }),
      ),
    onSuccess: refresh,
  });
  const s = STATUS[t.status];
  const Icon = s.icon;

  return (
    <Card>
      <CardBody className="space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-ink font-serif text-lg font-semibold">{t.name}</h2>
            <p className="text-muted text-sm">
              {commodityLabel(t.commodity)} in {t.country}: {ruleText(t)}.
              {t.watch_threshold != null && ` Watch from ${formatPct(t.watch_threshold)}.`}
            </p>
          </div>
          <Badge tone={s.tone} className="text-sm">
            <Icon className="size-3.5" aria-hidden /> {s.label}
          </Badge>
        </div>

        {t.action && (
          <p className="text-ink text-sm">
            <span className="font-semibold">Pre-agreed action:</span> {t.action}
          </p>
        )}

        <dl className="text-ink grid gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
          <div>
            <dt className="text-muted text-xs">Latest forecast</dt>
            <dd className="tabular-nums">
              {t.latest
                ? `${formatPct(t.latest.spike_prob)} for ${formatMonth(t.latest.target_month)}`
                : "None published"}
            </dd>
          </div>
          <div>
            <dt className="text-muted text-xs">Run above threshold</dt>
            <dd className="tabular-nums">
              {t.streak} of {t.consecutive} forecast{t.consecutive > 1 ? "s" : ""}
            </dd>
          </div>
          <div>
            <dt className="text-muted text-xs">{t.met_since ? "Met since" : "Judged on"}</dt>
            <dd>
              {t.met_since
                ? `the forecast made in ${formatMonth(t.met_since)}`
                : t.latest
                  ? `model ${t.latest.model_version}, made in ${formatMonth(t.latest.origin_month)}`
                  : "—"}
            </dd>
          </div>
        </dl>

        {t.history.length > 0 && (
          <details className="text-sm">
            <summary className="text-navy cursor-pointer font-semibold dark:text-[#8fb8ea]">
              History ({t.history.length} published forecast{t.history.length > 1 ? "s" : ""})
            </summary>
            <div className="mt-2 overflow-x-auto">
              <Table caption={`Published forecasts for ${t.name}`}>
                <thead>
                  <tr>
                    <Th>Made in</Th>
                    <Th>For</Th>
                    <Th>Spike probability</Th>
                    <Th>Trigger</Th>
                    <Th>Model</Th>
                  </tr>
                </thead>
                <tbody>
                  {[...t.history].reverse().map((h) => (
                    <tr key={h.origin_month}>
                      <Td>{formatMonth(h.origin_month)}</Td>
                      <Td>{formatMonth(h.target_month)}</Td>
                      <Td className="tabular-nums">{formatPct(h.spike_prob)}</Td>
                      <Td>{h.met ? "Met" : "Not met"}</Td>
                      <Td className="text-muted">{h.model_version}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </div>
          </details>
        )}

        {canEdit && (
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={toggle.isPending}
              onClick={() => toggle.mutate()}
            >
              {t.is_active ? <Pause /> : <Play />} {t.is_active ? "Pause" : "Resume"}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={remove.isPending}
              onClick={() => {
                if (window.confirm(`Delete the trigger “${t.name}”?`)) remove.mutate();
              }}
            >
              <Trash2 /> Delete
            </Button>
          </div>
        )}
      </CardBody>
    </Card>
  );
}

function TriggerForm() {
  const qc = useQueryClient();
  const countries = useCountries(true);
  const [threshold, setThreshold] = React.useState(0.5);
  const [errors, setErrors] = React.useState<FieldErrors>({});
  const [saved, setSaved] = React.useState<string | null>(null);
  const formRef = React.useRef<HTMLFormElement>(null);
  const create = useMutation({
    mutationFn: (body: TriggerIn) => unwrap(api.POST("/api/v1/triggers", { body })),
    onSuccess: (_, body) => {
      setSaved(`Trigger “${body.name}” saved.`);
      formRef.current?.reset();
      setThreshold(0.5);
      void qc.invalidateQueries({ queryKey: ["triggers"] });
    },
  });

  function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSaved(null);
    const f = new FormData(e.currentTarget);
    const watch = String(f.get("watch") ?? "").trim();
    const parsed = triggerSchema.safeParse({
      name: String(f.get("name") ?? ""),
      iso3: String(f.get("iso3") ?? ""),
      commodity: String(f.get("commodity") ?? ""),
      horizon: Number(f.get("horizon")),
      threshold,
      watch_threshold: watch === "" ? null : Number(watch) / 100,
      consecutive: Number(f.get("consecutive")),
      action: String(f.get("action") ?? ""),
      is_active: true,
    });
    if (!parsed.success) return setErrors(fieldErrors(parsed.error));
    setErrors({});
    create.mutate(parsed.data as TriggerIn);
  }

  const err = (k: string) => (errors[k] ? `${k}-error` : undefined);
  return (
    <Card>
      <CardHeader
        icon={Plus}
        title="New trigger"
        description="Agree the threshold and the action in advance, so the decision is made before the crisis. Triggers are shared with everyone in your organisation and every change is audited."
      />
      <CardBody>
        <form ref={formRef} noValidate onSubmit={onSubmit} className="space-y-4">
          <Field label="Name" htmlFor="name" error={errors.name}>
            <Input
              id="name"
              name="name"
              placeholder="e.g. Rice in Bangladesh, lean season"
              aria-invalid={!!errors.name}
              aria-describedby={err("name")}
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Country" htmlFor="iso3" error={errors.iso3}>
              <Select id="iso3" name="iso3" className="w-full" aria-describedby={err("iso3")}>
                <option value="">Choose…</option>
                {(countries.data ?? []).map((c) => (
                  <option key={c.iso3} value={c.iso3}>
                    {c.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Commodity" htmlFor="commodity" error={errors.commodity}>
              <Select
                id="commodity"
                name="commodity"
                className="w-full"
                aria-describedby={err("commodity")}
              >
                <option value="">Choose…</option>
                {COMMODITIES.map((c) => (
                  <option key={c} value={c}>
                    {commodityLabel(c)}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <Slider
            id="threshold"
            label="Trigger when the spike probability is at least"
            value={threshold}
            onChange={setThreshold}
            min={0.05}
            max={0.95}
            step={0.05}
            format={(v) => formatPct(v)}
          />
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Forecast horizon" htmlFor="horizon">
              <Select id="horizon" name="horizon" defaultValue="3" className="w-full">
                <option value="1">1 month</option>
                <option value="3">3 months</option>
              </Select>
            </Field>
            <Field label="In consecutive forecasts" htmlFor="consecutive">
              <Select id="consecutive" name="consecutive" defaultValue="2" className="w-full">
                {[1, 2, 3, 4, 5, 6].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Watch from (%, optional)" htmlFor="watch" error={errors.watch_threshold}>
              <Input
                id="watch"
                name="watch"
                type="number"
                min={0}
                max={95}
                step={5}
                aria-invalid={!!errors.watch_threshold}
                aria-describedby={err("watch_threshold")}
              />
            </Field>
          </div>
          <Field label="Pre-agreed action" htmlFor="action" error={errors.action}>
            <Input
              id="action"
              name="action"
              maxLength={500}
              placeholder="e.g. Release cash transfers to registered households"
              aria-describedby={err("action")}
            />
          </Field>
          {create.isError && (
            <p role="alert" className="text-crimson text-sm dark:text-[#f08a80]">
              {(create.error as Error).message}
            </p>
          )}
          {saved && (
            <p role="status" className="text-leaf-dark text-sm dark:text-[#6fd08b]">
              {saved}
            </p>
          )}
          <Button type="submit" disabled={create.isPending}>
            <Plus /> {create.isPending ? "Saving…" : "Save trigger"}
          </Button>
        </form>
      </CardBody>
    </Card>
  );
}

export default function TriggersPage() {
  const { user } = useAuth();
  const canEdit = hasRole(user, "analyst");
  const [iso3, setIso3] = React.useState("");
  const countries = useCountries(true);
  const q = useTriggers(iso3);

  return (
    <>
      <PageHeader
        eyebrow="Anticipatory action"
        title="Action triggers"
        description="Thresholds agreed in advance that turn a forecast into a decision. Each is judged on the forecasts FoodGuard actually published, which are archived and never changed."
        actions={
          <Field label="Country" htmlFor="trig-country">
            <Select id="trig-country" value={iso3} onChange={(e) => setIso3(e.target.value)}>
              <option value="">All countries</option>
              {(countries.data ?? []).map((c) => (
                <option key={c.iso3} value={c.iso3}>
                  {c.name}
                </option>
              ))}
            </Select>
          </Field>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_24rem]">
        <section aria-label="Triggers" className="space-y-4">
          <QueryState query={q}>
            {(d) => (
              <>
                {d.is_demo && (
                  <p className="bg-amber/15 text-ink flex gap-2 rounded-lg p-3 text-sm">
                    <AlertOctagon className="text-amber-dark mt-0.5 size-4 shrink-0" aria-hidden />
                    Demo Mode publishes one forecast per series, so a trigger that needs two or more
                    consecutive forecasts can reach &ldquo;Watch&rdquo; but not &ldquo;Met&rdquo;
                    until the next publication.
                  </p>
                )}
                {d.items.length === 0 ? (
                  <EmptyState title="No triggers yet">
                    {canEdit
                      ? "Add the first one with the form."
                      : "An analyst can add triggers for your organisation."}
                  </EmptyState>
                ) : (
                  d.items.map((t) => <TriggerCard key={t.id} t={t} canEdit={canEdit} />)
                )}
              </>
            )}
          </QueryState>
        </section>
        {canEdit && (
          <aside>
            <TriggerForm />
          </aside>
        )}
      </div>
    </>
  );
}
