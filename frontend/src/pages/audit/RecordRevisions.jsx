import { useState } from "react";
import { History, RefreshCw } from "lucide-react";
import { apiGet } from "../../api/client";
import { Badge, Button, Card, PageHeader } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { FilterInput, FilterSelect } from "../../components/Fields";
import { useApi } from "../../hooks/useApi";
import { useDebounce } from "../../hooks/useDebounce";
import { formatDateTime, STATUS } from "../../utils/format";

const ALL = ["PRESENT", "LATE", "ABSENT", "EXCUSED", "PENDING_REVIEW", "MANUAL_ENTRY"];
const opts = ALL.map((s) => ({ value: s, label: STATUS[s]?.label || s }));

export default function RecordRevisions() {
  const [search, setSearch] = useState("");
  const [newStatus, setNewStatus] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);

  const q = useDebounce(search);

  const queryParams = {
    search: q || undefined,
    new_status: newStatus || undefined,
    date_from: dateFrom ? `${dateFrom}T00:00:00Z` : undefined,
    date_to: dateTo ? `${dateTo}T23:59:59Z` : undefined,
    page,
    ordering: "-created_at",
  };

  const state = useApi(() => apiGet("/attendance/revisions/", queryParams), [q, newStatus, dateFrom, dateTo, page]);

  return (
    <>
      <PageHeader
        title="Attendance Record Revisions"
        subtitle="Immutable database revision history documenting every attendance status alteration, the actor, and justification."
        actions={
          <Button variant="secondary" icon={RefreshCw} onClick={state.reload}>
            Refresh
          </Button>
        }
      />

      <div className="filters">
        <FilterInput
          label="Search"
          placeholder="Reg. no. or reason"
          value={search}
          onChange={(v) => { setSearch(v); setPage(1); }}
        />
        <FilterSelect
          label="New status"
          value={newStatus}
          onChange={(v) => { setNewStatus(v); setPage(1); }}
          options={opts}
          placeholder="Any status"
        />
        <FilterInput
          label="From date"
          type="date"
          value={dateFrom}
          onChange={(v) => { setDateFrom(v); setPage(1); }}
        />
        <FilterInput
          label="To date"
          type="date"
          value={dateTo}
          onChange={(v) => { setDateTo(v); setPage(1); }}
        />
      </div>

      <Card flush>
        <DataTable
          caption="Attendance record revision history"
          rows={state.data}
          loading={state.loading}
          error={state.error}
          onRetry={state.reload}
          pagination={state.pagination}
          onPage={setPage}
          emptyTitle="No revisions match"
          columns={[
            {
              key: "created_at",
              header: "Timestamp",
              render: (r) => formatDateTime(r.created_at),
            },
            {
              key: "student",
              header: "Student",
              render: (r) => (
                <>
                  <strong>{r.student_registration_number}</strong>
                  <div className="muted">{r.course_code}</div>
                </>
              ),
            },
            {
              key: "change",
              header: "Status change",
              render: (r) => (
                <div className="row" style={{ gap: "0.4rem" }}>
                  <Badge value={r.previous_status} />
                  <span>→</span>
                  <Badge value={r.new_status} />
                </div>
              ),
            },
            {
              key: "actor",
              header: "Changed by",
              render: (r) => r.actor_name || <span className="muted">System</span>,
            },
            {
              key: "reason",
              header: "Justification",
              render: (r) => (
                <div style={{ maxWidth: 300 }}>
                  {r.reason}
                  {r.correction_request && (
                    <div className="muted" style={{ fontSize: "0.78rem" }}>
                      Linked request #{r.correction_request}
                    </div>
                  )}
                </div>
              ),
            },
          ]}
        />
      </Card>
    </>
  );
}
