"use client";

import { Tabs as T } from "radix-ui";
import * as React from "react";

import { cn } from "@/lib/utils";

export const Tabs = T.Root;

export function TabsList({ className, ...props }: React.ComponentProps<typeof T.List>) {
  return (
    <T.List
      className={cn(
        "border-line bg-card inline-flex max-w-full flex-wrap items-center gap-1 rounded-lg border p-1",
        className,
      )}
      {...props}
    />
  );
}

export function TabsTrigger({ className, ...props }: React.ComponentProps<typeof T.Trigger>) {
  return (
    <T.Trigger
      className={cn(
        "text-muted hover:text-ink data-[state=active]:bg-navy rounded-md px-3 py-1.5 text-sm font-medium transition-colors data-[state=active]:text-white dark:data-[state=active]:bg-[#2f6fbf]",
        className,
      )}
      {...props}
    />
  );
}

export function TabsContent({ className, ...props }: React.ComponentProps<typeof T.Content>) {
  return <T.Content className={cn("mt-4", className)} {...props} />;
}
