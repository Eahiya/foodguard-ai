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
        <span id={`${id}-label`} className="text-ink text-sm font-medium">
          {label}
        </span>
        <output htmlFor={id} className="text-ink font-mono text-sm tabular-nums">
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
        className="relative flex h-6 w-full touch-none items-center select-none"
      >
        <S.Track className="bg-line relative h-1.5 grow rounded-full">
          <S.Range className="bg-navy absolute h-full rounded-full dark:bg-[#6fa8ec]" />
        </S.Track>
        <S.Thumb
          aria-labelledby={`${id}-label`}
          aria-valuetext={format(value)}
          className="border-navy block size-5 rounded-full border-2 bg-white shadow dark:border-[#6fa8ec]"
        />
      </S.Root>
      <div className="text-muted flex justify-between text-xs" aria-hidden>
        <span>{format(min)}</span>
        <span>{format(max)}</span>
      </div>
    </div>
  );
}
