"use client";

import { Slider as S } from "radix-ui";

import { cn } from "@/lib/utils";

export function Slider({
  id,
  label,
  value,
  onChange,
  min,
  max,
  step,
  format,
  className,
}: {
  id: string;
  label: string;
  value: number;
  onChange: (v: number) => void;
  min: number;
  max: number;
  step: number;
  format: (v: number) => string;
  className?: string;
}) {
  return (
    <div className={cn("space-y-2", className)}>
      <div className="flex items-baseline justify-between gap-2">
        <span id={`${id}-label`} className="text-sm font-medium text-ink">
          {label}
        </span>
        <output htmlFor={id} className="font-mono text-sm tabular-nums text-ink">
          {format(value)}
        </output>
      </div>
      <S.Root
        id={id}
        value={[value]}
        min={min}
        max={max}
        step={step}
        onValueChange={([v]) => onChange(v)}
        className="relative flex h-6 w-full touch-none select-none items-center"
      >
        <S.Track className="relative h-1.5 grow rounded-full bg-line">
          <S.Range className="absolute h-full rounded-full bg-navy dark:bg-[#6fa8ec]" />
        </S.Track>
        <S.Thumb
          aria-labelledby={`${id}-label`}
          aria-valuetext={format(value)}
          className="block size-5 rounded-full border-2 border-navy bg-white shadow dark:border-[#6fa8ec]"
        />
      </S.Root>
      <div className="flex justify-between text-xs text-muted" aria-hidden>
        <span>{format(min)}</span>
        <span>{format(max)}</span>
      </div>
    </div>
  );
}
