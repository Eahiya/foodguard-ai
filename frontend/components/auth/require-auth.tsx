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
 * Client-side guard: signed-out visitors go to /login (and come back afterwards); a role
 * below `role` sees an explanation. The API enforces the same rules on every request.
 */
export function RequireAuth({
  role = "viewer",
  children,
}: {
  role?: Role;
  children: React.ReactNode;
}) {
  const { user, loading } = useAuth();
  const router = useRouter();
  const path = usePathname();

  React.useEffect(() => {
    if (!loading && !user) router.replace(`/login?next=${encodeURIComponent(path)}`);
  }, [loading, user, router, path]);

  if (loading || !user) return <LoadingBlock className="p-6" label="Checking your session" />;
  if (!hasRole(user, role))
    return (
      <Card className="mx-auto max-w-lg">
        <EmptyState icon={Lock} title={`This page needs the ${role} role`}>
          You are signed in as {user.role}. Ask an administrator to change your role.
          <div className="mt-4">
            <Button asChild variant="secondary" size="sm">
              <Link href="/dashboard">Back to the dashboard</Link>
            </Button>
          </div>
        </EmptyState>
      </Card>
    );
  return <>{children}</>;
}
