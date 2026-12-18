/** Friendly names for the generated OpenAPI types (`npm run gen:api`). */
import type { components } from "./schema";

type S = components["schemas"];
export type User = S["UserOut"];
export type Session = S["SessionOut"];
export type Summary = S["SummaryOut"];
export type Country = S["CountryOut"];
export type Commodity = S["CommodityOut"];
export type Overview = S["OverviewOut"];
export type OverviewItem = S["OverviewItem"];
export type Series = S["SeriesOut"];
export type SeriesPoint = S["SeriesPoint"];
export type Forecast = S["ForecastOut"];
export type Forecasts = S["ForecastsOut"];
export type Explanation = S["ExplanationOut"];
export type Drivers = S["DriversOut"];
export type Iks = S["IksOut"];
export type ModelSummary = S["ModelSummary"];
export type ModelMetrics = S["ModelMetricsOut"];
export type DataStatus = S["DataStatusOut"];
export type Alert = S["AlertOut"];
export type AlertsPage = S["AlertsPage"];
export type AlertRule = S["AlertRuleOut"];
export type AlertRuleIn = S["AlertRuleIn"];
export type Job = S["JobOut"];
export type SystemStatus = S["SystemStatusOut"];
export type AuditEntry = S["AuditLogOut"];
export type WhatIfRequest = S["WhatIfRequest"];
export type WhatIfResponse = S["WhatIfResponse"];
export type ScenarioForecast = S["ScenarioForecast"];
export type Adjustments = S["Adjustments"];
export type Replays = S["ReplaysOut"];
export type ReplayEpisode = S["ReplayEpisodeOut"];
export type ReplayEpisodeDetail = S["ReplayEpisodeDetail"];
export type ReplayPathPoint = S["ReplayPathPoint"];

export type Role = "viewer" | "analyst" | "admin";

/** One SHAP contribution as the API stores it (`shap.price.top[]`, `shap.spike.top[]`). */
export interface ShapItem {
  feature: string;
  family: string;
  value: number | null;
  shap: number;
}

export interface ShapBlock {
  top: ShapItem[];
  base: number;
  output: number;
  units: string;
  probability?: number;
}

export interface ShapPayload {
  price: ShapBlock;
  spike: ShapBlock;
}

export type Grouped = { price: Record<string, number>; spike: Record<string, number> };
export type TrackRecord = S["TrackRecordOut"];
export type Changes = S["ChangesOut"];
export type TrackRecordItem = S["TrackRecordItem"];
export type TrackHorizon = S["TrackHorizon"];
export type Basket = S["BasketOut"];
export type BasketLine = S["BasketLine"];
export type Trigger = S["TriggerOut"];
export type TriggerIn = S["TriggerIn"];
export type Triggers = S["TriggersOut"];
export type Exposure = S["ExposureOut"];
export type Markets = S["MarketsOut"];
export type MarketRow = S["MarketRow"];
export type Drift = S["DriftOut"];
export type Feedback = S["FeedbackOut"];
export type FeedbackList = S["FeedbackListOut"];
export type Verdict = S["FeedbackIn"]["verdict"];
export type Brief = S["BriefOut"];
