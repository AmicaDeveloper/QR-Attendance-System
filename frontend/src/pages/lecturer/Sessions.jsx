import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { CalendarPlus, Pencil, QrCode, XCircle } from "lucide-react";
import { apiGet, apiPatch, apiPost } from "../../api/client";
import { Alert, Badge, Button, Card, PageHeader } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { ConfirmDialog, Modal } from "../../components/Modal";
import { FilterInput, FilterSelect, SelectField, TextField } from "../../components/Fields";
import { useToast } from "../../context/ToastContext";
import { useAction, useApi } from "../../hooks/useApi";
import { dayEndIso, dayStartIso } from "../../utils/dates";
import { errorMessage, formatDate, formatTime, toLocalInput } from "../../utils/format";

const STATUSES = ["SCHEDULED", "OPEN", "CLOSED", "CANCELLED"].map((s) => ({ value: s, label: s[0] + s.slice(1).toLowerCase() }));
const YEAR_OPTIONS = [
  { value: "1", label: "Year 1 (YR1)" },
  { value: "2", label: "Year 2 (YR2)" },
  { value: "3", label: "Year 3 (YR3)" },
  { value: "4", label: "Year 4 (YR4)" },
];

function defaultTimes() {
  const start = new Date();
  start.setMinutes(0, 0, 0);
  start.setHours(start.getHours() + 1);
  const end = new Date(start.getTime() + 60 * 60 * 1000);
  return [toLocalInput(start.toISOString()), toLocalInput(end.toISOString())];
}

function SessionForm({ session, courses, defaultCourse, onClose, onSaved }) {
  const toast = useToast();
  const [error, setError] = useState(null);
  const [start, end] = defaultTimes();
  const { register, handleSubmit, getValues, formState: { errors, isSubmitting } } = useForm({
    defaultValues: session
      ? { course: session.course, title: session.title, scheduled_start: toLocalInput(session.scheduled_start), scheduled_end: toLocalInput(session.scheduled_end), late_after_minutes: session.late_after_minutes ?? "" }
      : { course: defaultCourse || courses[0]?.value || "", title: "", scheduled_start: start, scheduled_end: end, late_after_minutes: "" },
  });
  const submit = async (v) => {
    setError(null);
    const body = { title: v.title.trim(), scheduled_start: new Date(v.scheduled_start).toISOString(), scheduled_end: new Date(v.scheduled_end).toISOString(),
      late_after_minutes: v.late_after_minutes === "" ? null : Number(v.late_after_minutes) };
    try {
      if (session) await apiPatch(`/attendance/sessions/${session.id}/`, body);
      else await apiPost("/attendance/sessions/", { ...body, course: v.course });
      toast.success(session ? "Session updated." : "Session scheduled.");
      onSaved();
    } catch (e) { setError(e); }
  };
  return (
    <Modal title={session ? "Edit session" : "Schedule a session"} onClose={onClose}>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      <form onSubmit={handleSubmit(submit)} noValidate>
        {!session && <SelectField label="Course" name="course" options={courses} register={(n) => register(n, { required: "Choose a course." })} error={errors.course?.message} placeholder="Choose a course" />}
        <TextField label="Title (optional)" name="title" maxLength={200} register={register} />
        <TextField label="Starts" name="scheduled_start" type="datetime-local" register={(n) => register(n, { required: "Enter the start time." })} error={errors.scheduled_start?.message} />
        <TextField label="Ends" name="scheduled_end" type="datetime-local"
          register={(n) => register(n, { required: "Enter the end time.", validate: (v) => new Date(v) > new Date(getValues("scheduled_start")) || "The end must be after the start." })} error={errors.scheduled_end?.message} />
        <TextField label="Late after (minutes)" name="late_after_minutes" type="number" min="0" max="180" hint="Optional. Leave empty to use the course's rule." register={register} />
        <div className="form-actions">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" icon={CalendarPlus} loading={isSubmitting}>{session ? "Save changes" : "Schedule"}</Button>
        </div>
      </form>
    </Modal>
  );
}

