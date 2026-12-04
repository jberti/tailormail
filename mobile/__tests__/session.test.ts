import * as SecureStore from "expo-secure-store";
import { QueryClient } from "@tanstack/react-query";
import { PUSH_KEY, api, onSignedOut, tokenStore } from "../src/api";
import { clearLocalData } from "../src/auth";
import { routeForNotification } from "../src/push";

const store = (SecureStore as unknown as { __store: Map<string, string> }).__store;
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

beforeEach(() => {
  store.clear();
  jest.clearAllMocks();
});

describe("token storage", () => {
  it("keeps the access token in memory and only the refresh token in secure storage", async () => {
    await tokenStore.set({ access: "ACCESS-1", refresh: "REFRESH-1" });
    expect(await tokenStore.getAccess()).toBe("ACCESS-1");
    expect(await tokenStore.getRefresh()).toBe("REFRESH-1");
    expect([...store.values()]).toEqual(["REFRESH-1"]); // the access token never reaches storage
    await tokenStore.clear();
    expect(await tokenStore.getAccess()).toBeNull();
    expect(store.size).toBe(0);
  });
});

describe("token refresh", () => {
  it("refreshes after a 401, stores the new refresh token and retries", async () => {
    await tokenStore.set({ access: "OLD", refresh: "R1" });
    const calls: string[] = [];
    global.fetch = jest.fn(async (input: Request | string, init?: RequestInit) => {
      const req = input instanceof Request ? input : new Request(input, init);
      calls.push(`${req.method} ${new URL(req.url).pathname} ${req.headers.get("Authorization") ?? "-"}`);
      if (req.url.endsWith("/auth/refresh")) {
        return json(200, { access_token: "NEW", refresh_token: "R2", token_type: "bearer", user: {} });
      }
      return req.headers.get("Authorization") === "Bearer NEW" ? json(200, []) : json(401, { error: { message: "expired" } });
    }) as never;
    const result = await api.GET("/api/v1/campaigns");
    expect(result.error).toBeUndefined();
    expect(calls).toEqual(["GET /api/v1/campaigns Bearer OLD", "POST /api/v1/auth/refresh -", "GET /api/v1/campaigns Bearer NEW"]);
    expect(await tokenStore.getRefresh()).toBe("R2");
  });

  it("signs out and wipes the stored credential when the refresh is refused (deactivated account)", async () => {
    await tokenStore.set({ access: "OLD", refresh: "R1" });
    const signedOut = jest.fn();
    const off = onSignedOut(signedOut);
    global.fetch = jest.fn(async () => json(401, { error: { message: "Invalid refresh token" } })) as never;
    await api.GET("/api/v1/campaigns");
    expect(signedOut).toHaveBeenCalledTimes(1);
    expect(await tokenStore.getRefresh()).toBeNull();
    expect(store.size).toBe(0);
    off();
  });
});

describe("sign-out", () => {
  it("deletes credentials, cached data and the push registration", async () => {
    await tokenStore.set({ access: "A", refresh: "R" });
    store.set(PUSH_KEY, "ExponentPushToken[abc]");
    const qc = new QueryClient();
    qc.setQueryData(["campaigns"], [{ id: "1" }]);
    const requests: string[] = [];
    global.fetch = jest.fn(async (input: Request | string) => {
      const req = input as Request;
      requests.push(`${req.method} ${new URL(req.url).pathname}`);
      return new Response(null, { status: 204 });
    }) as never;
    await clearLocalData(qc, true);
    expect(requests).toEqual(["DELETE /api/v1/devices/ExponentPushToken%5Babc%5D"]);
    expect(store.size).toBe(0);
    expect(await tokenStore.getAccess()).toBeNull();
    expect(qc.getQueryData(["campaigns"])).toBeUndefined();
  });

  it("does not call the API when the account is already deactivated", async () => {
    store.set(PUSH_KEY, "ExponentPushToken[abc]");
    global.fetch = jest.fn() as never;
    await clearLocalData(new QueryClient(), false);
    expect(global.fetch).not.toHaveBeenCalled();
    expect(store.size).toBe(0);
  });
});

describe("push navigation", () => {
  it("opens the run a notification is about", () => {
    expect(routeForNotification({ kind: "drafts_ready", run_id: "abc" })).toBe("/run/abc");
    expect(routeForNotification({ kind: "run_failed", run_id: null })).toBeNull();
    expect(routeForNotification(undefined)).toBeNull();
  });
});
