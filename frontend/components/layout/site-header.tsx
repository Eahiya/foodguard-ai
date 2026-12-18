"use client";

import { useQuery } from "@tanstack/react-query";
import { DropdownMenu, Dialog } from "radix-ui";
import {
  Bell,
  ChevronDown,
  LogIn,
  LogOut,
  Menu,
  User as UserIcon,
  UserPlus,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import * as React from "react";

import { hasRole, useAuth } from "@/components/auth/auth-provider";
import { Button } from "@/components/ui/button";
import { api, unwrap } from "@/lib/api/client";
import type { Role } from "@/lib/api/types";
import { cn } from "@/lib/utils";

import { Logo } from "./logo";
import { ThemeToggle } from "./theme-toggle";

// `more`: under the "More" menu on desktop (all links show in the mobile menu).
const NAV: { href: string; label: string; role?: Role; more?: boolean }[] = [
  { href: "/dashboard", label: "Dashboard", role: "viewer" },
  { href: "/changes", label: "What changed", role: "viewer" },
  { href: "/compare", label: "Compare", role: "viewer" },
  { href: "/whatif", label: "What-if", role: "analyst" },
  { href: "/models", label: "Models", role: "viewer" },
  { href: "/alerts", label: "Alerts", role: "analyst" },
  { href: "/replay", label: "Crisis replay", role: "viewer", more: true },
  { href: "/track-record", label: "Track record", role: "viewer", more: true },
  { href: "/triggers", label: "Triggers", role: "viewer", more: true },
  { href: "/feedback", label: "Feedback", role: "analyst", more: true },
  { href: "/data", label: "Data", role: "viewer", more: true },
  { href: "/admin", label: "Admin", role: "admin", more: true },
  { href: "/about", label: "About" },
];

function useUnread(enabled: boolean) {
  return useQuery({
    queryKey: ["alerts", "unread"],
    queryFn: () =>
      unwrap(api.GET("/api/v1/alerts", { params: { query: { limit: 1, unread_only: true } } })),
    enabled,
    refetchInterval: 120_000,
    select: (d) => d.unread,
  });
}

export function SiteHeader() {
  const { user, logout } = useAuth();
  const path = usePathname();
  const router = useRouter();
  const [open, setOpen] = React.useState(false);
  const canAlerts = hasRole(user, "analyst");
  const unread = useUnread(canAlerts).data ?? 0;
  const links = NAV.filter((n) => !n.role || hasRole(user, n.role));
  const visible = user ? links : NAV.filter((n) => !n.role);

  const isActive = (href: string) => path === href || path.startsWith(`${href}/`);
  const main = visible.filter((n) => !n.more);
  const more = visible.filter((n) => n.more);
  const moreActive = more.some((n) => isActive(n.href));

  async function onLogout() {
    await logout();
    router.push("/");
  }

  const navLinks = (onClick?: () => void, items = visible) =>
    items.map((n) => (
      <Link
        key={n.href}
        href={n.href}
        onClick={onClick}
        aria-current={isActive(n.href) ? "page" : undefined}
        className={cn(
          "text-muted hover:text-ink relative rounded-md px-3 py-2 text-sm font-medium whitespace-nowrap transition-colors",
          isActive(n.href) && "text-navy dark:text-white",
        )}
      >
        {n.label}
        {n.href === "/alerts" && unread > 0 && (
          <span className="bg-crimson ml-1.5 rounded-full px-1.5 py-0.5 text-[10px] font-bold text-white">
            <span className="sr-only">, </span>
            {unread}
            <span className="sr-only"> unread</span>
          </span>
        )}
        {isActive(n.href) && (
          <span
            aria-hidden
            className="bg-navy absolute inset-x-3 -bottom-[13px] hidden h-0.5 rounded lg:block dark:bg-[#6fa8ec]"
          />
        )}
      </Link>
    ));

  return (
    <header className="border-line bg-card/90 supports-[backdrop-filter]:bg-card/75 sticky top-0 z-40 border-b backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-4 px-4 sm:px-6">
        <Logo />
        <nav aria-label="Main" className="ml-4 hidden flex-1 items-center gap-0.5 lg:flex">
          {navLinks(undefined, main)}
          {more.length > 0 && (
            <DropdownMenu.Root>
              <DropdownMenu.Trigger
                className={cn(
                  "text-muted hover:text-ink data-[state=open]:text-ink relative inline-flex items-center gap-1 rounded-md px-3 py-2 text-sm font-medium whitespace-nowrap transition-colors outline-none focus-visible:ring-2",
                  moreActive && "text-navy dark:text-white",
                )}
              >
                More <ChevronDown aria-hidden className="size-3.5" />
                {moreActive && (
                  <span
                    aria-hidden
                    className="bg-navy absolute inset-x-3 -bottom-[13px] h-0.5 rounded dark:bg-[#6fa8ec]"
                  />
                )}
              </DropdownMenu.Trigger>
              <DropdownMenu.Portal>
                <DropdownMenu.Content
                  align="start"
                  sideOffset={10}
                  className="border-line bg-card text-ink shadow-card z-50 min-w-48 rounded-xl border p-1"
                >
                  {more.map((n) => (
                    <DropdownMenu.Item key={n.href} asChild>
                      <Link
                        href={n.href}
                        aria-current={isActive(n.href) ? "page" : undefined}
                        className={cn(
                          "data-[highlighted]:bg-navy/10 block rounded-md px-3 py-2 text-sm outline-none",
                          isActive(n.href) && "text-navy font-semibold dark:text-white",
                        )}
                      >
                        {n.label}
                      </Link>
                    </DropdownMenu.Item>
                  ))}
                </DropdownMenu.Content>
              </DropdownMenu.Portal>
            </DropdownMenu.Root>
          )}
        </nav>
        <div className="ml-auto flex items-center gap-1">
          <ThemeToggle />
          {user ? (
            <>
              {canAlerts && (
                <Button asChild variant="ghost" size="icon" className="lg:hidden">
                  <Link href="/alerts" aria-label={`Alerts, ${unread} unread`}>
                    <Bell />
                  </Link>
                </Button>
              )}
              <DropdownMenu.Root>
                <DropdownMenu.Trigger asChild>
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Account menu for ${user.full_name}`}
                  >
                    <UserIcon />
                  </Button>
                </DropdownMenu.Trigger>
                <DropdownMenu.Portal>
                  <DropdownMenu.Content
                    align="end"
                    sideOffset={8}
                    className="border-line bg-card text-ink shadow-card z-50 min-w-56 rounded-xl border p-1"
                  >
                    <div className="px-3 py-2">
                      <p className="text-sm font-medium">{user.full_name}</p>
                      <p className="text-muted text-xs">
                        {user.is_guest ? "Read-only, no account" : `${user.email} · ${user.role}`}
                      </p>
                    </div>
                    {user.is_guest && (
                      <>
                        <DropdownMenu.Item asChild>
                          <Link
                            href="/login"
                            className="data-[highlighted]:bg-navy/10 flex cursor-pointer items-center gap-2 rounded-md px-3 py-2 text-sm outline-none"
                          >
                            <LogIn className="size-4" /> Sign in
                          </Link>
                        </DropdownMenu.Item>
                        <DropdownMenu.Item asChild>
                          <Link
                            href="/register"
                            className="data-[highlighted]:bg-navy/10 flex cursor-pointer items-center gap-2 rounded-md px-3 py-2 text-sm outline-none"
                          >
                            <UserPlus className="size-4" /> Create an account
                          </Link>
                        </DropdownMenu.Item>
                      </>
                    )}
                    <DropdownMenu.Separator className="bg-line my-1 h-px" />
                    <DropdownMenu.Item
                      onSelect={onLogout}
                      className="data-[highlighted]:bg-navy/10 flex cursor-pointer items-center gap-2 rounded-md px-3 py-2 text-sm outline-none"
                    >
                      <LogOut className="size-4" />{" "}
                      {user.is_guest ? "Leave guest mode" : "Sign out"}
                    </DropdownMenu.Item>
                  </DropdownMenu.Content>
                </DropdownMenu.Portal>
              </DropdownMenu.Root>
            </>
          ) : (
            <Button asChild size="sm" className="hidden sm:inline-flex">
              <Link href="/login">Sign in</Link>
            </Button>
          )}
          <Dialog.Root open={open} onOpenChange={setOpen}>
            <Dialog.Trigger asChild>
              <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open menu">
                <Menu />
              </Button>
            </Dialog.Trigger>
            <Dialog.Portal>
              <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
              <Dialog.Content className="bg-card fixed inset-y-0 right-0 z-50 flex w-72 max-w-[85vw] flex-col gap-1 p-4 shadow-xl">
                <div className="mb-2 flex items-center justify-between">
                  <Dialog.Title className="font-serif text-lg font-semibold">Menu</Dialog.Title>
                  <Dialog.Close asChild>
                    <Button variant="ghost" size="icon" aria-label="Close menu">
                      <X />
                    </Button>
                  </Dialog.Close>
                </div>
                <Dialog.Description className="sr-only">Site navigation</Dialog.Description>
                <nav aria-label="Mobile" className="flex flex-col">
                  {navLinks(() => setOpen(false))}
                  {!user && (
                    <Link
                      href="/login"
                      onClick={() => setOpen(false)}
                      className="text-navy rounded-md px-3 py-2 text-sm font-medium dark:text-white"
                    >
                      Sign in
                    </Link>
                  )}
                </nav>
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>
        </div>
      </div>
    </header>
  );
}
