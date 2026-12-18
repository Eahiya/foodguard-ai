"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  DownloadCloud,
  RefreshCw,
  ScrollText,
  Search,
  Users,
  Workflow,
} from "lucide-react";
import * as React from "react";

import { useAuth } from "@/components/auth/auth-provider";
import { RequireAuth } from "@/components/auth/require-auth";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form";
import { EmptyState, ErrorState, QueryState } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { api, unwrap } from "@/lib/api/client";
import { useAuditLog, useJobs, useSystemStatus, useUsers } from "@/lib/api/hooks";
import type { Job, Role, SystemStatus, User } from "@/lib/api/types";
import { formatDateTime, formatMonth, formatPct } from "@/lib/format";

const ROLES: Role[] = ["viewer", "analyst", "admin"];
const RUNNING = new Set(["PENDING", "STARTED", "PROGRESS", "RETRY"]);
const STALE_MS = 30 * 60_000;

/** Celery reports unknown tasks as PENDING too, so a job no worker has picked up for 30 minutes is shown as stale. */
function isStale(job: Job) {
  return (
    job.state === "PENDING" &&
    !!job.requested_at &&
    Date.now() - new Date(job.requested_at).getTime() > STALE_MS
  );
}
const isRunning = (job: Job) => RUNNING.has(job.state) && !isStale(job);

function Pager({
  total,
  limit,
  offset,
  onChange,
  label,
}: {
  total: number;
  limit: number;
  offset: number;
  onChange: (o: number) => void;
  label: string;
}) {
  if (total <= limit) return null;
  return (
    <nav aria-label={label} className="mt-4 flex items-center justify-between text-sm">
      <Button
        variant="secondary"
        size="sm"
        disabled={offset === 0}
        onClick={() => onChange(Math.max(0, offset - limit))}
      >
        Previous
      </Button>
      <span className="text-muted">
        {offset + 1}–{Math.min(total, offset + limit)} of {total}
      </span>
      <Button
        variant="secondary"
        size="sm"
        disabled={offset + limit >= total}
        onClick={() => onChange(offset + limit)}
      >
        Next
      </Button>
    </nav>
  );
}

function UsersCard() {
  const qc = useQueryClient();
  const { user: me } = useAuth();
  const [search, setSearch] = React.useState("");
  const [q, setQ] = React.useState("");
  const [offset, setOffset] = React.useState(0);
  const users = useUsers(q, 20, offset);
  const update = useMutation({
    mutationFn: ({ id, body }: { id: number; body: { role?: Role; is_active?: boolean } }) =>
      unwrap(api.PATCH("/api/v1/users/{user_id}", { params: { path: { user_id: id } }, body })),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["users"] });
      void qc.invalidateQueries({ queryKey: ["audit-log"] });
    },
  });
  React.useEffect(() => {
    const t = setTimeout(() => {
      setQ(search.trim());
      setOffset(0);
    }, 300);
    return () => clearTimeout(t);
  }, [search]);

  return (
    <Card>
      <CardHeader
        icon={Users}
        title="Users and roles"
        description="Viewers read forecasts; analysts also use alerts, what-if and CSV export; admins manage users, jobs and models."
        action={
          <div className="relative">
            <Search
              aria-hidden
              className="text-muted pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2"
            />
            <Input
              aria-label="Search users by email or name"
              placeholder="Search users"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-56 pl-8"
            />
          </div>
        }
      />
      <CardBody>
        {update.isError && <ErrorState error={update.error} />}
        <QueryState
          query={users}
          isEmpty={(d) => d.items.length === 0}
          empty={<EmptyState title="No users match" />}
        >
          {(d) => (
            <>
              <Table caption="Users">
                <thead>
                  <tr>
                    <Th>User</Th>
                    <Th>Role</Th>
                    <Th>Status</Th>
                    <Th className="hidden md:table-cell">Last sign-in</Th>
                  </tr>
                </thead>
                <tbody>
                  {d.items.map((u: User) => {
                    const self = u.id === me?.id;
                    return (
                      <tr key={u.id}>
                        <Td>
                          <p className="text-ink font-medium">{u.full_name || "—"}</p>
                          <p className="text-muted text-xs">{u.email}</p>
                        </Td>
                        <Td>
                          <Select
                            aria-label={`Role for ${u.email}`}
                            value={u.role}
                            disabled={self || update.isPending}
                            title={self ? "You cannot change your own role" : undefined}
                            onChange={(e) =>
                              update.mutate({ id: u.id, body: { role: e.target.value as Role } })
                            }
                          >
                            {ROLES.map((r) => (
                              <option key={r} value={r}>
                                {r[0].toUpperCase() + r.slice(1)}
                              </option>
                            ))}
                          </Select>
                        </Td>
                        <Td>
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge tone={u.is_active ? "leaf" : "outline"}>
                              {u.is_active ? "Active" : "Disabled"}
                            </Badge>
                            {!self && (
                              <Button
                                variant="ghost"
                                size="sm"
                                disabled={update.isPending}
                                onClick={() =>
                                  update.mutate({ id: u.id, body: { is_active: !u.is_active } })
                                }
                                aria-label={`${u.is_active ? "Disable" : "Enable"} ${u.email}`}
                              >
                                {u.is_active ? "Disable" : "Enable"}
                              </Button>
                            )}
                          </div>
                        </Td>
                        <Td className="text-muted hidden md:table-cell">
                          {u.last_login_at ? formatDateTime(u.last_login_at) : "never"}
                        </Td>
                      </tr>
                    );
                  })}
                </tbody>
              </Table>
              <Pager
                total={d.total}
                limit={d.limit}
                offset={d.offset}
                onChange={setOffset}
                label="User pages"
              />
            </>
          )}
        </QueryState>
      </CardBody>
    </Card>
  );
}

