"use client";

import { ToggleGroup } from "radix-ui";

import { cn } from "@/lib/utils";

/** Single-choice segmented control (radio-group semantics, arrow-key navigation). */
export function Segmented<T extends string>({
  value,
  onChange,
  options,
  label,
  className,
}: {
  value: T;
  onChange: (v: T) => void;
  options: { value: T; label: string }[];
  label: string;
  className?: string;
}) {
  return (
    <ToggleGroup.Root
      type="single"
      value={value}
      onValueChange={(v) => v && onChange(v as T)}
      aria-label={label}
      className={cn("inline-flex flex-wrap gap-1 rounded-lg border border-line bg-card p-1", className)}
    >
      {options.map((o) => (
        <ToggleGroup.Item
          key={o.value}
          value={o.value}
          className="rounded-md px-3 py-1.5 text-sm font-medium text-muted transition-colors hover:text-ink data-[state=on]:bg-navy data-[state=on]:text-white dark:data-[state=on]:bg-[#2f6fbf]"
        >
          {o.label}
        </ToggleGroup.Item>
      ))}
    </ToggleGroup.Root>
  );
}
