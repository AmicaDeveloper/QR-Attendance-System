import { useEffect, useRef } from "react";

/** Call fn every `ms` milliseconds while the tab is visible (pauses in background tabs, refreshes on return). */
export function usePolling(fn, ms, enabled = true) {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    if (!enabled) return undefined;
    const tick = () => { if (document.visibilityState !== "hidden") ref.current(); };
    const id = setInterval(tick, ms);
    document.addEventListener("visibilitychange", tick);
    return () => { clearInterval(id); document.removeEventListener("visibilitychange", tick); };
  }, [ms, enabled]);
}
