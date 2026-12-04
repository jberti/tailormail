import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type { components, paths };
export type User = components["schemas"]["UserOut"];
export type TokenResponse = components["schemas"]["TokenResponse"];

/** Where the app keeps its sign-in credentials. Web uses localStorage, mobile uses secure storage. */
export interface TokenStore {
  getAccess(): string | null | Promise<string | null>;
  getRefresh(): string | null | Promise<string | null>;
  set(tokens: { access: string; refresh: string }): void | Promise<void>;
  clear(): void | Promise<void>;
}

export interface ClientOptions {
  baseUrl: string;
  tokens: TokenStore;
  /** Called after a refresh failed and the stored credentials were cleared, so the app can show sign-in. */
  onSignedOut?: () => void;
  fetch?: typeof fetch;
}

/** Fetch wrapper: adds the bearer header and, on a 401, refreshes once (shared by concurrent calls) and retries. */
export function createAuthFetch(options: ClientOptions): typeof fetch {
  const base = options.fetch ?? ((...args: Parameters<typeof fetch>) => fetch(...args));
  let refreshing: Promise<boolean> | null = null;

  async function refresh(): Promise<boolean> {
    const refreshToken = await options.tokens.getRefresh();
    if (!refreshToken) return false;
    try {
      const response = await base(`${options.baseUrl}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!response.ok) return false;
      const body = (await response.json()) as TokenResponse;
      await options.tokens.set({ access: body.access_token, refresh: body.refresh_token });
      return true;
    } catch {
      return false;
    }
  }

  function refreshOnce(): Promise<boolean> {
    if (!refreshing) {
      refreshing = refresh().finally(() => {
        refreshing = null;
      });
    }
    return refreshing;
  }

  async function send(request: Request): Promise<Response> {
    const access = await options.tokens.getAccess();
    if (access) request.headers.set("Authorization", `Bearer ${access}`);
    return base(request);
  }

  return async (input, init) => {
    const original = new Request(input as RequestInfo, init);
    const isAuthCall = new URL(original.url, "http://placeholder").pathname.includes("/auth/");
    const retryable = original.clone();
    const first = await send(original);
    if (first.status !== 401 || isAuthCall) return first;
    if (!(await refreshOnce())) {
      await options.tokens.clear();
      options.onSignedOut?.();
      return first;
    }
    return send(retryable);
  };
}

export function createApiClient(options: ClientOptions) {
  return createClient<paths>({ baseUrl: options.baseUrl, fetch: createAuthFetch(options) });
}

export type ApiClient = ReturnType<typeof createApiClient>;

/** Plain sign-in call (nothing stored yet). The caller keeps the returned credentials. */
export async function login(baseUrl: string, email: string, password: string, fetchImpl: typeof fetch = fetch) {
  const client = createClient<paths>({ baseUrl, fetch: fetchImpl });
  return client.POST("/api/v1/auth/login", { body: { email, password } });
}

export function errorMessage(error: unknown): string {
  const e = error as { error?: { message?: string } } | undefined;
  return e?.error?.message ?? "Something went wrong";
}
