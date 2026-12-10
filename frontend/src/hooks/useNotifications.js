import { useEffect, useRef, useState } from "react";
import { apiGet } from "../api/client";
import { usePolling } from "./usePolling";

export const NOTIFICATIONS_CHANGED = "kuqr:notifications-changed";
export const BROWSER_PREF_KEY = "kuqr.browserNotifications";
const supported = () => typeof window !== "undefined" && "Notification" in window;
export const browserNotificationsEnabled = () => {
  try { return supported() && Notification.permission === "granted" && localStorage.getItem(BROWSER_PREF_KEY) === "1"; } catch { return false; }
};

/** Polls the unread count. Shows a browser notification for new items only if the user explicitly enabled it. */
export function useUnreadCount(intervalMs = 30000) {
  const [count, setCount] = useState(0);
  const previous = useRef(null);
  const shown = useRef(new Set());

  const refresh = async () => {
    try {
      const { data } = await apiGet("/notifications/unread-count/");
      const next = data.unread;
      if (previous.current !== null && next > previous.current && browserNotificationsEnabled()) {
        const { data: fresh } = await apiGet("/notifications/", { unread: "true", page_size: 3 });
        fresh.filter((n) => !shown.current.has(n.id)).forEach((n) => { shown.current.add(n.id); new Notification(n.title, { body: n.body, tag: n.id }); });
      }
      previous.current = next;
      setCount(next);
    } catch { /* keep the last known count; the bell is not critical */ }
  };

  useEffect(() => {
    refresh();
    window.addEventListener(NOTIFICATIONS_CHANGED, refresh); // pages that mark items read refresh the bell at once
    return () => window.removeEventListener(NOTIFICATIONS_CHANGED, refresh);
  }, []);
  usePolling(refresh, intervalMs);
  return [count, refresh];
}
