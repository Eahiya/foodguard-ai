"use client";

/** TanStack Query hooks over the typed client. Query keys start with the resource name. */
import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api, unwrap } from "./client";

export const useCommodities = () =>
  useQuery({
    queryKey: ["commodities"],
    queryFn: () => unwrap(api.GET("/api/v1/commodities")),
    staleTime: 10 * 60_000,
  });

export const useCountries = (withData = true) =>
  useQuery({
    queryKey: ["countries", withData],
    queryFn: () =>
      unwrap(api.GET("/api/v1/countries", { params: { query: { with_data: withData } } })),
    staleTime: 10 * 60_000,
  });

export const useOverview = (commodity: string, horizon: number, month?: string) =>
  useQuery({
    queryKey: ["overview", commodity, horizon, month ?? null],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/overview", {
          params: { query: { commodity, horizon, ...(month ? { month } : {}) } },
        }),
      ),
    placeholderData: keepPreviousData,
  });

export const useSeries = (iso3: string, commodity: string, start?: string) =>
  useQuery({
    queryKey: ["series", iso3, commodity, start ?? null],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/series/{iso3}/{commodity}", {
          params: { path: { iso3, commodity }, query: start ? { start } : {} },
        }),
      ),
    enabled: !!iso3 && !!commodity,
  });

export const useForecasts = (iso3: string, commodity: string) =>
  useQuery({
    queryKey: ["forecasts", iso3, commodity],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/forecasts/{iso3}/{commodity}", { params: { path: { iso3, commodity } } }),
      ),
    enabled: !!iso3 && !!commodity,
  });

export const useExplanation = (forecastId: number | undefined) =>
  useQuery({
    queryKey: ["explanation", forecastId],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/explanations/{forecast_id}", {
          params: { path: { forecast_id: forecastId as number } },
        }),
      ),
    enabled: forecastId !== undefined,
  });

export const useDrivers = (iso3: string, months = 36) =>
  useQuery({
    queryKey: ["drivers", iso3, months],
    queryFn: () =>
      unwrap(api.GET("/api/v1/drivers/{iso3}", { params: { path: { iso3 }, query: { months } } })),
    enabled: !!iso3,
  });

export const useIks = (iso3: string) =>
  useQuery({
    queryKey: ["iks", iso3],
    queryFn: () => unwrap(api.GET("/api/v1/iks/{iso3}", { params: { path: { iso3 } } })),
    enabled: !!iso3,
  });

export const useModels = () =>
  useQuery({ queryKey: ["models"], queryFn: () => unwrap(api.GET("/api/v1/models")) });

export const useModelMetrics = (version: string | undefined) =>
  useQuery({
    queryKey: ["model-metrics", version],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/models/{version}/metrics", {
          params: { path: { version: version as string } },
        }),
      ),
    enabled: !!version,
  });

export const useDataStatus = () =>
  useQuery({ queryKey: ["data-status"], queryFn: () => unwrap(api.GET("/api/v1/data/status")) });

export const useAlerts = (unreadOnly: boolean, limit = 50, offset = 0, enabled = true) =>
  useQuery({
    queryKey: ["alerts", { unreadOnly, limit, offset }],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/alerts", {
          params: { query: { unread_only: unreadOnly, limit, offset } },
        }),
      ),
    enabled,
  });

export const useAlertRules = () =>
  useQuery({ queryKey: ["alert-rules"], queryFn: () => unwrap(api.GET("/api/v1/alert-rules")) });

export const useUsers = (q: string, limit = 50, offset = 0) =>
  useQuery({
    queryKey: ["users", q, limit, offset],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/users", { params: { query: { limit, offset, ...(q ? { q } : {}) } } }),
      ),
    placeholderData: keepPreviousData,
  });

