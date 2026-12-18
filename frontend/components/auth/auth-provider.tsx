"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import * as React from "react";

import { api, ApiError, setCsrfToken, unwrap } from "@/lib/api/client";
import type { Role, User } from "@/lib/api/types";

const RANK: Record<Role, number> = { viewer: 0, analyst: 1, admin: 2 };

export function hasRole(user: User | null | undefined, role: Role): boolean {
  return !!user && RANK[user.role as Role] >= RANK[role];
}

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (fullName: string, email: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
  /** Sign in as the shared, read-only guest (no account). */
  guest: () => Promise<User>;
}

const AuthContext = React.createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const me = useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      try {
        const s = await unwrap(api.GET("/api/v1/auth/me"));
        setCsrfToken(s.csrf_token);
        return s.user;
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
    staleTime: 5 * 60_000,
    retry: false,
  });

  const value = React.useMemo<AuthState>(
    () => ({
      user: me.data ?? null,
      loading: me.isPending,
      async login(email, password) {
        const s = await unwrap(api.POST("/api/v1/auth/login", { body: { email, password } }));
        setCsrfToken(s.csrf_token);
        qc.setQueryData(["me"], s.user);
        return s.user;
      },
      async register(full_name, email, password) {
        const s = await unwrap(
          api.POST("/api/v1/auth/register", { body: { full_name, email, password } }),
        );
        setCsrfToken(s.csrf_token);
        qc.setQueryData(["me"], s.user);
        return s.user;
      },
      async guest() {
        const s = await unwrap(api.POST("/api/v1/auth/guest"));
        setCsrfToken(s.csrf_token);
        qc.setQueryData(["me"], s.user);
        return s.user;
      },
      async logout() {
        try {
          await api.POST("/api/v1/auth/logout");
        } finally {
          setCsrfToken(null);
          qc.clear();
          qc.setQueryData(["me"], null);
        }
      },
    }),
    [me.data, me.isPending, qc],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = React.useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