function JobProgress({ job }: { job: Job }) {
  const p = job.progress as { step?: number; steps?: number; name?: string } | null;
  const running = isRunning(job);
  const stale = isStale(job);
  const pct = p?.steps ? Math.round(((p.step ?? 0) / p.steps) * 100) : running ? 5 : 100;
  const tone =
    job.state === "SUCCESS"
      ? "leaf"
      : job.state === "FAILURE"
        ? "crimson"
        : running
          ? "amber"
          : "outline";
  const stateLabel = stale ? "not picked up" : job.state.toLowerCase();
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-ink font-medium capitalize">{job.kind ?? "job"}</span>
        <Badge tone={tone}>{stateLabel}</Badge>
        <span className="text-muted text-xs">
          {job.requested_at ? formatDateTime(job.requested_at) : ""}
        </span>
      </div>
      {running && (
        <div className="mt-2">
          <div
            role="progressbar"
            aria-label={`${job.kind ?? "Job"} progress`}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={pct}
            aria-valuetext={
              p?.name ? `Step ${p.step} of ${p.steps}: ${p.name}` : "Waiting for a worker"
            }
            className="bg-navy/10 h-2 overflow-hidden rounded-full dark:bg-white/10"
          >
            <div
              className="bg-navy h-full rounded-full transition-[width] dark:bg-[#6fa8ec]"
              style={{ width: `${pct}%` }}
            />
          </div>
          <p className="text-muted mt-1 text-xs">
            {p?.name ? `Step ${p.step} of ${p.steps}: ${p.name}` : "Waiting for a worker…"}
          </p>
        </div>
      )}
      {stale && (
        <p className="text-muted mt-1 text-xs">
          No worker started this job. Check that the worker service is running.
        </p>
      )}
      {job.error && <p className="text-crimson mt-1 text-sm dark:text-[#f08a80]">{job.error}</p>}
    </li>
  );
}

