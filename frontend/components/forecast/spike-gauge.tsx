/**
 * Spike-probability gauge: a half-dial on the sequential spike scale with a needle.
 * Pure SVG (no canvas), so the value and level word are real text for assistive tech.
 */
import { RISK_LABEL, riskLevel, SPIKE_STEPS } from "@/lib/risk";
import { cn } from "@/lib/utils";

const R = 80;
const CX = 100;
const CY = 96;

function polar(p: number, r = R): [number, number] {
  const a = Math.PI * (1 - p); // 0 → left, 1 → right
  return [CX + r * Math.cos(a), CY - r * Math.sin(a)];
}

function arc(from: number, to: number): string {
  const [x1, y1] = polar(from);
  const [x2, y2] = polar(to);
  return `M ${x1} ${y1} A ${R} ${R} 0 0 1 ${x2} ${y2}`;
}

export function SpikeGauge({
  p,
  horizon,
  className,
}: {
  p: number;
  horizon?: number;
  className?: string;
}) {
  const clamped = Math.min(1, Math.max(0, p));
  const level = RISK_LABEL[riskLevel(clamped)];
  const pct = Math.round(clamped * 100);
  const [nx, ny] = polar(clamped, R - 18);
  const title = `Spike probability${horizon ? ` within ${horizon} month${horizon > 1 ? "s" : ""}` : ""}`;
  return (
    <figure
      className={cn("flex flex-col items-center", className)}
      aria-label={`${title}: ${pct}%, ${level.toLowerCase()} risk`}
    >
      <svg viewBox="0 0 200 112" className="w-full max-w-[220px]" aria-hidden>
        {SPIKE_STEPS.map((s) => (
          <path
            key={s.from}
            d={arc(s.from, Math.min(1, s.to))}
            stroke={s.color}
            strokeWidth={16}
            fill="none"
          />
        ))}
        {/* 2px surface gaps between steps */}
        {SPIKE_STEPS.slice(1).map((s) => {
          const [x1, y1] = polar(s.from, R - 9);
          const [x2, y2] = polar(s.from, R + 9);
          return (
            <line
              key={s.from}
              x1={x1}
              y1={y1}
              x2={x2}
              y2={y2}
              stroke="var(--fg-card)"
              strokeWidth={2}
            />
          );
        })}
        <line
          x1={CX}
          y1={CY}
          x2={nx}
          y2={ny}
          stroke="var(--fg-text)"
          strokeWidth={3}
          strokeLinecap="round"
        />
        <circle cx={CX} cy={CY} r={6} fill="var(--fg-text)" />
      </svg>
      <figcaption className="-mt-1 text-center">
        <span
          className="text-ink block font-serif text-3xl font-semibold tabular-nums"
          data-testid="gauge-value"
        >
          {pct}%
        </span>
        <span className="text-muted text-sm font-medium">
          {level} risk · {title.toLowerCase()}
        </span>
      </figcaption>
    </figure>
  );
}
