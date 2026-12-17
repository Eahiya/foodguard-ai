/**
 * Risk badges. Colour always comes with a text label, so the band is never conveyed by
 * colour alone (WCAG 1.4.1). "Normal" uses dark leaf so white text meets 4.5:1 (white on
 * leaf green is only 4.41:1); amber fills carry dark text.
 */
import { cn } from "@/lib/utils";
import { RISK_LABEL, riskLevel, spikeColor, onSpikeColor, type AlpsBand } from "@/lib/risk";

export type { AlpsBand };

const BAND_STYLES: Record<AlpsBand, { label: string; className: string }> = {
  normal: { label: "Normal", className: "bg-leaf-dark text-white" },
  stress: { label: "Stress", className: "bg-risk-stress text-on-amber" },
  alert: { label: "Alert", className: "bg-risk-alert text-on-amber" },
  crisis: { label: "Crisis", className: "bg-risk-crisis text-white" },
};

export function RiskBadge({
  band,
  className,
  prefix,
}: {
  band: AlpsBand | string | null | undefined;
  className?: string;
  prefix?: string;
}) {
  const style = band ? BAND_STYLES[band as AlpsBand] : undefined;
  const label = style?.label ?? "No band";
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap",
        style?.className ?? "border-line text-muted border",
        className,
      )}
      aria-label={`Risk band: ${label}`}
    >
      {prefix ? `${prefix} ${label}` : label}
    </span>
  );
}

/** Spike probability with its level word, on the sequential spike scale. */
export function SpikeChip({ p, className }: { p: number; className?: string }) {
  const level = RISK_LABEL[riskLevel(p)];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap tabular-nums",
        className,
      )}
      style={{ background: spikeColor(p), color: onSpikeColor(p) }}
      aria-label={`Spike probability ${Math.round(p * 100)}%, ${level.toLowerCase()} risk`}
    >
      {Math.round(p * 100)}% · {level}
    </span>
  );
}
