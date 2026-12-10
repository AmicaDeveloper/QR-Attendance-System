import { useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { CalendarClock, CalendarPlus, FolderClock, Play, Square, XCircle } from "lucide-react";
import { apiGet, apiPost } from "../../api/client";
import { Alert, Badge, Button, Card, PageHeader } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { Modal } from "../../components/Modal";
import { FilterInput, FilterSelect, InputField, SelectField } from "../../components/Fields";
import { ConfirmDialog, useConfirmedAction } from "../../components/ResourceManager";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { useDebounce } from "../../hooks/useDebounce";
import { opt, useOptions } from "../../hooks/useOptions";
import { errorMessage, formatDate, formatDateTime } from "../../utils/format";

const STATUS_OPTS = [
  { value: "SCHEDULED", label: "Scheduled" },
  { value: "OPEN", label: "Open (Scanning)" },
  { value: "CLOSED", label: "Closed" },
  { value: "CANCELLED", label: "Cancelled" },
];

function ScheduleSessionModal({ onClose, onDone }) {
  const toast = useToast();
  const [error, setError] = useState(null);
  const [courses] = useOptions("/courses/", opt.course);
  const [lecturers] = useOptions("/lecturers/", (l) => ({ value: l.id, label: `${l.staff_id} — ${l.full_name}` }));

  const now = new Date();
  const startStr = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  const endStr = new Date(now.getTime() - now.getTimezoneOffset() * 60000 + 7200000).toISOString().slice(0, 16);

  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({
    defaultValues: {
      course: "",
      lecturer: "",
      title: "Lecture",
      scheduled_start: startStr,
      scheduled_end: endStr,
      late_after_minutes: 15,
    },
  });

  const submit = async (values) => {
    setError(null);
    try {
      const payload = {
        course: values.course,
        lecturer: values.lecturer || undefined,
        title: values.title.trim(),
        scheduled_start: new Date(values.scheduled_start).toISOString(),
        scheduled_end: new Date(values.scheduled_end).toISOString(),
        late_after_minutes: Number(values.late_after_minutes),
      };
      await apiPost("/attendance/sessions/", payload);
      toast.success("Attendance session scheduled.");
      onDone();
    } catch (e) {
      setError(e);
    }
  };

  return (
    <Modal title="Schedule class session" onClose={onClose}>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      <form onSubmit={handleSubmit(submit)} noValidate>
        <SelectField
          label="Course"
          name="course"
          required
          options={courses}
          register={(n) => register(n, { required: "Course is required." })}
          error={errors.course?.message}
        />
        <SelectField
          label="Lecturer (optional override)"
          name="lecturer"
          options={[{ value: "", label: "Course primary lecturer" }, ...lecturers]}
          register={register}
        />
        <InputField
          label="Session title"
          name="title"
          required
          register={(n) => register(n, { required: "Session title is required." })}
          error={errors.title?.message}
        />
        <div className="grid-2">
          <InputField
            label="Starts at"
            name="scheduled_start"
            type="datetime-local"
            required
            register={(n) => register(n, { required: "Start time required." })}
            error={errors.scheduled_start?.message}
          />
          <InputField
            label="Ends at"
            name="scheduled_end"
            type="datetime-local"
            required
            register={(n) => register(n, { required: "End time required." })}
            error={errors.scheduled_end?.message}
          />
        </div>
        <InputField
          label="Late threshold (minutes)"
          name="late_after_minutes"
          type="number"
          hint="Check-ins after this many minutes from session start are flagged LATE."
          register={register}
        />
        <div className="form-actions">
          <Button variant="secondary" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" icon={CalendarPlus} loading={isSubmitting}>
            Schedule session
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export default function Sessions({ basePath = "/admin" }) {
  const toast = useToast();
  const [course, setCourse] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [scheduling, setScheduling] = useState(false);

  const [courses] = useOptions("/courses/", opt.course);
  const q = useDebounce(search);

  const queryParams = {
    course: course || undefined,
    status: status || undefined,
    search: q || undefined,
    page,
    ordering: "-scheduled_start",
  };

  const state = useApi(() => apiGet("/attendance/sessions/", queryParams), [course, status, q, page]);

  const openAction = useConfirmedAction({
    run: (s) => apiPost(`/attendance/sessions/${s.id}/open/`),
    success: "Session opened for attendance check-ins.",
    onDone: state.reload,
  });

  const closeAction = useConfirmedAction({
    run: (s) => apiPost(`/attendance/sessions/${s.id}/close/`),
    success: "Session closed. Attendance finalized.",
    onDone: state.reload,
  });

  const cancelAction = useConfirmedAction({
    run: (s) => apiPost(`/attendance/sessions/${s.id}/cancel/`),
    success: "Session cancelled.",
    onDone: state.reload,
  });

  return (
    <>
      <PageHeader
        title="Class Sessions"
        subtitle="Manage timetabled class sessions, open attendance scanning, or close completed sessions."
        actions={
          <Button icon={CalendarPlus} onClick={() => setScheduling(true)}>
            Schedule session
          </Button>
        }
      />

      <div className="filters">
        <FilterSelect
          label="Course"
          value={course}
          onChange={(v) => { setCourse(v); setPage(1); }}
          options={courses}
          placeholder="All courses"
        />
        <FilterSelect
          label="Status"
          value={status}
          onChange={(v) => { setStatus(v); setPage(1); }}
          options={STATUS_OPTS}
          placeholder="All statuses"
        />
        <FilterInput
          label="Search"
          placeholder="Session title or course code"
          value={search}
          onChange={(v) => { setSearch(v); setPage(1); }}
        />
      </div>

      <Card flush>
        <DataTable
          caption="Attendance sessions"
          rows={state.data}
          loading={state.loading}
          error={state.error}
          onRetry={state.reload}
          pagination={state.pagination}
          onPage={setPage}
          emptyTitle="No class sessions match"
          columns={[
            {
              key: "title",
              header: "Session",
              render: (s) => (
                <>
                  <strong>{s.title}</strong>
                  <div className="muted">{s.course_code} · {s.course_title}</div>
                </>
              ),
            },
            {
              key: "lecturer",
              header: "Lecturer",
              render: (s) => s.lecturer_name || <span className="muted">Unassigned</span>,
            },
            {
              key: "time",
              header: "Scheduled time",
              render: (s) => (
                <>
                  {formatDate(s.scheduled_start)}
                  <div className="muted">
                    {formatDateTime(s.scheduled_start).slice(-5)} – {formatDateTime(s.scheduled_end).slice(-5)}
                  </div>
                </>
              ),
            },
            {
              key: "status",
              header: "Status",
              render: (s) => (
                <Badge
                  tone={
                    s.status === "OPEN"
                      ? "good"
                      : s.status === "SCHEDULED"
                      ? "info"
                      : s.status === "CANCELLED"
                      ? "bad"
                      : ""
                  }
                >
                  {s.status}
                </Badge>
              ),
            },
          ]}
          actions={(s) => (
            <div className="row" style={{ justifyContent: "flex-end", gap: "0.25rem" }}>
              <Link
                to={`${basePath}/attendance?session=${s.id}`}
                className="btn ghost small"
                aria-label={`Attendance records for ${s.title}`}
              >
                <FolderClock size={16} aria-hidden="true" />
                Records
              </Link>
              {s.status === "SCHEDULED" && (
                <Button
                  variant="ghost"
                  size="small"
                  icon={Play}
                  onClick={() => openAction.ask(s)}
                  aria-label={`Open session ${s.title}`}
                >
                  Open
                </Button>
              )}
              {s.status === "OPEN" && (
                <Button
                  variant="ghost"
                  size="small"
                  icon={Square}
                  onClick={() => closeAction.ask(s)}
                  aria-label={`Close session ${s.title}`}
                >
                  Close
                </Button>
              )}
              {(s.status === "SCHEDULED" || s.status === "OPEN") && (
                <Button
                  variant="ghost"
                  size="small"
                  icon={XCircle}
                  onClick={() => cancelAction.ask(s)}
                  aria-label={`Cancel session ${s.title}`}
                >
                  Cancel
                </Button>
              )}
            </div>
          )}
        />
      </Card>

      {scheduling && (
        <ScheduleSessionModal
          onClose={() => setScheduling(false)}
          onDone={() => { setScheduling(false); state.reload(); }}
        />
      )}

      {openAction.target && (
        <ConfirmDialog
          title="Open attendance session?"
          confirmLabel="Open session"
          loading={openAction.busy}
          onConfirm={openAction.confirm}
          onClose={openAction.cancel}
          message={`Opening "${openAction.target.title}" allows students to scan active QR codes. An active QR token rotation will begin.`}
        />
      )}

      {closeAction.target && (
        <ConfirmDialog
          title="Close attendance session?"
          confirmLabel="Close session"
          loading={closeAction.busy}
          onConfirm={closeAction.confirm}
          onClose={closeAction.cancel}
          message={`Closing "${closeAction.target.title}" marks all unrecorded enrolled students as ABSENT and finalizes records.`}
        />
      )}

      {cancelAction.target && (
        <ConfirmDialog
          title="Cancel attendance session?"
          danger
          confirmLabel="Cancel session"
          loading={cancelAction.busy}
          onConfirm={cancelAction.confirm}
          onClose={cancelAction.cancel}
          message={`Are you sure you want to cancel "${cancelAction.target.title}"? Scheduled students will no longer be able to check in.`}
        />
      )}
    </>
  );
}
