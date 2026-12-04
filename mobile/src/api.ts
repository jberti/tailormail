import { createApiClient, errorMessage, type TokenStore } from "@tailormail/api-client";
import Constants from "expo-constants";
import * as SecureStore from "expo-secure-store";

export const API_BASE_URL: string = (Constants.expoConfig?.extra?.apiBaseUrl as string | undefined) ?? "http://localhost:8000";

const REFRESH_KEY = "tailormail.refresh";
export const PUSH_KEY = "tailormail.push";

// The short-lived access credential lives only in memory. Only the refresh credential is persisted, in the
// platform's secure storage (Keychain on iOS, Keystore on Android).
let accessInMemory: string | null = null;

export const tokenStore: TokenStore = {
  getAccess: () => accessInMemory,
  getRefresh: () => SecureStore.getItemAsync(REFRESH_KEY),
  set: async ({ access, refresh }) => {
    accessInMemory = access;
    await SecureStore.setItemAsync(REFRESH_KEY, refresh);
  },
  clear: async () => {
    accessInMemory = null;
    await SecureStore.deleteItemAsync(REFRESH_KEY);
  },
};

const signedOutListeners = new Set<() => void>();
export const onSignedOut = (fn: () => void) => {
  signedOutListeners.add(fn);
  return () => {
    signedOutListeners.delete(fn);
  };
};

export const api = createApiClient({
  baseUrl: API_BASE_URL,
  tokens: tokenStore,
  onSignedOut: () => signedOutListeners.forEach((fn) => fn()),
});

type Result<T> = { data?: T; error?: unknown };

/** Returns the data or throws an Error carrying the API's message. */
export async function call<T>(promise: Promise<Result<T>>): Promise<T> {
  const result = await promise;
  if (result.error !== undefined) throw new Error(errorMessage(result.error));
  return result.data as T;
}

export const errorText = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong");
