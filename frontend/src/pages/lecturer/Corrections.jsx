import { useState } from "react";
import { useForm } from "react-hook-form";
import { Gavel } from "lucide-react";
import { apiGet, apiPost } from "../../api/client";
import { Alert, Badge, Button, Card, PageHeader } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { Modal } from "../../components/Modal";
import { FilterSelect, TextAreaField } from "../../components/Fields";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { errorMessage, formatDate, formatDateTime } from "../../utils/format";

function ReviewModal({ request, onClose, onDone }) {
  const toast = useToast();
  const [error, setError] = useState(null);
  const { register, handleSubmit, watch, formState: { errors, isSubmitting } } = useForm({ defaultValues: { decision: "APPROVE", note: "" } });
  const decision = watch("decision");
  const submit = async (v) => {
    setError(null);
    try {
      await apiPost(`/attendance/corrections/${request.id}/review/`, { decision: v.decision, note: v.note.trim() });
      toast.success(v.decision === "APPROVE" ? "Request approved and attendance updated." : "Request rejected.");
      onDone();
    } catch (e) { setError(e); }
  };
  return (
    <Modal title="Review correction request" onClose={onClose}>
      <p><strong>{request.student_name}</strong> ({request.student_registration_number})<br />{request.course_code} · {formatDate(request.session_date)}<br />
        <Badge value={request.current_status} /> → <Badge value={request.requested_status} /></p>
      <blockquote style={{ margin: "0 0 1rem", padding: "0.5rem 1rem", borderLeft: "4px solid var(--grey-300)" }}>{request.reason}</blockquote>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      <form onSubmit={handleSubmit(submit)} noValidate>
        <fieldset style={{ border: 0, padding: 0, margin: "0 0 1rem" }}>
          <legend style={{ fontWeight: 600, marginBottom: "0.5rem" }}>Decision</legend>
          <label className="checkbox"><input type="radio" value="APPROVE" {...register("decision")} /> Approve and change the attendance record</label>
          <label className="checkbox"><input type="radio" value="REJECT" {...register("decision")} /> Reject and leave the record as it is</label>
        </fieldset>
        <TextAreaField label={decision === "REJECT" ? "Reason for rejecting" : "Note (optional)"} name="note" maxLength={500}
          register={(n) => register(n, { validate: (v) => decision !== "REJECT" || v.trim().length >= 5 || "Give a reason for rejecting (at least 5 characters)." })} error={errors.note?.message} />
        <div className="form-actions"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" icon={Gavel} loading={isSubmitting}>Submit decision</Button></div>
      </form>
    </Modal>
  );
}

export default function Corrections() {
  const [status, setStatus] = useState("PENDING");
  const [page, setPage] = useState(1);
  const [reviewing, setReviewing] = useState(null);
  const state = useApi(() => apiGet("/attendance/corrections/", { status: status || undefined, page, ordering: "created_at" }), [status, page]);
  return (
    <>
      <PageHeader title="Correction requests" subtitle="Students ask for changes to their attendance here. You cannot review your own requests." />
      <div className="filters">
        <FilterSelect label="Status" value={status} onChange={(v) => { setStatus(v); setPage(1); }} placeholder="Any status"
          options={["PENDING", "APPROVED", "REJECTED", "WITHDRAWN"].map((s) => ({ value: s, label: s[0] + s.slice(1).toLowerCase() }))} />
      </div>
      <Card flush>
        <DataTable caption="Correction requests" rows={state.data} loading={state.loading} error={state.error} onRetry={state.reload} pagination={state.pagination} onPage={setPage}
          emptyTitle={status === "PENDING" ? "No requests waiting for review" : "No requests found"}
          columns={[
            { key: "created_at", header: "Sent", render: (r) => formatDate(r.created_at) },
            { key: "student", header: "Student", render: (r) => <>{r.student_name}<div className="muted">{r.student_registration_number}</div></> },
            { key: "course_code", header: "Course", render: (r) => <>{r.course_code}<div className="muted">{formatDate(r.session_date)}</div></> },
            { key: "change", header: "Change", render: (r) => <><Badge value={r.current_status} /> → <Badge value={r.requested_status} /></> },
            { key: "reason", header: "Reason" },
            { key: "status", header: "Decision", render: (r) => <><Badge value={r.status} />{r.reviewed_by_name && <div className="muted">{r.reviewed_by_name}, {formatDateTime(r.reviewed_at)}</div>}{r.review_note && <div className="muted">{r.review_note}</div>}</> },
          ]}
          actions={(r) => (r.status === "PENDING" ? <Button size="small" onClick={() => setReviewing(r)}>Review</Button> : null)} />
      </Card>
      {reviewing && <ReviewModal request={reviewing} onClose={() => setReviewing(null)} onDone={() => { setReviewing(null); state.reload(); }} />}
    </>
  );
}
