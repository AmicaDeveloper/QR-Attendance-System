import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { Eye, Pencil } from "lucide-react";
import { apiGet, apiPost } from "../../api/client";
import { Alert, Async, Badge, Button, Card, PageHeader } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { Modal } from "../../components/Modal";
import { FilterInput, FilterSelect, SelectField, TextAreaField } from "../../components/Fields";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { useDebounce } from "../../hooks/useDebounce";
import { dayEndIso, dayStartIso } from "../../utils/dates";
import { errorMessage, formatDate, formatDateTime, METHOD_LABEL, STATUS } from "../../utils/format";

const ALL = ["PRESENT", "LATE", "ABSENT", "EXCUSED", "PENDING_REVIEW", "MANUAL_ENTRY"];
const opts = (list) => list.map((s) => ({ value: s, label: STATUS[s]?.label || s }));

function CorrectModal({ record, onClose, onDone }) {
  const toast = useToast();
  const [error, setError] = useState(null);
  const options = opts(ALL.filter((s) => s !== record.status));
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({
    defaultValues: { status: options[0]?.value || "PRESENT", reason: "" },
  });

  const submit = async (v) => {
    setError(null);
    try {
      await apiPost(`/attendance/records/${record.id}/correct/`, {
        status: v.status,
        reason: v.reason.trim(),
      });
      toast.success("Attendance corrected. The change is kept in the record's history.");
      onDone();
    } catch (e) {
      setError(e);
    }
  };

  return (
    <Modal title="Correct attendance" onClose={onClose}>
      <p>
        <strong>{record.student_name}</strong> ({record.student_registration_number}) · {record.course_code} · {formatDate(record.session_date)}<br />
        Currently <Badge value={record.status} />
      </p>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      <form onSubmit={handleSubmit(submit)} noValidate>
        <SelectField label="Change to" name="status" options={options} register={register} />
        <TextAreaField
          label="Reason"
          name="reason"
          hint="Kept permanently with the change. At least 5 characters."
          maxLength={500}
          register={(n) => register(n, { required: "Give a reason.", minLength: { value: 5, message: "Please give at least 5 characters." } })}
          error={errors.reason?.message}
        />
        <div className="form-actions">
          <Button variant="secondary" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" icon={Pencil} loading={isSubmitting}>
            Save correction
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function DetailModal({ id, onClose }) {
  const state = useApi(() => apiGet(`/attendance/records/${id}/`), [id]);
  return (
    <Modal title="Attendance record" onClose={onClose} wide>
      <Async state={state} empty={() => false}>
        {(r) => (
          <div className="stack" style={{ gap: "1rem" }}>
            <p>
              <strong>{r.student_name}</strong> ({r.student_registration_number}) · {r.course_code} · {formatDateTime(r.session_date)}<br />
              <Badge value={r.status} /> {METHOD_LABEL[r.method] || r.method} · {formatDateTime(r.recorded_at)}
              {r.operator_name ? ` · by ${r.operator_name}` : ""}
              {r.reason ? ` · “${r.reason}”` : ""}
            </p>
            <h3>History of changes</h3>
            {(!r.revisions || r.revisions.length === 0) ? (
              <p className="muted">Not changed since it was created.</p>
            ) : (
              <ol className="activity" aria-label="Change history">
                {r.revisions.map((v) => (
                  <li key={v.id}>
                    <span>
                      <Badge value={v.previous_status} /> → <Badge value={v.new_status} />{" "}
                      <span className="muted">by {v.actor_name}</span>
                      <div className="muted">{v.reason}</div>
                    </span>
                    <span className="muted">{formatDateTime(v.created_at)}</span>
                  </li>
                ))}
              </ol>
            )}
          </div>
        )}
      </Async>
    </Modal>
  );
}

export default function AttendanceRecords({ basePath = "/admin" }) {
  const [params] = useSearchParams();
  const [course, setCourse] = useState(params.get("course") || "");
  const session = params.get("session") || "";
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState(1);
  const [correcting, setCorrecting] = useState(null);
  const [viewing, setViewing] = useState(null);

  const q = useDebounce(search);
  const courses = useApi(() => apiGet("/courses/", { page_size: 100, ordering: "code" }), []);
  const records = useApi(
    () =>
      apiGet("/attendance/records/", {
        course: course || undefined,
        session: session || undefined,
        status: status || undefined,
        search: q || undefined,
        date_from: dayStartIso(from),
        date_to: dayEndIso(to),
        page,
        ordering: "-session__scheduled_start",
      }),
    [course, session, status, q, from, to, page]
  );

  const set = (fn) => (v) => { fn(v); setPage(1); };

  return (
    <>
      <PageHeader
        title="Attendance Records"
        subtitle="Auditable attendance logs. Every modification records the previous status, actor, reason, and timestamp."
      />
      {session && (
        <Alert type="info">
          Showing records for a specific session. <Link to={`${basePath}/attendance`}>Show all records</Link>
        </Alert>
      )}
      <div className="filters">
        <FilterSelect
          label="Course"
          value={course}
          onChange={set(setCourse)}
          options={(courses.data || []).map((c) => ({ value: c.id, label: c.code }))}
          placeholder="All courses"
        />
        <FilterSelect
          label="Status"
          value={status}
          onChange={set(setStatus)}
          options={opts(ALL)}
          placeholder="Any status"
        />
        <FilterInput
          label="Student"
          value={search}
          onChange={set(setSearch)}
          placeholder="Name or reg. no."
        />
        <FilterInput label="From" type="date" value={from} onChange={set(setFrom)} />
        <FilterInput label="To" type="date" value={to} onChange={set(setTo)} />
      </div>
      <Card flush>
        <DataTable
          caption="Attendance records"
          rows={records.data}
          loading={records.loading}
          error={records.error}
          onRetry={records.reload}
          pagination={records.pagination}
          onPage={setPage}
          emptyTitle="No records match"
          emptyText="Records appear after students check in or a session closes."
          columns={[
            { key: "session_date", header: "Date", render: (r) => formatDate(r.session_date) },
            { key: "course_code", header: "Course" },
            {
              key: "student",
              header: "Student",
              render: (r) => (
                <>
                  {r.student_name}
                  <div className="muted">{r.student_registration_number}</div>
                </>
              ),
            },
            {
              key: "status",
              header: "Status",
              render: (r) => (
                <>
                  <Badge value={r.status} />
                  {r.pending_correction && <> <Badge tone="warn">Request pending</Badge></>}
                </>
              ),
            },
            { key: "method", header: "Method", render: (r) => METHOD_LABEL[r.method] || r.method },
          ]}
          actions={(r) => (
            <div className="row" style={{ justifyContent: "flex-end", gap: "0.25rem" }}>
              <Button
                variant="ghost"
                size="small"
                icon={Eye}
                onClick={() => setViewing(r.id)}
                aria-label={`Details for ${r.student_name}, ${formatDate(r.session_date)}`}
              >
                Details
              </Button>
              <Button
                variant="secondary"
                size="small"
                icon={Pencil}
                onClick={() => setCorrecting(r)}
                aria-label={`Correct ${r.student_name}, ${formatDate(r.session_date)}`}
              >
                Correct
              </Button>
            </div>
          )}
        />
      </Card>
      {correcting && (
        <CorrectModal
          record={correcting}
          onClose={() => setCorrecting(null)}
          onDone={() => { setCorrecting(null); records.reload(); }}
        />
      )}
      {viewing && <DetailModal id={viewing} onClose={() => setViewing(null)} />}
    </>
  );
}
