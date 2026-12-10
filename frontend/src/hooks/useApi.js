import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Load data with loading / error / empty handling.
 * fetcher: () => Promise<{data, pagination}>. Re-runs when `deps` change; stale responses are ignored.
 */
export function useApi(fetcher, deps = [], { enabled = true } = {}) {
  const [state, setState] = useState({ data: null, pagination: null, loading: enabled, error: null });
  const runId = useRef(0);
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  const run = useCallback(async ({ silent = false } = {}) => {
    const id = ++runId.current;
    if (!silent) setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const res = await fetcherRef.current();
      if (id === runId.current) setState({ data: res.data, pagination: res.pagination ?? null, loading: false, error: null });
    } catch (error) {
      if (id === runId.current) setState((s) => ({ ...s, loading: false, error: silent ? s.error : error }));
    }
  }, []);

  useEffect(() => {
    if (enabled) run();
    return () => { runId.current += 1; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, ...deps]);

  return { ...state, reload: run, setData: (data) => setState((s) => ({ ...s, data })) };
}

/**
 * Wrap an async action with a loading flag. Errors never escape as unhandled rejections:
 * they go to `onError` (e.g. show a toast) and the call resolves to undefined.
 */
export function useAction(fn, { onError } = {}) {
  const [loading, setLoading] = useState(false);
  const fnRef = useRef(fn);
  const errRef = useRef(onError);
  fnRef.current = fn;
  errRef.current = onError;
  const run = useCallback(async (...args) => {
    setLoading(true);
    try {
      return await fnRef.current(...args);
    } catch (error) {
      if (errRef.current) errRef.current(error); else console.error(error);
      return undefined;
    } finally {
      setLoading(false);
    }
  }, []);
  return [run, loading];
}
