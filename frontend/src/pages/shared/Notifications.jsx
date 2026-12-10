import { useState } from "react";
import { Bell, BellRing, CheckCheck } from "lucide-react";
import { apiGet, apiPost } from "../../api/client";
import { Async, Badge, Button, Card, PageHeader, Alert } from "../../components/ui";
import { Pagination } from "../../components/DataTable";
import { useToast } from "../../context/ToastContext";
import { useApi, useAction } from "../../hooks/useApi";
import { BROWSER_PREF_KEY, NOTIFICATIONS_CHANGED } from "../../hooks/useNotifications";
import { formatDateTime, errorMessage } from "../../utils/format";

const TYPES = {
  ATTENDANCE_RECORDED: "Attendance", QR_INVALID: "QR code", DUPLICATE: "Attendance", CORRECTION_SUBMITTED: "Correction", CORRECTION_REVIEWED: "Correction",
  ATTENDANCE_CORRECTED: "Correction", SESSION_OPENED: "Session", SESSION_CLOSED: "Session", COURSE_ASSIGNMENT: "Course", LOW_ATTENDANCE: "Warning", ANNOUNCEMENT: "Announcement",
};
const TONES = { LOW_ATTENDANCE: "warn", QR_INVALID: "bad", DUPLICATE: "warn", ANNOUNCEMENT: "info" };
const notify = () => window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED));

function BrowserNotificationsCard() {
  const toast = useToast();
  const supported = typeof window !== "undefined" && "Notification" in window;
  const [permission, setPermission] = useState(supported ? Notification.permission : "unsupported");
  const [on, setOn] = useState(() => { try { return localStorage.getItem(BROWSER_PREF_KEY) === "1"; } catch { return false; } });
  if (!supported) return <Alert type="info">Your browser does not support desktop notifications. Notifications still appear here.</Alert>;
  const enable = async () => {
    const result = await Notification.requestPermission();
    setPermission(result);
    if (result === "granted") { localStorage.setItem(BROWSER_PREF_KEY, "1"); setOn(true); toast.success("Browser notifications enabled."); }
    else toast.info("Browser notifications were not enabled.");
  };
  const disable = () => { localStorage.removeItem(BROWSER_PREF_KEY); setOn(false); toast.info("Browser notifications turned off."); };
  return (
    <Card title="Browser notifications">
      <p className="muted">Optional. Your browser will ask for permission. Attendance confirmation never depends on these: it always appears in the app.</p>
      {permission === "denied" && <Alert type="warn">Notifications are blocked in your browser settings for this site.</Alert>}
      {permission === "granted" && on ? <Button variant="secondary" icon={BellRing} onClick={disable}>Turn off browser notifications</Button>
        : permission !== "denied" && <Button variant="secondary" icon={BellRing} onClick={enable}>Enable browser notifications</Button>}
    </Card>
  );
}

export default function Notifications() {
  const toast = useToast();
  const [filter, setFilter] = useState("all");
  const [page, setPage] = useState(1);
  const state = useApi(() => apiGet("/notifications/", { unread: filter === "unread" ? "true" : undefined, page }), [filter, page]);
  const [markAll, markingAll] = useAction(async () => {
    const { data } = await apiPost("/notifications/read-all/");
    toast.success(data.updated ? `Marked ${data.updated} as read.` : "Nothing to mark.");
    notify();
    state.reload();
  }, { onError: (e) => toast.error(errorMessage(e)) });
  const markOne = async (n) => {
    try { await apiPost(`/notifications/${n.id}/read/`); notify(); state.reload({ silent: true }); } catch (e) { toast.error(errorMessage(e)); }
  };
  return (
    <>
      <PageHeader title="Notifications" subtitle="Your messages and alerts, newest first."
        actions={<Button variant="secondary" icon={CheckCheck} loading={markingAll} onClick={markAll}>Mark all as read</Button>} />
      <div className="tabs" role="tablist" aria-label="Filter notifications">
        {[["all", "All"], ["unread", "Unread"]].map(([k, label]) => (
          <button key={k} type="button" role="tab" aria-selected={filter === k} onClick={() => { setFilter(k); setPage(1); }}>{label}</button>
        ))}
      </div>
      <div className="stack">
        <Async state={state} emptyTitle={filter === "unread" ? "You are all caught up" : "No notifications yet"} emptyText="New attendance activity will appear here.">
          {(items) => (
            <>
              <ul className="stack" style={{ listStyle: "none", padding: 0, margin: 0 }} aria-label="Notifications">
                {items.map((n) => (
                  <li key={n.id} className={`card notif ${n.read ? "" : "unread"}`}>
                    <div className="row between">
                      <div className="row"><Bell size={16} aria-hidden="true" /><strong>{n.title}</strong><Badge tone={TONES[n.type] || ""}>{TYPES[n.type] || n.type}</Badge>{!n.read && <Badge tone="info">New</Badge>}</div>
                      <span className="muted">{formatDateTime(n.created_at)}</span>
                    </div>
                    {n.body && <p style={{ margin: "0.4rem 0 0" }}>{n.body}</p>}
                    {!n.read && <div style={{ marginTop: "0.5rem" }}><Button variant="ghost" size="small" onClick={() => markOne(n)}>Mark as read</Button></div>}
                  </li>
                ))}
              </ul>
              <Pagination pagination={state.pagination} onPage={setPage} />
            </>
          )}
        </Async>
        <BrowserNotificationsCard />
      </div>
    </>
  );
}
