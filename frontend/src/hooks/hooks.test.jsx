import axios from "axios";
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useQrRotation } from "./useQrRotation";
import { usePolling } from "./usePolling";
import { fail, mockApi, ok } from "../test/mockApi";

const qr = (n, refresh = 25) => ok({ payload: `KUQR1.t${n}`, image: `data:image/png;base64,${n}`, expires_at: new Date(Date.now() + 30000).toISOString(), refresh_in_seconds: refresh, ttl_seconds: 30 });
const setVisibility = (state) => Object.defineProperty(document, "visibilityState", { value: state, configurable: true });
afterEach(() => { setVisibility("visible"); vi.useRealTimers(); });

describe("useQrRotation", () => {
  it("issues a code at once and a fresh one every refresh interval", async () => {
    vi.useFakeTimers();
    let n = 0;
    const { calls } = mockApi({ "POST /attendance/sessions/s1/qr/": () => qr(++n) });
    const { result } = renderHook(() => useQrRotation("s1", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(result.current.qr.payload).toBe("KUQR1.t1");
    expect(result.current.ttl).toBe(30);
    await act(async () => { await vi.advanceTimersByTimeAsync(24000); });
    expect(calls).toHaveLength(1); // not yet
    await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
    expect(calls).toHaveLength(2);
    expect(result.current.qr.payload).toBe("KUQR1.t2");
    await act(async () => { await vi.advanceTimersByTimeAsync(25000); });
    expect(result.current.qr.payload).toBe("KUQR1.t3");
  });

  it("does nothing while the session is not open", async () => {
    vi.useFakeTimers();
    const { calls } = mockApi({ "POST /attendance/sessions/s1/qr/": () => qr(1) });
    const { result } = renderHook(() => useQrRotation("s1", false));
    await act(async () => { await vi.advanceTimersByTimeAsync(60000); });
    expect(calls).toHaveLength(0);
    expect(result.current.qr).toBeNull();
  });

  it("keeps the last code on screen during a network problem and retries after 3 seconds", async () => {
    vi.useFakeTimers();
    let n = 0;
    const { calls } = mockApi({ "POST /attendance/sessions/s1/qr/": () => { n += 1; if (n === 2) throw new axios.AxiosError("Network Error", "ERR_NETWORK"); return qr(n); } });
    const { result } = renderHook(() => useQrRotation("s1", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { await vi.advanceTimersByTimeAsync(25000); });
    expect(calls).toHaveLength(2);
    expect(result.current.error?.code).toBe("network");
    expect(result.current.qr.payload).toBe("KUQR1.t1"); // the previous code stays visible
    expect(result.current.fatal).toBeNull();
    await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
    expect(calls).toHaveLength(3);
    expect(result.current.error).toBeNull();
    expect(result.current.qr.payload).toBe("KUQR1.t3");
  });

  it("marks the visible code stale once it has expired while offline", async () => {
    vi.useFakeTimers();
    let n = 0;
    mockApi({ "POST /attendance/sessions/s1/qr/": () => { if (++n > 1) throw new axios.AxiosError("Network Error", "ERR_NETWORK"); return qr(1); } });
    const { result } = renderHook(() => useQrRotation("s1", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(result.current.stale).toBe(false);
    await act(async () => { await vi.advanceTimersByTimeAsync(35000); });
    expect(result.current.stale).toBe(true);
    expect(result.current.secondsLeft).toBe(0);
  });

  it("stops for good when the server says the session is no longer open", async () => {
    vi.useFakeTimers();
    let n = 0;
    const { calls } = mockApi({ "POST /attendance/sessions/s1/qr/": () => (++n === 1 ? qr(1) : fail(409, "session_conflict", "QR codes are only available while the session is open.")) });
    const { result } = renderHook(() => useQrRotation("s1", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    await act(async () => { await vi.advanceTimersByTimeAsync(25000); });
    expect(result.current.fatal.code).toBe("session_conflict");
    await act(async () => { await vi.advanceTimersByTimeAsync(120000); });
    expect(calls).toHaveLength(2); // no endless retrying
  });

  it("refreshes immediately when a throttled background tab becomes visible again", async () => {
    vi.useFakeTimers();
    let n = 0;
    const { calls } = mockApi({ "POST /attendance/sessions/s1/qr/": () => qr(++n) });
    renderHook(() => useQrRotation("s1", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    setVisibility("hidden");
    vi.setSystemTime(Date.now() + 40000); // the browser slept the tab; the timer has not fired yet
    await act(async () => { setVisibility("visible"); document.dispatchEvent(new Event("visibilitychange")); await vi.advanceTimersByTimeAsync(0); });
    expect(calls).toHaveLength(2);
  });

  it("stops requesting codes when the page is left", async () => {
    vi.useFakeTimers();
    const { calls } = mockApi({ "POST /attendance/sessions/s1/qr/": () => qr(1) });
    const { unmount } = renderHook(() => useQrRotation("s1", true));
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(120000); });
    expect(calls).toHaveLength(1);
  });
});

describe("usePolling", () => {
  it("calls the function on an interval, pauses in a hidden tab and refreshes on return", async () => {
    vi.useFakeTimers();
    const fn = vi.fn();
    renderHook(() => usePolling(fn, 4000, true));
    await act(async () => { await vi.advanceTimersByTimeAsync(8000); });
    expect(fn).toHaveBeenCalledTimes(2);
    setVisibility("hidden");
    await act(async () => { await vi.advanceTimersByTimeAsync(8000); });
    expect(fn).toHaveBeenCalledTimes(2);
    setVisibility("visible");
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); });
    expect(fn).toHaveBeenCalledTimes(3);
  });

  it("does not run when disabled and cleans up on unmount", async () => {
    vi.useFakeTimers();
    const fn = vi.fn();
    const { rerender, unmount } = renderHook(({ on }) => usePolling(fn, 1000, on), { initialProps: { on: false } });
    await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
    expect(fn).not.toHaveBeenCalled();
    rerender({ on: true });
    await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
    expect(fn).toHaveBeenCalledTimes(2);
    unmount();
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(fn).toHaveBeenCalledTimes(2);
  });
});