export default function Sessions() {
  const toast = useToast();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [course, setCourse] = useState(params.get("course") || "");
  const [year, setYear] = useState("");
  const [status, setStatus] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState(params.get("new") ? "new" : null);
  const [cancelling, setCancelling] = useState(null);
  const courses = useApi(() => apiGet("/courses/", { page_size: 100, ordering: "code" }), []);
  const state = useApi(() => apiGet("/attendance/sessions/", { course: course || undefined, year_of_study: year || undefined, status: status || undefined, from_: dayStartIso(from), to: dayEndIso(to), page, ordering: "-scheduled_start" }), [course, year, status, from, to, page]);
  const options = (courses.data || []).map((c) => ({ value: c.id, label: `${c.code} — ${c.title} (YR${c.year_of_study || 1})`, year: c.year_of_study }));
  const set = (fn) => (v) => { fn(v); setPage(1); };
  const [cancel, cancelling_] = useAction(async () => {
    await apiPost(`/attendance/sessions/${cancelling.id}/cancel/`);
    toast.success("Session cancelled.");
    setCancelling(null);
    state.reload();
  }, { onError: (e) => { toast.error(errorMessage(e)); setCancelling(null); } });
  const [open, opening] = useAction(async (s) => {
    await apiPost(`/attendance/sessions/${s.id}/open/`);
    navigate(`/lecturer/sessions/${s.id}/live`);
  }, { onError: (e) => toast.error(errorMessage(e)) });

  return (
    <>
      <PageHeader title="Sessions and QR codes" subtitle="Schedule class sessions across multiple course units and years (YR1–YR4), open attendance and project QR codes."
        actions={<Button icon={CalendarPlus} disabled={!options.length} onClick={() => setEditing("new")}>Schedule a session</Button>} />
      <div className="filters">
        <FilterSelect label="Course" value={course} onChange={set(setCourse)} options={options.map((o) => ({ value: o.value, label: o.label }))} placeholder="All courses" />
        <FilterSelect label="Year of study" value={year} onChange={set(setYear)} options={YEAR_OPTIONS} placeholder="All years (YR1–YR4)" />
        <FilterSelect label="Status" value={status} onChange={set(setStatus)} options={STATUSES} placeholder="Any status" />
        <FilterInput label="From" type="date" value={from} onChange={set(setFrom)} />
        <FilterInput label="To" type="date" value={to} onChange={set(setTo)} />
      </div>
      <Card flush>
        <DataTable caption="Sessions" rows={state.data} loading={state.loading} error={state.error} onRetry={state.reload} pagination={state.pagination} onPage={setPage}
          emptyTitle="No sessions found" emptyText="Schedule a session to start taking attendance."
          columns={[
            { key: "when", header: "When", render: (s) => <>{formatDate(s.scheduled_start)}<div className="muted">{formatTime(s.scheduled_start)}–{formatTime(s.scheduled_end)}</div></> },
            { key: "course_code", header: "Course", render: (s) => <>{s.course_code}<div className="muted">{s.title}</div></> },
            { key: "year_of_study", header: "Year", render: (s) => <Badge tone="info">{`YR${s.year_of_study || courses.data?.find(c => c.id === s.course)?.year_of_study || 1}`}</Badge> },
            { key: "status", header: "Status", render: (s) => <Badge value={s.status} /> },
          ]}
          actions={(s) => (
            <div className="row" style={{ justifyContent: "flex-end" }}>
              {s.status === "SCHEDULED" && <Button size="small" icon={QrCode} loading={opening} onClick={() => open(s)}>Open and show QR</Button>}
              {s.status === "OPEN" && <Link className="btn small" to={`/lecturer/sessions/${s.id}/live`}><QrCode size={16} aria-hidden="true" />Show QR and monitor</Link>}
              {s.status === "CLOSED" && <Link className="btn secondary small" to={`/lecturer/sessions/${s.id}/live`}>View</Link>}
              {s.status === "SCHEDULED" && <Button variant="ghost" size="small" icon={Pencil} onClick={() => setEditing(s)} aria-label={`Edit ${s.course_code} on ${formatDate(s.scheduled_start)}`}>Edit</Button>}
              {s.status === "SCHEDULED" && <Button variant="ghost" size="small" icon={XCircle} onClick={() => setCancelling(s)} aria-label={`Cancel ${s.course_code} on ${formatDate(s.scheduled_start)}`}>Cancel</Button>}
            </div>
          )} />
      </Card>
      {editing && courses.data && <SessionForm session={editing === "new" ? null : editing} courses={options} defaultCourse={course} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); state.reload(); }} />}
      {cancelling && <ConfirmDialog title="Cancel this session?" danger confirmLabel="Cancel session" loading={cancelling_} onConfirm={cancel} onClose={() => setCancelling(null)}
        message={`${cancelling.course_code} on ${formatDate(cancelling.scheduled_start)} will be cancelled and cannot be opened.`} />}
    </>
  );
}
