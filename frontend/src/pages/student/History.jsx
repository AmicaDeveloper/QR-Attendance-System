import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { Eye, FileClock } from "lucide-react";
import { apiGet, apiPost } from "../../api/client";
import { Alert, Async, Badge, Button, Card, PageHeader } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { Modal } from "../../components/Modal";
import { FilterInput, FilterSelect, SelectField, TextAreaField } from "../../components/Fields";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { dayEndIso, dayStartIso } from "../../utils/dates";
import { errorMessage, formatDate, formatDateTime, METHOD_LABEL, STATUS } from "../../utils/format";

const STATUS_OPTIONS = ["PRESENT", "LATE", "ABSENT", "EXCUSED", "PENDING_REVIEW", "MANUAL_ENTRY"].map((s) => ({ value: s, label: STATUS[s].label }));
const REQUESTABLE = ["PRESENT", "LATE", "EXCUSED"];
const canRequest = (r) => ["ABSENT", "LATE", "PENDING_REVIEW"].includes(r.status) && !r.pending_correction;

function CorrectionModal({ record, onClose, onDone }) {
  const toast = useToast();
  const [error, setError] = useState(null);
  const options = REQUESTABLE.filter((s) => s !== record.status).map((s) => ({ value: s, label: STATUS[s].label }));
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({ defaultValues: { requested_status: options[0]?.value, reason: "" } });
  const submit = async (values) => {
    setError(null);
    try {
      await apiPost("/attendance/corrections/", { record: record.id, requested_status: values.requested_status, reason: values.reason.trim() });
      toast.success("Correction request sent. You will be notified of the decision.");
      onDone();
    } catch (e) { setError(e); }
  };
  return (
    <Modal title="Request a correction" onClose={onClose}>
      <p className="muted"><strong>{record.course_code}</strong> · {formatDate(record.session_date)} · currently <Badge value={record.status} /></p>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      <form onSubmit={handleSubmit(submit)} noValidate>
        <SelectField label="What should it be?" name="requested_status" options={options} register={register} />
        <TextAreaField label="Why?" name="reason" hint="Explain what happened. At least 10 characters." maxLength={1000}
          register={(n) => register(n, { required: "Explain why this should be corrected.", minLength: { value: 10, message: "Please give at least 10 characters." }, maxLength: 1000 })} error={errors.reason?.message} />
        <div className="form-actions">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" icon={FileClock} loading={isSubmitting}>Send request</Button>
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
          <div className="stack">
            <dl style={{ display: "grid", gridTemplateColumns: "max-content 1fr", gap: "0.35rem 1rem", margin: 0 }}>
              <dt className="muted">Course</dt><dd>{r.course_code}</dd>
              <dt className="muted">Session</dt><dd>{r.session_title || "—"} · {formatDateTime(r.session_date)}</dd>
              <dt className="muted">Status</dt><dd><Badge value={r.status} /></dd>
              <dt className="muted">Recorded</dt><dd>{METHOD_LABEL[r.method] || r.method} · {formatDateTime(r.recorded_at)}</dd>
            </dl>
            <h3>History of changes</h3>
            {r.revisions.length === 0 ? <p className="muted">This record has not been changed since it was created.</p> : (
              <ol className="activity">
                {r.revisions.map((v) => (
                  <li key={v.id}><span><Badge value={v.previous_status} /> → <Badge value={v.new_status} /><div className="muted">{v.reason}</div></span><span className="muted">{formatDateTime(v.created_at)}</span></li>
                ))}
              </ol>
            )}
          </div>
        )}
      </Async>
    </Modal>
  );
}

export default function AttendanceHistory() {
  const [params] = useSearchParams();
  const [course, setCourse] = useState(params.get("course") || "");
  const [status, setStatus] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [page, setPage] = useState(1);
  const [correcting, setCorrecting] = useState(null);
  const [viewing, setViewing] = useState(null);
  const courses = useApi(() => apiGet("/courses/", { page_size: 100, ordering: "code" }), []);
  const records = useApi(
    () => apiGet("/attendance/records/", { course: course || undefined, status: status || undefined, date_from: dayStartIso(from), date_to: dayEndIso(to), page, ordering: "-session__scheduled_start" }),
    [course, status, from, to, page],
  );
  const set = (fn) => (v) => { fn(v); setPage(1); };
  return (
    <>
      <PageHeader title="Attendance history" subtitle="Every session recorded for you. If something is wrong, you can ask for a correction." />
      <div className="filters">
        <FilterSelect label="Course" value={course} onChange={set(setCourse)} options={(courses.data || []).map((c) => ({ value: c.id, label: c.code }))} placeholder="All courses" />
        <FilterSelect label="Status" value={status} onChange={set(setStatus)} options={STATUS_OPTIONS} placeholder="Any status" />
        <FilterInput label="From" type="date" value={from} onChange={set(setFrom)} />
        <FilterInput label="To" type="date" value={to} onChange={set(setTo)} />
      </div>
      <Card flush>
        <DataTable caption="Attendance records" rows={records.data} loading={records.loading} error={records.error} onRetry={records.reload}
          pagination={records.pagination} onPage={setPage} emptyTitle="No attendance records match" emptyText="Records appear here after a session closes or when you check in."
          columns={[
            { key: "session_date", header: "Date", render: (r) => formatDate(r.session_date) },
            { key: "course_code", header: "Course" },
            { key: "session_title", header: "Session", render: (r) => r.session_title || "—" },
            { key: "status", header: "Status", render: (r) => <><Badge value={r.status} />{r.pending_correction && <> <Badge tone="warn">Correction pending</Badge></>}</> },
            { key: "method", header: "Recorded by", render: (r) => METHOD_LABEL[r.method] || r.method },
            { key: "recorded_at", header: "Recorded at", render: (r) => formatDateTime(r.recorded_at) },
          ]}
          actions={(r) => (
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <Button variant="ghost" size="small" icon={Eye} onClick={() => setViewing(r.id)} aria-label={`Details for ${r.course_code} on ${formatDate(r.session_date)}`}>Details</Button>
              {canRequest(r) && <Button variant="secondary" size="small" onClick={() => setCorrecting(r)} aria-label={`Request correction for ${r.course_code} on ${formatDate(r.session_date)}`}>Request correction</Button>}
            </div>
          )} />
      </Card>
      {correcting && <CorrectionModal record={correcting} onClose={() => setCorrecting(null)} onDone={() => { setCorrecting(null); records.reload(); }} />}
      {viewing && <DetailModal id={viewing} onClose={() => setViewing(null)} />}
    </>
  );
}
