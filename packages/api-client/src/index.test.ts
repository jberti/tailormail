import { describe, expect, it, vi } from "vitest";
import { createAuthFetch, errorMessage, type TokenStore } from "./index";

function memoryStore(access: string | null, refresh: string | null) {
  const state = { access, refresh, cleared: false };
  const store: TokenStore = {
    getAccess: () => state.access,
    getRefresh: () => state.refresh,
    set: (t) => {
      state.access = t.access;
      state.refresh = t.refresh;
    },
    clear: () => {
      state.access = null;
      state.refresh = null;
      state.cleared = true;
    },
  };
  return { state, store };
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const asRequest = (input: Request | string, init?: RequestInit) =>
  input instanceof Request ? input : new Request(input, init);

describe("createAuthFetch", () => {
  it("adds the bearer header", async () => {
    const { store } = memoryStore("A1", "R1");
    const seen: string[] = [];
    const fetchMock = vi.fn(async (req: Request) => {
      seen.push(req.headers.get("Authorization") ?? "");
      return json(200, { ok: true });
    });
    const f = createAuthFetch({ baseUrl: "http://api", tokens: store, fetch: fetchMock as never });
    expect((await f("http://api/api/v1/campaigns")).status).toBe(200);
    expect(seen).toEqual(["Bearer A1"]);
  });

  it("refreshes once on 401 and retries with the new credentials", async () => {
    const { store, state } = memoryStore("OLD", "R1");
    const calls: string[] = [];
    const fetchMock = vi.fn(async (input: Request | string, init?: RequestInit) => {
      const req = asRequest(input, init);
      calls.push(`${req.method} ${new URL(req.url).pathname} ${req.headers.get("Authorization") ?? "-"}`);
      if (req.url.endsWith("/auth/refresh")) {
        return json(200, { access_token: "NEW", refresh_token: "R2", token_type: "bearer", user: {} });
      }
      return req.headers.get("Authorization") === "Bearer NEW" ? json(200, { ok: 1 }) : json(401, { error: {} });
    });
    const f = createAuthFetch({ baseUrl: "http://api", tokens: store, fetch: fetchMock as never });
    const res = await f("http://api/api/v1/campaigns", { method: "POST", body: JSON.stringify({ a: 1 }) });
    expect(res.status).toBe(200);
    expect(state.access).toBe("NEW");
    expect(state.refresh).toBe("R2");
    expect(calls).toEqual([
      "POST /api/v1/campaigns Bearer OLD",
      "POST /api/v1/auth/refresh -",
      "POST /api/v1/campaigns Bearer NEW",
    ]);
  });

  it("shares one refresh between concurrent requests", async () => {
    const { store } = memoryStore("OLD", "R1");
    let refreshCalls = 0;
    const fetchMock = vi.fn(async (input: Request | string, init?: RequestInit) => {
      const req = asRequest(input, init);
      if (req.url.endsWith("/auth/refresh")) {
        refreshCalls++;
        await new Promise((r) => setTimeout(r, 10));
        return json(200, { access_token: "NEW", refresh_token: "R2", token_type: "bearer", user: {} });
      }
      return req.headers.get("Authorization") === "Bearer NEW" ? json(200, {}) : json(401, {});
    });
    const f = createAuthFetch({ baseUrl: "http://api", tokens: store, fetch: fetchMock as never });
    const results = await Promise.all([f("http://api/api/v1/a"), f("http://api/api/v1/b"), f("http://api/api/v1/c")]);
    expect(results.map((r) => r.status)).toEqual([200, 200, 200]);
    expect(refreshCalls).toBe(1);
  });

  it("clears the stored credentials and signs out when the refresh fails", async () => {
    const { store, state } = memoryStore("OLD", "R1");
    const onSignedOut = vi.fn();
    const fetchMock = vi.fn(async () => json(401, { error: { message: "no" } }));
    const f = createAuthFetch({ baseUrl: "http://api", tokens: store, fetch: fetchMock as never, onSignedOut });
    const res = await f("http://api/api/v1/campaigns");
    expect(res.status).toBe(401);
    expect(state.cleared).toBe(true);
    expect(onSignedOut).toHaveBeenCalledOnce();
  });

  it("does not try to refresh failed sign-in calls", async () => {
    const { store } = memoryStore(null, null);
    const fetchMock = vi.fn(async () => json(401, { error: { message: "Invalid credentials" } }));
    const f = createAuthFetch({ baseUrl: "http://api", tokens: store, fetch: fetchMock as never });
    const res = await f("http://api/api/v1/auth/login", { method: "POST", body: "{}" });
    expect(res.status).toBe(401);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

describe("errorMessage", () => {
  it("reads the API error envelope", () => {
    expect(errorMessage({ error: { code: 409, message: "At least one active admin is required" } })).toBe(
      "At least one active admin is required",
    );
    expect(errorMessage(undefined)).toBe("Something went wrong");
  });
});
