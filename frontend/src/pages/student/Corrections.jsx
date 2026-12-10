import { useState } from "react";
import { Link } from "react-router-dom";
import { Undo2 } from "lucide-react";
import { apiGet, apiPost } from "../../api/client";
import { Badge, Button, Card, PageHeader } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { ConfirmDialog } from "../../components/Modal";
import { FilterSelect } from "../../components/Fields";
import { useToast } from "../../context/ToastContext";
import { useAction, useApi } from "../../hooks/useApi";
import { errorMessage, formatDate, formatDateTime } from "../../utils/format";

export default function Corrections() {
  const toast = useToast();
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [withdrawing, setWithdrawing] = useState(null);
  const state = useApi(() => apiGet("/attendance/corrections/", { status: status || undefined, page }), [status, page]);
  const [withdraw, busy] = useAction(async () => {
    await apiPost(`/attendance/corrections/${withdrawing.id}/withdraw/`);
    toast.success("Request withdrawn.");
    setWithdrawing(null);
    state.reload();
  }, { onError: (e) => { toast.error(errorMessage(e)); setWithdrawing(null); state.reload(); } });
  return (
    <>
      <PageHeader title="Correction requests" subtitle="Requests you have sent about your attendance." />
      <p className="muted">To ask for a correction, open your <Link to="/student/history">attendance history</Link> and choose “Request correction” on the record.</p>
      <div className="filters">
        <FilterSelect label="Status" value={status} onChange={(v) => { setStatus(v); setPage(1); }} placeholder="Any status"
          options={["PENDING", "APPROVED", "REJECTED", "WITHDRAWN"].map((s) => ({ value: s, label: s[0] + s.slice(1).toLowerCase() }))} />
      </div>
      <Card flush>
        <DataTable caption="Correction requests" rows={state.data} loading={state.loading} error={state.error} onRetry={state.reload} pagination={state.pagination} onPage={setPage}
          emptyTitle="No correction requests" emptyText="You have not asked for any corrections."
          columns={[
            { key: "created_at", header: "Sent", render: (r) => formatDate(r.created_at) },
            { key: "course_code", header: "Course", render: (r) => <>{r.course_code}<div className="muted">{formatDate(r.session_date)}</div></> },
            { key: "change", header: "Change", render: (r) => <><Badge value={r.current_status} /> → <Badge value={r.requested_status} /></> },
            { key: "reason", header: "Your reason" },
            { key: "status", header: "Decision", render: (r) => <><Badge value={r.status} />{r.review_note && <div className="muted">{r.review_note}</div>}{r.reviewed_at && <div className="muted">{formatDateTime(r.reviewed_at)}</div>}</> },
          ]}
          actions={(r) => (r.status === "PENDING" ? <Button variant="secondary" size="small" icon={Undo2} onClick={() => setWithdrawing(r)}>Withdraw</Button> : null)} />
      </Card>
      {withdrawing && (
        <ConfirmDialog title="Withdraw this request?" message={`Your request to change ${withdrawing.course_code} attendance will be cancelled. You can send a new one later.`}
          confirmLabel="Withdraw request" loading={busy} onConfirm={withdraw} onClose={() => setWithdrawing(null)} />
      )}
    </>
  );
}
