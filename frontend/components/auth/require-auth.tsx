"use client";

import { Lock } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, LoadingBlock } from "@/components/ui/states";
import type { Role } from "@/lib/api/types";

import { hasRole, useAuth } from "./auth-provider";

/**
 * Client-side guard. On viewer pages a signed-out visitor is signed in as the read-only
 * guest, so anyone can look around without an account; if guest access is off, and on
 * analyst or admin pages, they go to /login (and come back afterwards). A role below
 * `role` sees an explanation. The API enforces the same rules on every request.
 */
export function RequireAuth({
  role = "viewer",
  children,
}: {
  role?: Role;
  children: React.ReactNode;
}) {
  const { user, loading, guest } = useAuth();
  const router = useRouter();
  const path = usePathname();
  const tried = React.useRef(false);

  React.useEffect(() => {
    if (loading || user) return;
    const toLogin = () => router.replace(`/login?next=${encodeURIComponent(path)}`);
    if (role !== "viewer" || tried.current) return toLogin();
    tried.current = true;
    guest().catch(toLogin);
  }, [loading, user, router, path, role, guest]);

  if (loading || !user) return <LoadingBlock className="p-6" label="Checking your session" />;
  if (!hasRole(user, role))
    return (
      <Card className="mx-auto max-w-lg">
        <EmptyState icon={Lock} title={`This page needs the ${role} role`}>
          {user.is_guest ? (
            <>You are looking around as a guest. Sign in with an {role} account to open it.</>
          ) : (
            <>You are signed in as {user.role}. Ask an administrator to change your role.</>
          )}
          <div className="mt-4">
            <div className="flex justify-center gap-2">
              <Button asChild variant="secondary" size="sm">
                <Link href="/dashboard">Back to the dashboard</Link>
              </Button>
              {user.is_guest && (
                <Button asChild size="sm">
                  <Link href={`/login?next=${encodeURIComponent(path)}`}>Sign in</Link>
                </Button>
              )}
            </div>
          </div>
        </EmptyState>
      </Card>
    );
  return <>{children}</>;
}
