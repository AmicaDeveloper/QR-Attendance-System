import { useCallback, useEffect, useRef, useState } from "react";
import { apiPost } from "../api/client";

/**
 * Keeps a fresh rotating QR code for an OPEN session.
 * - Requests a new token every `refresh_in_seconds` (the server sets this from the attendance rules).
 * - A temporary network problem keeps the last code on screen and retries every 3 s; `stale` turns true once that code has expired.
 * - A definite refusal (session closed, no permission) stops rotation and sets `fatal`.
 * - Returning to a hidden tab refreshes at once if the timer was throttled.
 */
export function useQrRotation(sessionId, active) {
  const [qr, setQr] = useState(null);
  const [error, setError] = useState(null);
  const [fatal, setFatal] = useState(null);
  const [now, setNow] = useState(() => Date.now());
  const timer = useRef(null);
  const nextAt = useRef(0);
  const alive = useRef(true);
  const busy = useRef(false);

  const schedule = useCallback((ms, run) => {
    clearTimeout(timer.current);
    nextAt.current = Date.now() + ms;
    timer.current = setTimeout(run, ms);
  }, []);

  const issue = useCallback(async () => {
    if (busy.current || !alive.current) return;
    busy.current = true;
    try {
      const { data } = await apiPost(`/attendance/sessions/${sessionId}/qr/`);
      if (!alive.current) return;
      setQr({ ...data, receivedAt: Date.now() });
      setError(null);
      schedule(Math.max(3, data.refresh_in_seconds) * 1000, issue);
    } catch (e) {
      if (!alive.current) return;
      if ([401, 403, 404, 409].includes(e.status) && e.code !== "session_expired") {
        setFatal(e);
      } else if (e.code === "session_expired") {
        setFatal(e);
      } else {
        setError(e);
        schedule(3000, issue);
      }
    } finally {
      busy.current = false;
    }
  }, [sessionId, schedule]);

  useEffect(() => {
    alive.current = true;
    if (!active) return undefined;
    setFatal(null);
    issue();
    const tick = setInterval(() => setNow(Date.now()), 1000);
    const onVisible = () => { if (document.visibilityState === "visible" && Date.now() >= nextAt.current) issue(); };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      alive.current = false;
      clearTimeout(timer.current);
      clearInterval(tick);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [active, issue]);

  const expiresAt = qr ? new Date(qr.expires_at).getTime() : 0;
  const stale = Boolean(qr) && now > expiresAt + (qr.grace_ms ?? 0);
  const secondsLeft = qr ? Math.max(0, Math.ceil((expiresAt - now) / 1000)) : 0;
  const refreshIn = qr ? Math.max(0, Math.ceil((nextAt.current - now) / 1000)) : 0;
  return { qr, error, fatal, stale, secondsLeft, refreshIn, ttl: qr?.ttl_seconds ?? 0, reissue: issue };
}
