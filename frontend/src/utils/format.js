const TZ = "Africa/Kampala";
const dateFmt = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric", timeZone: TZ });
const timeFmt = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: TZ });

export const formatDate = (v) => (v ? dateFmt.format(new Date(v)) : "—");
export const formatTime = (v) => (v ? timeFmt.format(new Date(v)) : "—");
export const formatDateTime = (v) => (v ? `${dateFmt.format(new Date(v))} ${timeFmt.format(new Date(v))}` : "—");
export const formatPercent = (v) => (v === null || v === undefined ? "—" : `${Number(v).toFixed(1)}%`);
export const percent = formatPercent;
export const initials = (name = "") => name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join("") || "?";

/** ISO string for the start/end of a local calendar day (inputs of type "date"). */
export const toIsoLocal = (value) => (value ? new Date(value).toISOString() : undefined);
/** "YYYY-MM-DDTHH:mm" for datetime-local inputs from an ISO string. */
export function toLocalInput(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export const STATUS = {
  PRESENT: { label: "Present", tone: "good" },
  LATE: { label: "Late", tone: "warn" },
  ABSENT: { label: "Absent", tone: "bad" },
  EXCUSED: { label: "Excused", tone: "info" },
  PENDING_REVIEW: { label: "Pending review", tone: "purple" },
  MANUAL_ENTRY: { label: "Manual entry", tone: "info" },
  SCHEDULED: { label: "Scheduled", tone: "" },
  OPEN: { label: "Open", tone: "good" },
  CLOSED: { label: "Closed", tone: "" },
  CANCELLED: { label: "Cancelled", tone: "bad" },
  PENDING: { label: "Pending", tone: "warn" },
  APPROVED: { label: "Approved", tone: "good" },
  REJECTED: { label: "Rejected", tone: "bad" },
  WITHDRAWN: { label: "Withdrawn", tone: "" },
  SUCCESS: { label: "Success", tone: "good" },
  FAILURE: { label: "Failure", tone: "bad" },
  DENIED: { label: "Denied", tone: "warn" },
  ACTIVE: { label: "Active", tone: "good" },
  DROPPED: { label: "Dropped", tone: "bad" },
  DONE: { label: "Ready", tone: "good" },
  FAILED: { label: "Failed", tone: "bad" },
  RUNNING: { label: "Running", tone: "info" },
  EXPIRED: { label: "Expired", tone: "" },
};
export const METHOD_LABEL = { QR: "QR scan", MANUAL: "Manual entry", SYSTEM: "System (at close)" };

/** Human message from any error thrown by the API layer, including field errors. */
export function errorMessage(err) {
  if (!err) return "";
  const d = err.details;
  if (d && typeof d === "object" && !Array.isArray(d)) {
    const parts = Object.entries(d).flatMap(([k, v]) => {
      const msgs = Array.isArray(v) ? v : [v];
      return msgs.filter((m) => typeof m === "string").map((m) => (["detail", "non_field_errors"].includes(k) ? m : `${k.replace(/_/g, " ")}: ${m}`));
    });
    if (parts.length) return parts.join(" ");
  }
  return err.message || "Something went wrong.";
}

/** Server field errors → { field: message } for react-hook-form. */
export function fieldErrors(err) {
  const d = err?.details;
  if (!d || typeof d !== "object" || Array.isArray(d)) return {};
  return Object.fromEntries(Object.entries(d).filter(([k]) => !["detail", "non_field_errors"].includes(k)).map(([k, v]) => [k, [].concat(v).join(" ")]));
}
