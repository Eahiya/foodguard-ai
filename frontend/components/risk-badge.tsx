/**
 * ALPS risk badge. Colour always comes with a text label, so the band is never
 * conveyed by colour alone (WCAG 1.4.1). "Normal" uses dark leaf so white text
 * meets 4.5:1 (white on leaf green is only 4.41:1).
 */
export type AlpsBand = "normal" | "stress" | "alert" | "crisis";

const BAND_STYLES: Record<AlpsBand, { label: string; className: string }> = {
  normal: { label: "Normal", className: "bg-leaf-dark text-white" },
  stress: { label: "Stress", className: "bg-risk-stress text-on-amber" },
  alert: { label: "Alert", className: "bg-risk-alert text-on-amber" },
  crisis: { label: "Crisis", className: "bg-risk-crisis text-white" },
};

export function RiskBadge({ band }: { band: AlpsBand }) {
  const { label, className } = BAND_STYLES[band];
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${className}`}
      aria-label={`Risk band: ${label}`}
    >
      {label}
    </span>
  );
}
