import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { Download, Expand, Lock, PlayCircle, UserPlus, X } from "lucide-react";
import { apiDownload, apiGet, apiPost } from "../../api/client";
import { Alert, Async, Badge, Button, Card, PageHeader, StatCard } from "../../components/ui";
import { ConfirmDialog, Modal } from "../../components/Modal";
import { SelectField, TextField } from "../../components/Fields";
import RemoteSelect from "../../components/RemoteSelect";
import { useToast } from "../../context/ToastContext";
import { useAction, useApi } from "../../hooks/useApi";
import { usePolling } from "../../hooks/usePolling";
import { useQrRotation } from "../../hooks/useQrRotation";
import { errorMessage, formatDate, formatDateTime, formatPercent, formatTime, METHOD_LABEL } from "../../utils/format";

function useWakeLock(active) {
  useEffect(() => {
    if (!active || !navigator.wakeLock?.request) return undefined;
    let sentinel = null;
    let released = false;
    navigator.wakeLock.request("screen").then((s) => { if (released) s.release?.(); else sentinel = s; }).catch(() => {}); // keeps a projector from sleeping; optional
    return () => { released = true; sentinel?.release?.().catch?.(() => {}); };
  }, [active]);
}

function ManualEntryModal({ session, onClose, onDone }) {
  const toast = useToast();
  const [student, setStudent] = useState(null);
  const [error, setError] = useState(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({ defaultValues: { status: "MANUAL_ENTRY", reason: "" } });
  const submit = async (v) => {
    setError(null);
    try {
      await apiPost("/attendance/records/manual/", { session: session.id, student: student.value, status: v.status, reason: v.reason.trim() });
      toast.success(`Attendance recorded manually for ${student.label.split(" — ")[0]}.`);
      onDone();
    } catch (e) { setError(e); }
  };
  return (
    <Modal title="Record attendance manually" onClose={onClose}>
      <p className="muted">For students who cannot scan: no compatible phone, camera or connection problems, or accessibility needs. It is marked as a manual entry with your name and the reason, and counts the same as a scan.</p>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      <form onSubmit={(e) => { setError(student ? null : { message: "Choose a student first." }); if (!student) { e.preventDefault(); handleSubmit(() => {})(e); return; } handleSubmit(submit)(e); }} noValidate>
        <RemoteSelect label="Student" value={student} onChange={setStudent} placeholder="Search by name or registration number"
          load={(q) => apiGet("/enrolments/", { course: session.course, status: "ACTIVE", search: q, page_size: 10 }).then((r) => r.data.map((e) => ({ value: e.student, label: `${e.student_registration_number} — ${e.student_name}` })))} />
        <SelectField label="Mark as" name="status" register={register} options={[{ value: "MANUAL_ENTRY", label: "Present (manual entry)" }, { value: "PRESENT", label: "Present" }, { value: "LATE", label: "Late" }, { value: "EXCUSED", label: "Excused" }]} />
        <TextField label="Reason" name="reason" hint="For example: phone battery dead. At least 5 characters." maxLength={500}
          register={(n) => register(n, { required: "Give a reason.", minLength: { value: 5, message: "Please give at least 5 characters." } })} error={errors.reason?.message} />
        <div className="form-actions"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" icon={UserPlus} loading={isSubmitting}>Record attendance</Button></div>
      </form>
    </Modal>
  );
}

function Projector({ session, rotation, onExit, live }) {
  useEffect(() => {
    const onKey = (e) => { if (e.key === "Escape") onExit(); };
    document.addEventListener("keydown", onKey);
    document.documentElement.requestFullscreen?.().catch?.(() => {});
    return () => { document.removeEventListener("keydown", onKey); if (document.fullscreenElement) document.exitFullscreen?.().catch?.(() => {}); };
  }, [onExit]);
  return (
    <div role="dialog" aria-modal="true" aria-label="QR code for projector" style={{ position: "fixed", inset: 0, background: "#ffffff", color: "#0f172a", zIndex: 500, display: "grid", placeItems: "center", padding: "1rem", textAlign: "center" }}>
      <div className="qr-display projector">
        <h1 style={{ margin: 0, color: "#0f172a" }}>{session.course_code} · scan to record attendance</h1>
        {rotation.qr && <img src={rotation.qr.image} alt="Attendance QR code. Scan it with the attendance page on your phone." />}
        <p className="live-count" style={{ color: "#0f172a" }} aria-live="polite">{live ? `${live.present + live.late + live.manual} / ${live.enrolled} checked in` : ""}</p>
        <p className="muted" style={{ color: "#475569" }}>The code changes every {rotation.ttl ? Math.round(rotation.ttl) : "few"} seconds. New code in {rotation.refreshIn}s.</p>
        <Button variant="secondary" icon={X} onClick={onExit}>Exit projector mode</Button>
      </div>
    </div>
  );
}

export default function SessionLive() {
  const { id } = useParams();
  const toast = useToast();
  const session = useApi(() => apiGet(`/attendance/sessions/${id}/`), [id]);
  const s = session.data;
  const isOpen = s?.status === "OPEN";
  const live = useApi(() => apiGet(`/attendance/sessions/${id}/live/`), [id, s?.status], { enabled: Boolean(s) && ["OPEN", "CLOSED"].includes(s.status) });
  usePolling(() => live.reload({ silent: true }), 4000, isOpen);
  const rotation = useQrRotation(id, isOpen);
  useWakeLock(isOpen);
  const [projector, setProjector] = useState(false);
  const [manual, setManual] = useState(false);
  const [closing, setClosing] = useState(false);
  const [summary, setSummary] = useState(null);

  const [open, opening] = useAction(async () => { await apiPost(`/attendance/sessions/${id}/open/`); toast.success("Attendance is open."); session.reload(); }, { onError: (e) => toast.error(errorMessage(e)) });
  const [close, closingBusy] = useAction(async () => {
    const { data } = await apiPost(`/attendance/sessions/${id}/close/`);
    setSummary(data.summary); setClosing(false); setProjector(false); session.reload();
  }, { onError: (e) => { toast.error(errorMessage(e)); setClosing(false); session.reload(); } });
  const [download, downloading] = useAction(async () => { toast.success(`Downloaded ${await apiDownload("/reports/sessions/", { session: id, output: "pdf" }, "session-report.pdf")}`); }, { onError: (e) => toast.error(errorMessage(e)) });

  return (
    <Async state={session} empty={() => false}>
      {(sess) => {
        const d = live.data;
        return (
          <>
            <PageHeader title={`${sess.course_code} · ${sess.title || "Class session"}`} subtitle={`${formatDate(sess.scheduled_start)} ${formatTime(sess.scheduled_start)}–${formatTime(sess.scheduled_end)} · ${sess.lecturer_name}`}
              actions={<><Badge value={sess.status} /><Link className="btn secondary" to="/lecturer/sessions">All sessions</Link></>} />
            {summary && <Alert type="success">Session closed. {summary.checked_in} of {summary.enrolled} students checked in; {summary.marked_absent} marked absent. You can still correct records within the correction window.</Alert>}
            <div className="grid cols-2" style={{ alignItems: "start" }}>
              <Card title="QR code">
                {sess.status === "SCHEDULED" && (
                  <div className="stack"><p>Open attendance to display the QR code. Students can then scan it.</p><Button icon={PlayCircle} loading={opening} onClick={() => open()}>Open attendance</Button></div>
                )}
                {sess.status === "CANCELLED" && <Alert type="warn">This session was cancelled.</Alert>}
                {sess.status === "CLOSED" && <p>Attendance is closed. Students can no longer scan for this session.</p>}
                {isOpen && (
                  <div className="qr-display">
                    {rotation.fatal && <Alert type="error">{rotation.fatal.message} <Button variant="secondary" size="small" onClick={() => session.reload()}>Refresh</Button></Alert>}
                    {rotation.error && !rotation.fatal && <Alert type={rotation.stale ? "error" : "warn"}>{rotation.stale ? "Connection problem: the code on screen may have expired. Reconnecting…" : "Connection problem. Retrying…"}</Alert>}
                    {rotation.qr ? <img src={rotation.qr.image} alt="Attendance QR code. Students scan it with the attendance page on their phones." /> : <p role="status"><span className="spinner" aria-hidden="true" /> Preparing the QR code…</p>}
                    {rotation.qr && <p className="muted" aria-live="off">New code in {rotation.refreshIn}s · each code is valid for {rotation.ttl}s</p>}
                    <div className="row" style={{ justifyContent: "center" }}>
                      <Button icon={Expand} onClick={() => setProjector(true)} disabled={!rotation.qr}>Projector mode</Button>
                      <Button variant="danger" icon={Lock} onClick={() => setClosing(true)}>Close attendance</Button>
                    </div>
                    <p className="muted">A scan shows a student's account submitted a valid code. It does not prove they are in the room, so watch the live list.</p>
                  </div>
                )}
              </Card>
              <Card title="Live attendance" actions={isOpen && <span className="muted" aria-live="polite">Updates every few seconds</span>}>
                {!d && live.loading && <p role="status"><span className="spinner" aria-hidden="true" /> Loading…</p>}
                {live.error && !d && <Alert type="error">{live.error.message}</Alert>}
                {d && (
                  <div className="stack">
                    <p className="live-count" aria-live="polite">{d.present + d.late + d.manual} <span className="muted" style={{ fontSize: "1rem" }}>of {d.enrolled} checked in · {formatPercent(d.attendance_percentage)}</span></p>
                    <div className="grid cols-3">
                      <StatCard label="Present" value={d.present} tone="good" /><StatCard label="Late" value={d.late} tone="warn" /><StatCard label="Manual" value={d.manual} />
                      <StatCard label="Excused" value={d.excused} /><StatCard label="Absent" value={d.absent} tone={d.absent ? "bad" : ""} /><StatCard label="Pending review" value={d.pending_review} />
                    </div>
                    <h3>Latest check-ins</h3>
                    {d.recent.length === 0 ? <p className="muted">Nobody has checked in yet.</p> : (
                      <ul className="activity" aria-label="Latest check-ins">
                        {d.recent.map((r) => (
                          <li key={r.record}><span><strong>{r.name}</strong> <span className="muted">{r.registration_number} · {METHOD_LABEL[r.method] || r.method}</span></span><span className="row"><Badge value={r.status} /><span className="muted">{formatTime(r.recorded_at)}</span></span></li>
                        ))}
                      </ul>
                    )}
                    <div className="row">
                      {["OPEN", "CLOSED"].includes(sess.status) && <Button variant="secondary" icon={UserPlus} onClick={() => setManual(true)}>Record manually</Button>}
                      {sess.status === "CLOSED" && <Button variant="secondary" icon={Download} loading={downloading} onClick={() => download()}>Session report (PDF)</Button>}
                      {sess.status === "CLOSED" && <Link className="btn secondary" to={`/lecturer/attendance?session=${id}`}>Review and correct records</Link>}
                    </div>
                  </div>
                )}
              </Card>
            </div>
            {projector && <Projector session={sess} rotation={rotation} live={d} onExit={() => setProjector(false)} />}
            {manual && <ManualEntryModal session={sess} onClose={() => setManual(false)} onDone={() => { setManual(false); live.reload({ silent: true }); }} />}
            {closing && <ConfirmDialog title="Close attendance?" danger confirmLabel="Close attendance" loading={closingBusy} onConfirm={() => close()} onClose={() => setClosing(false)}
              message="Students will no longer be able to scan. Anyone who has not checked in will be recorded as absent. You can correct records afterwards." />}
          </>
        );
      }}
    </Async>
  );
}
