import type { Verdict } from "@/lib/api/types";

/** The five verdicts, in the order the form offers them. */
export const VERDICTS: { value: Verdict; label: string; help: string }[] = [
  {
    value: "useful",
    label: "Useful",
    help: "The forecast matched what I see or helped a decision",
  },
  { value: "too_high", label: "Too high", help: "Prices are likely to stay lower than this" },
  { value: "too_low", label: "Too low", help: "Prices are likely to go higher than this" },
  {
    value: "missing_context",
    label: "Missing context",
    help: "Something the model can't see matters here (a policy, a harvest, an event)",
  },
  { value: "data_problem", label: "Data problem", help: "A price or input looks wrong" },
];

export const verdictLabel = (v: Verdict) => VERDICTS.find((x) => x.value === v)?.label ?? v;
