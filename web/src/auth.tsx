import { login, type User } from "@tailormail/api-client";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, call, onSignedOut, tokenStore } from "./api";
import { currentLanguage, translate } from "./i18n";

type AuthState = {
  user: User | null;
  loading: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  reload: () => Promise<void>;
  isAdmin: boolean;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const reload = useCallback(async () => {
    if (!(await tokenStore.getAccess())) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      setUser(await call(api.GET("/api/v1/auth/me")));
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
    return onSignedOut(() => setUser(null));
  }, [reload]);

  const signIn = useCallback(async (email: string, password: string) => {
    const result = await login(import.meta.env.VITE_API_URL ?? "", email, password);
    if (result.error !== undefined || !result.data) {
      const lang = currentLanguage();
      if (result.response.status === 401) throw new Error(translate(lang, "login.invalid"));
      if (result.response.status === 429) throw new Error(translate(lang, "login.tooMany"));
      const message = (result.error as { error?: { message?: string } } | undefined)?.error?.message;
      throw new Error(message ?? translate(lang, "login.failed"));
    }
    await tokenStore.set({ access: result.data.access_token, refresh: result.data.refresh_token });
    setUser(result.data.user);
  }, []);

  const signOut = useCallback(async () => {
    const refresh = await tokenStore.getRefresh();
    if (refresh) await api.POST("/api/v1/auth/logout", { body: { refresh_token: refresh } }).catch(() => undefined);
    await tokenStore.clear();
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, loading, signIn, signOut, reload, isAdmin: user?.role === "admin" }),
    [user, loading, signIn, signOut, reload],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth outside AuthProvider");
  return ctx;
}
