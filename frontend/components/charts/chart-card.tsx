"use client";

import { Download, Table2 } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, type IconTone } from "@/components/ui/card";
import { Table, Td, Th } from "@/components/ui/table";
import type { ChartTheme } from "@/lib/chart-theme";
import type { EChartsOption } from "@/lib/echarts";

import { EChart, type EChartHandle } from "./echart";

export interface DataTable {
  columns: string[];
  rows: (string | number | null)[][];
}

function slug(s: string) {
  return s
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/(^-|-$)/g, "");
}

/**
 * A chart in a card, with a "View data" table toggle and a PNG export. Pass `option` for
 * an ECharts chart, or `children` plus `toPng` for anything else (the map).
 */
export function ChartCard({
  title,
  description,
  icon,
  iconTone,
  label,
  option,
  height,
  table,
  toPng,
  children,
  footer,
  action,
  onEvents,
  className,
}: {
  title: string;
  description?: React.ReactNode;
  icon?: LucideIcon;
  iconTone?: IconTone;
  label: string;
  option?: (t: ChartTheme) => EChartsOption;
  height?: number;
  table: DataTable;
  toPng?: () => string | null;
  children?: React.ReactNode;
  footer?: React.ReactNode;
  action?: React.ReactNode;
  onEvents?: Record<string, (params: unknown) => void>;
  className?: string;
}) {
  const [showTable, setShowTable] = React.useState(false);
  const chart = React.useRef<EChartHandle>(null);
  const tableId = React.useId();

  function exportPng() {
    const url = toPng ? toPng() : chart.current?.toPng();
    if (!url) return;
    const a = document.createElement("a");
    a.href = url;
    a.download = `foodguard-${slug(title)}.png`;
    a.click();
  }

  return (
    <Card className={className}>
      <CardHeader
        title={title}
        description={description}
        icon={icon}
        iconTone={iconTone}
        action={
          <div className="flex items-center gap-1">
            {action}
            <Button
              variant="ghost"
              size="sm"
              aria-expanded={showTable}
              aria-controls={tableId}
              onClick={() => setShowTable((v) => !v)}
            >
              <Table2 />{" "}
              <span className="hidden sm:inline">{showTable ? "Hide data" : "View data"}</span>
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={exportPng}
              aria-label={`Export “${title}” as PNG`}
            >
              <Download /> <span className="hidden sm:inline">PNG</span>
            </Button>
          </div>
        }
      />
      <CardBody>
        {option ? (
          <EChart ref={chart} option={option} label={label} height={height} onEvents={onEvents} />
        ) : (
          children
        )}
        <div
          id={tableId}
          hidden={!showTable}
          className="border-line mt-4 max-h-80 overflow-auto rounded-lg border"
        >
          {showTable && (
            <Table caption={`${title}: data`}>
              <thead className="bg-card sticky top-0">
                <tr>
                  {table.columns.map((c) => (
                    <Th key={c}>{c}</Th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {table.rows.map((r, i) => (
                  <tr key={i}>
                    {r.map((v, j) => (
                      <Td key={j} className="tabular-nums">
                        {v ?? "—"}
                      </Td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </div>
        {footer && <div className="text-muted mt-3 text-xs">{footer}</div>}
      </CardBody>
    </Card>
  );
}