export const useAuditLog = (limit = 25, offset = 0) =>
  useQuery({
    queryKey: ["audit-log", limit, offset],
    queryFn: () => unwrap(api.GET("/api/v1/audit-log", { params: { query: { limit, offset } } })),
    placeholderData: keepPreviousData,
  });

export const useJobs = (poll: boolean) =>
  useQuery({
    queryKey: ["jobs"],
    queryFn: () => unwrap(api.GET("/api/v1/jobs")),
    refetchInterval: poll ? 3000 : false,
  });

/** Admin system status; refreshed every 30 s while the page is open. */
export const useSystemStatus = () =>
  useQuery({
    queryKey: ["system-status"],
    queryFn: () => unwrap(api.GET("/api/v1/system/status")),
    refetchInterval: 30_000,
  });

export const useReplays = (filters: { iso3?: string; commodity?: string }) =>
  useQuery({
    queryKey: ["replays", filters.iso3 ?? null, filters.commodity ?? null],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/replays", {
          params: {
            query: {
              ...(filters.iso3 ? { iso3: filters.iso3 } : {}),
              ...(filters.commodity ? { commodity: filters.commodity } : {}),
            },
          },
        }),
      ),
    placeholderData: keepPreviousData,
  });

export const useReplay = (episodeId: number | undefined) =>
  useQuery({
    queryKey: ["replay", episodeId],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/replays/{episode_id}", {
          params: { path: { episode_id: episodeId as number } },
        }),
      ),
    enabled: episodeId !== undefined,
  });

export const useChanges = () =>
  useQuery({
    queryKey: ["changes"],
    queryFn: () => unwrap(api.GET("/api/v1/changes")),
  });

export const useTrackRecord = (filters: { iso3?: string; commodity?: string }) =>
  useQuery({
    queryKey: ["track-record", filters.iso3 ?? null, filters.commodity ?? null],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/track-record", {
          params: {
            query: {
              ...(filters.iso3 ? { iso3: filters.iso3 } : {}),
              ...(filters.commodity ? { commodity: filters.commodity } : {}),
            },
          },
        }),
      ),
  });

/** ``items`` is "rice:30,vegetable_oil:2"; nothing is fetched while it is empty. */
export const useBasket = (iso3: string, items: string) =>
  useQuery({
    queryKey: ["basket", iso3, items],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/basket/{iso3}", {
          params: { path: { iso3 }, query: { items } },
        }),
      ),
    enabled: items.length > 0,
  });

export const useTriggers = (iso3 = "") =>
  useQuery({
    queryKey: ["triggers", iso3],
    queryFn: () => unwrap(api.GET("/api/v1/triggers", { params: { query: iso3 ? { iso3 } : {} } })),
  });

export const useExposure = (horizon: number, threshold: number) =>
  useQuery({
    queryKey: ["exposure", horizon, threshold],
    queryFn: () =>
      unwrap(api.GET("/api/v1/exposure", { params: { query: { horizon, threshold } } })),
  });

export const useMarkets = (iso3: string, commodity: string) =>
  useQuery({
    queryKey: ["markets", iso3, commodity],
    queryFn: () =>
      unwrap(
        api.GET("/api/v1/markets/{iso3}", {
          params: { path: { iso3 }, query: { commodity } },
        }),
      ),
  });

export const useDrift = () =>
  useQuery({ queryKey: ["drift"], queryFn: () => unwrap(api.GET("/api/v1/models/drift")) });

export const useFeedback = (params: { iso3?: string; include_resolved?: boolean } = {}) =>
  useQuery({
    queryKey: ["feedback", params],
    queryFn: () => unwrap(api.GET("/api/v1/feedback", { params: { query: params } })),
  });

export const useBrief = (iso3: string, lang: "en" | "fr" | "es" | "bn") =>
  useQuery({
    queryKey: ["brief", iso3, lang],
    queryFn: () =>
      unwrap(api.GET("/api/v1/brief/{iso3}", { params: { path: { iso3 }, query: { lang } } })),
  });
