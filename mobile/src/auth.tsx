import { QueryClient, useQueryClient } from "@tanstack/react-query";
import { login, type User } from "@tailormail/api-client";
import * as SecureStore from "expo-secure-store";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { API_BASE_URL, PUSH_KEY, api, call, onSignedOut, tokenStore } from "./api";

type AuthState = {
  user: User | null;
  loading: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

/** Forgets everything that belongs to the signed-in user: credentials, cached data, push registration. */
export async function clearLocalData(queryClient: QueryClient, unregisterPush: boolean) {
  const pushToken = await SecureStore.getItemAsync(PUSH_KEY);
  if (unregisterPush && pushToken) {
    await api.DELETE("/api/v1/devices/{token}", { params: { path: { token: pushToken } } }).catch(() => undefined);
  }
  await SecureStore.deleteItemAsync(PUSH_KEY);
  await tokenStore.clear();
  queryClient.clear();
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    (async () => {
      if (!(await tokenStore.getRefresh())) {
        if (active) setLoading(false);
        return;
      }
      try {
        const me = await call(api.GET("/api/v1/auth/me"));
        if (active) setUser(me);
      } catch {
        if (active) setUser(null);
      } finally {
        if (active) setLoading(false);
      }
    })();
    // A failed refresh (account deactivated, session revoked) lands here: wipe local data and show sign-in.
    const off = onSignedOut(() => {
      void clearLocalData(queryClient, false).then(() => setUser(null));
    });
    return () => {
      active = false;
      off();
    };
  }, [queryClient]);

  const signIn = useCallback(async (email: string, password: string) => {
    const result = await login(API_BASE_URL, email, password);
    if (result.error !== undefined || !result.data) {
      const message = (result.error as { error?: { message?: string } } | undefined)?.error?.message;
      throw new Error(message ?? "Sign-in failed");
    }
    await tokenStore.set({ access: result.data.access_token, refresh: result.data.refresh_token });
    setUser(result.data.user);
  }, []);

  const signOut = useCallback(async () => {
    const refresh = await tokenStore.getRefresh();
    if (refresh) await api.POST("/api/v1/auth/logout", { body: { refresh_token: refresh } }).catch(() => undefined);
    await clearLocalData(queryClient, true);
    setUser(null);
  }, [queryClient]);

  const value = useMemo(() => ({ user, loading, signIn, signOut }), [user, loading, signIn, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
