import { describe, expect, it, vi } from "vitest";
import { ApiError, apiGet, apiPost, setAuthFailureHandler, tokenStore } from "./client";
import { fail, mockApi, ok } from "../test/mockApi";

describe("api client", () => {
  it("sends the in-memory access token and unwraps the envelope", async () => {
    tokenStore.set("tok-1");
    const { calls } = mockApi({ "GET /things/": ok([{ id: 1 }], { count: 1, page: 1, page_size: 25 }) });
    const res = await apiGet("/things/", { q: "x" });
    expect(res.data).toEqual([{ id: 1 }]);
    expect(res.pagination.count).toBe(1);
    expect(calls[0].headers.Authorization).toBe("Bearer tok-1");
    expect(calls[0].params).toEqual({ q: "x" });
  });

  it("refreshes once on 401 and retries the original request with the new token", async () => {
    tokenStore.set("old");
    let first = true;
    const { calls } = mockApi({
      "GET /secret/": () => { if (first) { first = false; return fail(401, "not_authenticated", "expired"); } return ok({ hello: "world" }); },
      "POST /auth/refresh/": ok({ access: "new-token" }),
    });
    const res = await apiGet("/secret/");
    expect(res.data).toEqual({ hello: "world" });
    expect(tokenStore.get()).toBe("new-token");
    const secretCalls = calls.filter((c) => c.path === "/secret/");
    expect(secretCalls).toHaveLength(2);
    expect(secretCalls[1].headers.Authorization).toBe("Bearer new-token");
  });

  it("shares one refresh between concurrent 401s", async () => {
    tokenStore.set("old");
    const seen = new Set();
    const { calls } = mockApi({
      "GET /a/": () => (tokenStore.get() === "old" ? fail(401, "x", "expired") : ok("a")),
      "GET /b/": () => (tokenStore.get() === "old" ? fail(401, "x", "expired") : ok("b")),
      "POST /auth/refresh/": async () => { seen.add(1); await new Promise((r) => setTimeout(r, 20)); return ok({ access: "fresh" }); },
    });
    const [a, b] = await Promise.all([apiGet("/a/"), apiGet("/b/")]);
    expect([a.data, b.data]).toEqual(["a", "b"]);
    expect(calls.filter((c) => c.path === "/auth/refresh/")).toHaveLength(1);
  });

  it("ends the session when the refresh fails", async () => {
    tokenStore.set("old");
    const onFail = vi.fn();
    setAuthFailureHandler(onFail);
    mockApi({ "GET /secret/": fail(401, "x", "expired"), "POST /auth/refresh/": fail(401, "session_expired", "no cookie") });
    await expect(apiGet("/secret/")).rejects.toMatchObject({ code: "session_expired", status: 401 });
    expect(onFail).toHaveBeenCalledTimes(1);
    expect(tokenStore.get()).toBeNull();
    setAuthFailureHandler(null);
  });

  it("does not try to refresh when a login attempt is rejected", async () => {
    const { calls } = mockApi({ "POST /auth/login/": fail(401, "invalid_credentials", "Invalid email or password.") });
    await expect(apiPost("/auth/login/", { email: "a", password: "b" })).rejects.toMatchObject({ code: "invalid_credentials", message: "Invalid email or password." });
    expect(calls.some((c) => c.path === "/auth/refresh/")).toBe(false);
  });

  it("does not loop if the retried request is still unauthorised", async () => {
    mockApi({ "GET /secret/": fail(401, "x", "nope"), "POST /auth/refresh/": ok({ access: "t" }) });
    await expect(apiGet("/secret/")).rejects.toBeInstanceOf(ApiError);
  });

  it("normalises error shapes", async () => {
    mockApi({
      "GET /bad/": fail(400, "invalid", "Request could not be processed.", { email: ["Enter a valid email."] }),
      "GET /busy/": fail(429, "throttled", "ignored"),
      "GET /boom/": { status: 500, data: "<html>" },
    });
    await expect(apiGet("/bad/")).rejects.toMatchObject({ status: 400, details: { email: ["Enter a valid email."] } });
    await expect(apiGet("/busy/")).rejects.toMatchObject({ code: "throttled", message: expect.stringMatching(/too many requests/i) });
    await expect(apiGet("/boom/")).rejects.toMatchObject({ status: 500, message: expect.stringMatching(/server had a problem/i) });
  });

  it("reports an unreachable network clearly", async () => {
    const { api } = await import("./client");
    api.defaults.adapter = async () => { const e = new Error("Network Error"); e.isAxiosError = true; e.config = {}; throw e; };
    await expect(apiGet("/x/")).rejects.toMatchObject({ code: "network", message: expect.stringMatching(/cannot reach the server/i) });
  });
});
