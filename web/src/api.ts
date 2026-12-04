import { createApiClient, createAuthFetch, errorMessage, type TokenStore } from "@tailormail/api-client";

export type { components } from "@tailormail/api-client";

const STORAGE_KEY = "tailormail.session";

type Stored = { access: string; refresh: string };

function read(): Stored | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Stored) : null;
  } catch {
    return null;
  }
}

export const tokenStore: TokenStore = {
  getAccess: () => read()?.access ?? null,
  getRefresh: () => read()?.refresh ?? null,
  set: (tokens) => localStorage.setItem(STORAGE_KEY, JSON.stringify(tokens)),
  clear: () => localStorage.removeItem(STORAGE_KEY),
};

const signedOutListeners = new Set<() => void>();
export const onSignedOut = (fn: () => void) => {
  signedOutListeners.add(fn);
  return () => {
    signedOutListeners.delete(fn);
  };
};

const clientOptions = {
  baseUrl: import.meta.env.VITE_API_URL ?? "",
  tokens: tokenStore,
  onSignedOut: () => signedOutListeners.forEach((fn) => fn()),
};

export const api = createApiClient(clientOptions);

/** For calls openapi-fetch does not model well (file upload). Same token handling as ``api``. */
export const authFetch = createAuthFetch(clientOptions);
export const apiBase = clientOptions.baseUrl;

type Result<T> = { data?: T; error?: unknown };

/** Returns the data or throws an Error carrying the API's message. */
export async function call<T>(promise: Promise<Result<T>>): Promise<T> {
  const result = await promise;
  if (result.error !== undefined) throw new Error(errorMessage(result.error));
  return result.data as T;
}

export const errorText = (e: unknown, fallback = "Something went wrong") => (e instanceof Error ? e.message : fallback);