function JobsCard() {
  const qc = useQueryClient();
  const [poll, setPoll] = React.useState(false);
  const jobs = useJobs(poll);
  const anyRunning = (jobs.data ?? []).some(isRunning);
  React.useEffect(() => setPoll(anyRunning), [anyRunning]);
  const done = () => {
    setPoll(true);
    void qc.invalidateQueries({ queryKey: ["jobs"] });
    void qc.invalidateQueries({ queryKey: ["audit-log"] });
  };
  const ingest = useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/jobs/ingest")),
    onSuccess: done,
  });
  const retrain = useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/jobs/retrain", { body: null })),
    onSuccess: done,
  });
  const err = ingest.error ?? retrain.error;
  return (
    <Card>
      <CardHeader
        icon={Workflow}
        title="Jobs"
        description="Ingest refreshes the data; retrain rebuilds features, trains, evaluates and publishes forecasts. Both run on the worker."
      />
      <CardBody className="space-y-4">
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => ingest.mutate()} disabled={ingest.isPending || anyRunning}>
            <DownloadCloud /> Run ingest
          </Button>
          <Button
            variant="secondary"
            onClick={() =>
              window.confirm("Retrain all models? This takes several minutes.") && retrain.mutate()
            }
            disabled={retrain.isPending || anyRunning}
          >
            <RefreshCw /> Retrain models
          </Button>
        </div>
        {anyRunning && (
          <p className="text-muted text-sm">
            A job is running; new jobs can start when it finishes.
          </p>
        )}
        {err && <ErrorState error={err} />}
        <QueryState
          query={jobs}
          isEmpty={(d) => d.length === 0}
          empty={<EmptyState title="No jobs yet" />}
        >
          {(list) => (
            <ul className="divide-line divide-y" aria-live="polite">
              {list.map((j) => (
                <JobProgress key={j.id} job={j} />
              ))}
            </ul>
          )}
        </QueryState>
      </CardBody>
    </Card>
  );
}

