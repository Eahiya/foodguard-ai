import type { LucideIcon } from "lucide-react";
import * as React from "react";

import { cn } from "@/lib/utils";

export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("border-line/70 bg-card shadow-card min-w-0 rounded-xl border", className)}
      {...props}
    />
  );
}

export function CardHeader({
  title,
  description,
  icon: Icon,
  iconTone = "navy",
  action,
  className,
  as: Heading = "h2",
  id,
}: {
  title: React.ReactNode;
  description?: React.ReactNode;
  icon?: LucideIcon;
  iconTone?: IconTone;
  action?: React.ReactNode;
  className?: string;
  as?: "h2" | "h3";
  /** id for the heading, so a section can use aria-labelledby */
  id?: string;
}) {
  return (
    <div className={cn("flex flex-wrap items-start gap-3 p-5 pb-3", className)}>
      {Icon && <IconCircle icon={Icon} tone={iconTone} />}
      <div className="min-w-[min(100%,14rem)] flex-1">
        <Heading id={id} className="text-ink font-serif text-lg leading-tight font-semibold">
          {title}
        </Heading>
        {description && <p className="text-muted mt-1 text-sm">{description}</p>}
      </div>
      {action && <div className="flex max-w-full shrink-0 flex-wrap gap-2">{action}</div>}
    </div>
  );
}

export function CardBody({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("px-5 pb-5", className)} {...props} />;
}

export type IconTone = "navy" | "leaf" | "amber" | "crimson";

const TONES: Record<IconTone, string> = {
  navy: "bg-navy/10 text-navy dark:bg-[#6fa8ec]/15 dark:text-[#8fbaf0]",
  leaf: "bg-leaf/10 text-leaf-dark dark:bg-leaf/20 dark:text-[#6fd08b]",
  amber: "bg-amber/15 text-amber-dark dark:bg-amber/20 dark:text-amber",
  crimson: "bg-crimson/10 text-crimson dark:bg-crimson/25 dark:text-[#f08a80]",
};

export function IconCircle({
  icon: Icon,
  tone = "navy",
  className,
}: {
  icon: LucideIcon;
  tone?: IconTone;
  className?: string;
}) {
  return (
    <span
      aria-hidden
      className={cn(
        "inline-flex size-10 shrink-0 items-center justify-center rounded-full",
        TONES[tone],
        className,
      )}
    >
      <Icon className="size-5" />
    </span>
  );
}
