"use client";

import { AlertTriangle, ShoppingBasket } from "lucide-react";
import * as React from "react";

import { Provenance } from "@/components/forecast/provenance";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { EmptyState, ErrorState, LoadingBlock } from "@/components/ui/states";
import { Table, Td, Th } from "@/components/ui/table";
import { useBasket } from "@/lib/api/hooks";
import type { Basket } from "@/lib/api/types";
import { formatChange, formatMonth, formatNumber } from "@/lib/format";
import { commodityLabel } from "@/lib/risk";

type Quantities = Record<string, string>;

const storageKey = (iso3: string) => `foodguard:basket:${iso3}`;

/** "rice:30,vegetable_oil:2" from the filled-in quantities (blank and zero lines dropped). */
export function basketItems(q: Quantities): string {
  return Object.entries(q)
    .filter(([, v]) => v.trim() !== "" && Number(v) > 0)
    .map(([c, v]) => `${c}:${Number(v)}`)
    .join(",");
}

function money(v: number | null | undefined, currency: string | null | undefined) {
  if (v == null) return "—";
  const n = v.toLocaleString("en-GB", { maximumFractionDigits: v >= 100 ? 0 : 2 });
  return currency ? `${n} ${currency}` : n;
}

function range(t: Record<string, number> | undefined, currency: string | null | undefined) {
  if (!t) return "—";
  return `${money(t.p50, currency)} (${money(t.p10, null)}–${money(t.p90, null)})`;
}

function Result({ data }: { data: Basket }) {
  const cur = data.currency;
  const h3 = data.forecast["3"];
  const h1 = data.forecast["1"];
  const missing = data.lines.filter((l) => l.missing);
  return (
    <div className="space-y-4">
      {data.cost_now != null && (
        <p className="text-ink text-lg">
          This basket costs <strong className="tabular-nums">{money(data.cost_now, cur)}</strong> a
          month now.
          {h3 && (
            <>
              {" "}
              In 3 months: most likely{" "}
              <strong className="tabular-nums">{money(h3.p50, cur)}</strong> (
              {formatChange(h3.change)}), between {money(h3.p10, cur)} and {money(h3.p90, cur)}.
            </>
          )}
        </p>
      )}
      {missing.length > 0 && (
        <p className="bg-amber/15 text-ink flex gap-2 rounded-lg p-3 text-sm">
          <AlertTriangle className="text-amber-dark mt-0.5 size-4 shrink-0" aria-hidden />
          <span>
            Not included in the totals:{" "}
            {missing.map((l) => `${commodityLabel(l.commodity)} (${l.missing})`).join("; ")}.
          </span>
        </p>
      )}
      <div className="overflow-x-auto">
        <Table caption="Monthly basket cost by item">
          <thead>
            <tr>
              <Th>Item</Th>
              <Th>Per month</Th>
              <Th>Latest price</Th>
              <Th>Cost now</Th>
              <Th>In 1 month (80% range)</Th>
              <Th>In 3 months (80% range)</Th>
            </tr>
          </thead>
          <tbody>
            {data.lines.map((l) => (
              <tr key={l.commodity}>
                <Td>{commodityLabel(l.commodity)}</Td>
                <Td className="tabular-nums">
                  {formatNumber(l.quantity, 2)} {l.unit?.toLowerCase() ?? ""}
                </Td>
                <Td className="tabular-nums">
                  {l.price == null ? (
                    "—"
                  ) : (
                    <>
                      {formatNumber(l.price, 2)}{" "}
                      <span className="text-muted">({formatMonth(l.price_month)})</span>
                    </>
                  )}
                </Td>
                <Td className="tabular-nums">{money(l.cost_now, null)}</Td>
                <Td className="tabular-nums">{range(l.forecast["1"], null)}</Td>
                <Td className="tabular-nums">{range(l.forecast["3"], null)}</Td>
              </tr>
            ))}
            <tr className="font-semibold">
              <Td>Total{cur ? ` (${cur})` : ""}</Td>
              <Td />
              <Td />
              <Td className="tabular-nums">{money(data.cost_now, null)}</Td>
              <Td className="tabular-nums">{range(h1, null)}</Td>
              <Td className="tabular-nums">{range(h3, null)}</Td>
            </tr>
          </tbody>
        </Table>
      </div>
      <p className="text-muted text-xs">
        Totals add each item&rsquo;s 10th, 50th and 90th percentile, as if all prices moved
        together, so the total range is on the wide side.
        {!data.complete && " The totals leave out the items listed above."}
      </p>
      <Provenance
        modelVersion={data.model_version}
        dataAsOf={data.data_as_of}
        isDemo={data.is_demo}
      />
    </div>
  );
}

export function BasketCard({ iso3, commodities }: { iso3: string; commodities: string[] }) {
  const [quantities, setQuantities] = React.useState<Quantities>({});
  const [items, setItems] = React.useState("");
  const basket = useBasket(iso3, items);

  // Remember the household's quantities per country in this browser only.
  React.useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey(iso3)) ?? "{}") as Quantities;
      setQuantities(saved);
      setItems(basketItems(saved));
    } catch {
      setQuantities({});
    }
  }, [iso3]);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const next = basketItems(quantities);
    localStorage.setItem(storageKey(iso3), JSON.stringify(quantities));
    setItems(next);
  }

  return (
    <Card>
      <CardHeader
        icon={ShoppingBasket}
        title="Household food basket"
        description="Enter what a household buys in a month, for example from the WFP minimum expenditure basket for this country, in the units the prices use (usually kg or litres). FoodGuard prices it now and over the next 3 months. The quantities stay in this browser."
      />
      <CardBody className="space-y-5">
        <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
          {commodities.map((c) => (
            <Field key={c} label={`${commodityLabel(c)} per month`} htmlFor={`basket-${c}`}>
              <Input
                id={`basket-${c}`}
                type="number"
                inputMode="decimal"
                min={0}
                max={10000}
                step="any"
                className="w-36"
                value={quantities[c] ?? ""}
                onChange={(e) => setQuantities((q) => ({ ...q, [c]: e.target.value }))}
              />
            </Field>
          ))}
          <Button type="submit" disabled={basketItems(quantities) === ""}>
            Price this basket
          </Button>
        </form>
        {items === "" ? (
          <EmptyState title="No basket yet">
            Fill in at least one quantity. FoodGuard does not assume a basket for you.
          </EmptyState>
        ) : basket.isPending ? (
          <LoadingBlock />
        ) : basket.isError ? (
          <ErrorState error={basket.error} onRetry={() => void basket.refetch()} />
        ) : (
          <Result data={basket.data} />
        )}
      </CardBody>
    </Card>
  );
}