function AuditCard() {
  const [offset, setOffset] = React.useState(0);
  const log = useAuditLog(15, offset);
  return (
    <Card>
      <CardHeader
        icon={ScrollText}
        title="Audit log"
        description="Every admin action, newest first."
      />
      <CardBody>
        <QueryState
          query={log}
          isEmpty={(d) => d.items.length === 0}
          empty={<EmptyState title="No admin actions yet" />}
        >
          {(d) => (
            <>
              <Table caption="Audit log">
                <thead>
                  <tr>
                    <Th>When</Th>
                    <Th>Who</Th>
                    <Th>Action</Th>
                    <Th className="hidden md:table-cell">Target</Th>
                    <Th className="hidden lg:table-cell">Details</Th>
                  </tr>
                </thead>
                <tbody>
                  {d.items.map((a) => (
                    <tr key={a.id}>
                      <Td className="whitespace-nowrap">{formatDateTime(a.created_at)}</Td>
                      <Td>{a.user_email ?? "system"}</Td>
                      <Td>
                        <code className="text-xs">{a.action}</code>
                      </Td>
                      <Td className="hidden md:table-cell">{a.target}</Td>
                      <Td
                        className="text-muted hidden max-w-xs truncate text-xs lg:table-cell"
                        title={JSON.stringify(a.details)}
                      >
                        {Object.entries(a.details)
                          .map(
                            ([k, v]) =>
                              `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`,
                          )
                          .join(", ")}
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
              <Pager
                total={d.total}
                limit={d.limit}
                offset={d.offset}
                onChange={setOffset}
                label="Audit log pages"
              />
            </>
          )}
        </QueryState>
      </CardBody>
    </Card>
  );
}

function Stat({ label, value, note }: { label: string; value: React.ReactNode; note?: string }) {
  return (
    <div className="border-line rounded-lg border p-3 sm:p-4">
      <p className="text-muted text-xs font-medium tracking-wide uppercase">{label}</p>
      <p className="text-ink mt-1 text-lg font-semibold tabular-nums">{value}</p>
      {note && <p className="text-muted mt-0.5 text-xs">{note}</p>}
    </div>
  );
}

function SystemCard() {
  const q = useSystemStatus();
  return (
    <Card>
      <CardHeader
        icon={Activity}
        title="System status"
        description="Database, model, data freshness, and this server's requests, errors and response times. Refreshes every 30 seconds."
      />
      <CardBody>
        <QueryState query={q}>
          {(s: SystemStatus) => {
            const r = s.requests;
            const failing = r.server_errors > 0;
            return (
              <div className="space-y-5">
                <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                  <Stat
                    label="Database"
                    value={
                      <Badge tone={s.database === "ok" ? "leaf" : "crimson"}>
                        {s.database === "ok" ? "Connected" : "Unavailable"}
                      </Badge>
                    }
                  />
                  <Stat
                    label="Active model"
                    value={<span className="text-sm break-all">{s.model_version ?? "None"}</span>}
                    note={
                      s.model_published_at
                        ? `Published ${formatDateTime(s.model_published_at)}`
                        : undefined
                    }
                  />
                  <Stat
                    label="Newest data"
                    value={formatMonth(s.latest_data_month)}
                    note={
                      s.last_ingest
                        ? `Last ingest: ${s.last_ingest.source}, ${s.last_ingest.status}, ${formatDateTime(s.last_ingest.finished_at)}`
                        : s.demo_mode
                          ? "Demo Mode: synthetic data"
                          : "No ingestion run yet"
                    }
                  />
                  <Stat
                    label="Server errors"
                    value={
                      <span className={failing ? "text-risk-crisis" : undefined}>
                        {r.server_errors.toLocaleString()} ({formatPct(r.error_rate, 1)})
                      </span>
                    }
                    note={`${r.requests.toLocaleString()} requests, ${r.client_errors.toLocaleString()} client errors`}
                  />
                </div>
                <p className="text-muted text-xs">
                  Request figures cover this server instance (#{r.instance_id}) since{" "}
                  {formatDateTime(r.started_at)}. Hosts that run several instances, such as Vercel,
                  keep separate figures per instance; every request is also in the logs, with its
                  request ID. Version {s.version}
                  {s.git_sha && s.git_sha !== "unknown" ? ` (${s.git_sha.slice(0, 7)})` : ""},{" "}
                  {s.environment}.
                </p>
                <div>
                  <h3 className="text-ink mb-2 text-sm font-semibold">Slowest routes</h3>
                  {r.routes.length === 0 ? (
                    <EmptyState title="No requests recorded yet" />
                  ) : (
                    <Table caption="Response times per route, slowest first (95th percentile)">
                      <thead>
                        <tr>
                          <Th>Route</Th>
                          <Th className="text-right">Requests</Th>
                          <Th className="text-right">Median</Th>
                          <Th className="text-right">95th pct.</Th>
                          <Th className="text-right">Errors</Th>
                        </tr>
                      </thead>
                      <tbody>
                        {r.routes.slice(0, 8).map((x) => (
                          <tr key={x.route}>
                            <Td className="font-mono text-xs break-all">{x.route}</Td>
                            <Td className="text-right tabular-nums">{x.count}</Td>
                            <Td className="text-right tabular-nums">{Math.round(x.p50_ms)} ms</Td>
                            <Td className="text-right tabular-nums">{Math.round(x.p95_ms)} ms</Td>
                            <Td className="text-right tabular-nums">
                              {x.server_errors > 0 ? (
                                <span className="text-risk-crisis">{x.server_errors}</span>
                              ) : (
                                x.server_errors
                              )}
                            </Td>
                          </tr>
                        ))}
                      </tbody>
                    </Table>
                  )}
                </div>
                <div>
                  <h3 className="text-ink mb-2 text-sm font-semibold">Recent server errors</h3>
                  {r.recent_errors.length === 0 ? (
                    <p className="text-muted text-sm">None since this instance started.</p>
                  ) : (
                    <ul className="divide-line divide-y text-sm">
                      {r.recent_errors.map((e) => (
                        <li key={e.request_id + e.at} className="py-2">
                          <p className="text-ink">
                            <span className="font-mono text-xs">{e.route}</span>: {e.status}
                            {e.error ? ` ${e.error}` : ""}
                          </p>
                          <p className="text-muted text-xs">
                            {formatDateTime(e.at)}, request ID{" "}
                            <code className="font-mono select-all">{e.request_id}</code>
                          </p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            );
          }}
        </QueryState>
      </CardBody>
    </Card>
  );
}

export default function AdminPage() {
  return (
    <RequireAuth role="admin">
      <PageHeader
        title="Admin"
        description="System status, background jobs, users and the audit trail."
      />
      <div className="space-y-6">
        <SystemCard />
        <JobsCard />
        <UsersCard />
        <AuditCard />
      </div>
    </RequireAuth>
  );
}
