/** jsdom has no canvas: replace the ECharts React wrapper with a div that records the option. */
import * as React from "react";
import { vi } from "vitest";

export const lastOptions: unknown[] = [];

vi.mock("echarts-for-react/lib/core", () => ({
  default: React.forwardRef(function MockECharts({ option }: { option: unknown }, ref) {
    React.useImperativeHandle(ref, () => ({
      getEchartsInstance: () => ({ getDataURL: () => "data:image/png;base64," }),
    }));
    lastOptions.push(option);
    return <div data-testid="echart" />;
  }),
}));
