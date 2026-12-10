import "@testing-library/jest-dom/vitest";
import { afterEach, beforeEach, vi } from "vitest";
import { cleanup, configure } from "@testing-library/react";
import { tokenStore } from "../api/client";

// Pages are lazy-loaded chunks (the dashboards bundle the charting library); under CPU load their first import can exceed the 1 s default.
configure({ asyncUtilTimeout: 10000 });

// jsdom has no matchMedia: default to a desktop viewport; tests can override via setViewport().
const state = { wide: true };
window.__setWide = (v) => { state.wide = v; };
window.matchMedia = (query) => ({
  matches: /min-width/.test(query) ? state.wide : false,
  media: query, onchange: null,
  addEventListener: () => {}, removeEventListener: () => {}, addListener: () => {}, removeListener: () => {}, dispatchEvent: () => false,
});
window.scrollTo = () => {};
URL.createObjectURL = vi.fn(() => "blob:test");
URL.revokeObjectURL = vi.fn();

beforeEach(() => { tokenStore.set(null); state.wide = true; localStorage.clear(); });
afterEach(() => { cleanup(); vi.useRealTimers(); });

globalThis.ResizeObserver = globalThis.ResizeObserver || class { observe() {} unobserve() {} disconnect() {} };
