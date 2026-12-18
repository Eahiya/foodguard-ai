"use client";

import { Eye, LogIn, UserPlus } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import { fieldErrors, loginSchema, registerSchema, type FieldErrors } from "@/lib/validation";

import { useAuth } from "./auth-provider";

/** Only same-site relative paths are followed after sign-in (no open redirect). */
export function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard";
}

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const { login, register, guest } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const [errors, setErrors] = React.useState<FieldErrors>({});
  const [pending, setPending] = React.useState(false);
  const isLogin = mode === "login";

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    const parsed = isLogin ? loginSchema.safeParse(form) : registerSchema.safeParse(form);
    if (!parsed.success) {
      setErrors(fieldErrors(parsed.error));
      return;
    }
    setErrors({});
    setPending(true);
    try {
      if (isLogin) {
        const d = parsed.data as { email: string; password: string };
        await login(d.email, d.password);
      } else {
        const d = parsed.data as { full_name: string; email: string; password: string };
        await register(d.full_name, d.email, d.password);
      }
      router.replace(safeNext(params.get("next")));
    } catch (err) {
      setErrors({
        form:
          err instanceof ApiError
            ? err.status === 401
              ? "Email or password is incorrect."
              : err.message
            : "Sign-in failed. Please try again.",
      });
    } finally {
      setPending(false);
    }
  }

  const err = (k: string) => errors[k];
  const describe = (k: string) => (err(k) ? `${k}-error` : undefined);

  return (
    <Card className="mx-auto w-full max-w-md p-8">
      <h1 className="text-ink font-serif text-3xl font-semibold">
        {isLogin ? "Sign in" : "Create an account"}
      </h1>
      <p className="text-muted mt-1 text-sm">
        {isLogin
          ? "Use your FoodGuard AI account. In Demo Mode the seeded demo accounts are listed in the README."
          : "New accounts start with the viewer role; an administrator can grant more."}
      </p>
      {/* method="post": if the page is submitted before hydration, credentials must never end up in the URL. */}
      <form method="post" noValidate onSubmit={onSubmit} className="mt-6 space-y-4">
        {!isLogin && (
          <Field label="Full name" htmlFor="full_name" error={err("full_name")}>
            <Input
              id="full_name"
              name="full_name"
              autoComplete="name"
              aria-invalid={!!err("full_name")}
              aria-describedby={describe("full_name")}
            />
          </Field>
        )}
        <Field label="Email" htmlFor="email" error={err("email")}>
          <Input
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            aria-invalid={!!err("email")}
            aria-describedby={describe("email")}
          />
        </Field>
        <Field
          label="Password"
          htmlFor="password"
          error={err("password")}
          hint={isLogin ? undefined : "At least 10 characters."}
        >
          <Input
            id="password"
            name="password"
            type="password"
            autoComplete={isLogin ? "current-password" : "new-password"}
            aria-invalid={!!err("password")}
            aria-describedby={describe("password") ?? (isLogin ? undefined : "password-hint")}
          />
        </Field>
        {err("form") && (
          <p
            role="alert"
            className="bg-crimson/10 text-crimson rounded-lg px-3 py-2 text-sm font-medium dark:text-[#f08a80]"
          >
            {err("form")}
          </p>
        )}
        <Button type="submit" className="w-full" disabled={pending}>
          {isLogin ? <LogIn /> : <UserPlus />}
          {pending ? "Please wait…" : isLogin ? "Sign in" : "Create account"}
        </Button>
      </form>
      {isLogin && (
        <Button
          type="button"
          variant="secondary"
          className="mt-3 w-full"
          disabled={pending}
          onClick={async () => {
            setPending(true);
            try {
              await guest();
              router.replace(safeNext(params.get("next")));
            } catch {
              setErrors({ form: "Guest access is not available right now. Please sign in." });
              setPending(false);
            }
          }}
        >
          <Eye /> Continue as guest
        </Button>
      )}
      <p className="text-muted mt-6 text-center text-sm">
        {isLogin ? (
          <>
            No account yet?{" "}
            <Link
              className="text-navy font-medium underline-offset-2 hover:underline dark:text-[#8fbaf0]"
              href="/register"
            >
              Create one
            </Link>
          </>
        ) : (
          <>
            Already registered?{" "}
            <Link
              className="text-navy font-medium underline-offset-2 hover:underline dark:text-[#8fbaf0]"
              href="/login"
            >
              Sign in
            </Link>
          </>
        )}
      </p>
    </Card>
  );
}
