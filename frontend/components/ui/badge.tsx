import * as React from "react";

import { cn } from "@/lib/utils";

const TONES = {
  neutral: "bg-navy/8 text-ink border-line",
  navy: "bg-navy text-white border-transparent",
  leaf: "bg-leaf-dark text-white border-transparent",
  amber: "bg-amber text-on-amber border-transparent",
  crimson: "bg-crimson text-white border-transparent",
  outline: "bg-transparent text-ink border-line",
} as const;

export function Badge({
  tone = "neutral",
  className,
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & { tone?: keyof typeof TONES }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap",
        TONES[tone],
        className,
      )}
      {...props}
    />
  );
}
