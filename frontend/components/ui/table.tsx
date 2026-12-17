import * as React from "react";

import { cn } from "@/lib/utils";

export function Table({
  className,
  caption,
  children,
}: {
  className?: string;
  caption?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={cn("w-full overflow-x-auto", className)}>
      <table className="w-full border-collapse text-sm">
        {caption && <caption className="sr-only">{caption}</caption>}
        {children}
      </table>
    </div>
  );
}

export function Th({ className, ...props }: React.ThHTMLAttributes<HTMLTableCellElement>) {
  return (
    <th
      scope="col"
      className={cn(
        "border-line text-muted border-b px-3 py-2.5 text-left text-xs font-semibold tracking-wide whitespace-nowrap uppercase",
        className,
      )}
      {...props}
    />
  );
}

export function Td({ className, ...props }: React.TdHTMLAttributes<HTMLTableCellElement>) {
  return (
    <td
      className={cn("border-line/60 text-ink border-b px-3 py-2.5 align-middle", className)}
      {...props}
    />
  );
}
