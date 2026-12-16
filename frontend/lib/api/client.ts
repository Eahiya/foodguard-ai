/**
 * Typed API client (openapi-fetch over the generated schema).
 *
 * - Cookies carry the session (httpOnly access and refresh tokens), so every request is
 *   sent with `credentials: "include"`.
 * - State-changing requests carry the CSRF token (double-submit) in `X-CSRF-Token`.
 * - On a 401 the client refreshes the session once and retries. Concurrent 401s share
 *   one refresh: the refresh token rotates, so two parallel refreshes would look like
 *   token reuse and the server would revoke the session.
 */
import createClient from "openapi-fetch";

import type { paths } from "./schema";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(
  /\/$/,
  "",
);

const CSRF_COOKIE = "fg_csrf";
const CSRF_HEADER = "X-CSRF-Token";
const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const NO_REFRESH = ["/auth/login", "/auth/register", "/auth/refresh", "/auth/logout"];

let csrfToken: string | null = null;

/** Remember the token the server returned (login, register, refresh, me). */
export function setCsrfToken(token: string | null) {
  csrfToken = token;
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const hit = document.cookie.split("; ").find((c) => c.startsWith(`${name}=`));
  return hit ? decodeURIComponent(hit.slice(name.length + 1)) : null;
}

export function currentCsrf(): string | null {
  return readCookie(CSRF_COOKIE) ?? csrfToken;
}

let refreshing: Promise<boolean> | null = null;

/** Refresh the session; concurrent callers share one request. */
export function refreshSession(): Promise<boolean> {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const res = await globalThis.fetch(`${API_URL}/api/v1/auth/refresh`, {
          method: "POST",
          credentials: "include",
          headers: { [CSRF_HEADER]: currentCsrf() ?? "" },
        });
        if (!res.ok) return false;
        const body = (await res.json()) as { csrf_token?: string };
        setCsrfToken(body.csrf_token ?? null);
        return true;
      } catch {
        return false;
      }
    })().finally(() => {
      refreshing = null;
    });
  }
  return refreshing;
}

function withCsrf(req: Request): Request {
  if (!UNSAFE.has(req.method)) return req;
  const token = currentCsrf();
  if (!token) return req;
  const headers = new Headers(req.headers);
  headers.set(CSRF_HEADER, token);
  return new Request(req, { headers });
}

/** fetch with CSRF and one refresh-and-retry on 401. */
export async function authFetch(input: Request): Promise<Response> {
  const retry = input.clone();
  const res = await globalThis.fetch(withCsrf(input));
  const path = new URL(input.url).pathname;
  if (res.status !== 401 || NO_REFRESH.some((p) => path.endsWith(p))) return res;
  // No CSRF token means no session was ever started here: nothing to refresh.
  if (!currentCsrf()) return res;
  if (!(await refreshSession())) return res;
  return globalThis.fetch(withCsrf(retry));
}

export const api = createClient<paths>({
  baseUrl: API_URL,
  credentials: "include",
  fetch: authFetch,
});

/** The API's error envelope: {"error": {"code", "message", "details"}}. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function toApiError(status: number, body: unknown): ApiError {
  const err = (body as { error?: { code?: string; message?: string; details?: unknown } })
    ?.error;
  if (err?.message) return new ApiError(status, err.code ?? "error", err.message, err.details);
  if (status === 0) return new ApiError(0, "network", "Cannot reach the API. Is it running?");
  return new ApiError(status, "error", `Request failed (${status})`);
}

/** Unwrap an openapi-fetch result: the data, or a thrown ApiError. */
export async function unwrap<T>(
  promise: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let out: { data?: T; error?: unknown; response: Response };
  try {
    out = await promise;
  } catch {
    throw toApiError(0, null);
  }
  if (out.error !== undefined || !out.response.ok) throw toApiError(out.response.status, out.error);
  return out.data as T;
}

/** Download a binary endpoint (PDF, CSV) through the same auth path. */
export async function download(path: string, filename: string): Promise<void> {
  const res = await authFetch(new Request(`${API_URL}${path}`, { credentials: "include" }));
  if (!res.ok) {
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {
      /* not JSON */
    }
    throw toApiError(res.status, body);
  }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
