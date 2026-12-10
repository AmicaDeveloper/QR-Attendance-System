import { useState } from "react";
import { Eye, Filter, RefreshCw, ShieldCheck } from "lucide-react";
import { apiGet } from "../../api/client";
import { Alert, Async, Badge, Button, Card, PageHeader } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { Modal } from "../../components/Modal";
import { FilterInput, FilterSelect } from "../../components/Fields";
import { useApi } from "../../hooks/useApi";
import { useDebounce } from "../../hooks/useDebounce";
import { formatDateTime } from "../../utils/format";

function DetailModal({ log, onClose }) {
  return (
    <Modal title="Audit event details" onClose={onClose} wide>
      <div className="stack" style={{ gap: "1rem" }}>
        <div className="row between">
          <div>
            <strong style={{ fontSize: "1.1rem" }}>{log.action}</strong>
            <div className="muted">{formatDateTime(log.created_at)}</div>
          </div>
          <Badge
            tone={
              log.outcome === "SUCCESS"
                ? "good"
                : log.outcome === "DENIED"
                ? "warn"
                : "bad"
            }
          >
            {log.outcome}
          </Badge>
        </div>

        <div className="card" style={{ background: "var(--grey-50)" }}>
          <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "140px 1fr", gap: "0.5rem" }}>
            <dt className="muted">Actor:</dt>
            <dd><strong>{log.actor_label || "System"}</strong></dd>

            <dt className="muted">Target:</dt>
            <dd>{log.target_type ? `${log.target_type} #${log.target_id || ""}` : "—"}</dd>

            <dt className="muted">IP Address:</dt>
            <dd><code>{log.ip_address || "Internal"}</code></dd>

            <dt className="muted">User Agent:</dt>
            <dd style={{ wordBreak: "break-all", fontSize: "0.85rem" }}>{log.user_agent || "—"}</dd>
          </dl>
        </div>

        <h3>Event payload & metadata</h3>
        {(!log.metadata || Object.keys(log.metadata).length === 0) ? (
          <p className="muted">No additional metadata recorded with this event.</p>
        ) : (
          <pre
            style={{
              background: "var(--grey-50)",
              border: "1px solid var(--grey-200)",
              borderRadius: "var(--radius-sm)",
              padding: "0.75rem 1rem",
              fontSize: "0.85rem",
              overflowX: "auto",
              maxHeight: 280,
            }}
          >
            {JSON.stringify(log.metadata, null, 2)}
          </pre>
        )}

        <div className="form-actions">
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        </div>
      </div>
    </Modal>
  );
}

export default function AuditLogsView({ title = "Audit Logs", subtitle = "Immutable record of system security, authentication, and attendance events." }) {
  const [search, setSearch] = useState("");
  const [action, setAction] = useState("");
  const [outcome, setOutcome] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);
  const [viewing, setViewing] = useState(null);

  const q = useDebounce(search);
  const actionList = useApi(() => apiGet("/audit-logs/actions/"), []);

  const queryParams = {
    search: q || undefined,
    action: action || undefined,
    outcome: outcome || undefined,
    date_from: dateFrom ? `${dateFrom}T00:00:00Z` : undefined,
    date_to: dateTo ? `${dateTo}T23:59:59Z` : undefined,
    page,
    ordering: "-created_at",
  };

  const state = useApi(() => apiGet("/audit-logs/", queryParams), [q, action, outcome, dateFrom, dateTo, page]);

  const actionOpts = (actionList.data || []).map((a) => ({
    value: a.action,
    label: `${a.action} (${a.count})`,
  }));

  return (
    <>
      <PageHeader
        title={title}
        subtitle={subtitle}
        actions={
          <Button variant="secondary" icon={RefreshCw} onClick={state.reload}>
            Refresh
          </Button>
        }
      />

      <div className="filters">
        <FilterInput
          label="Search"
          placeholder="Actor or target ID"
          value={search}
          onChange={(v) => { setSearch(v); setPage(1); }}
        />
        <FilterSelect
          label="Action"
          value={action}
          onChange={(v) => { setAction(v); setPage(1); }}
          options={actionOpts}
          placeholder="All actions"
        />
        <FilterSelect
          label="Outcome"
          value={outcome}
          onChange={(v) => { setOutcome(v); setPage(1); }}
          options={[
            { value: "SUCCESS", label: "Success" },
            { value: "FAILURE", label: "Failure" },
            { value: "DENIED", label: "Denied" },
          ]}
          placeholder="All outcomes"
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
          caption="Security and system audit logs"
          rows={state.data}
          loading={state.loading}
          error={state.error}
          onRetry={state.reload}
          pagination={state.pagination}
          onPage={setPage}
          emptyTitle="No audit logs match"
          columns={[
            {
              key: "action",
              header: "Event action",
              render: (l) => (
                <>
                  <strong>{l.action}</strong>
                  {l.target_type && (
                    <div className="muted">{l.target_type} #{l.target_id || ""}</div>
                  )}
                </>
              ),
            },
            {
              key: "actor",
              header: "Actor",
              render: (l) => l.actor_label || <span className="muted">System</span>,
            },
            {
              key: "outcome",
              header: "Outcome",
              render: (l) => (
                <Badge
                  tone={
                    l.outcome === "SUCCESS"
                      ? "good"
                      : l.outcome === "DENIED"
                      ? "warn"
                      : "bad"
                  }
                >
                  {l.outcome}
                </Badge>
              ),
            },
            {
              key: "ip_address",
              header: "IP",
              render: (l) => <code>{l.ip_address || "—"}</code>,
            },
            {
              key: "created_at",
              header: "Timestamp",
              render: (l) => formatDateTime(l.created_at),
            },
          ]}
          actions={(l) => (
            <Button
              variant="ghost"
              size="small"
              icon={Eye}
              onClick={() => setViewing(l)}
              aria-label={`View details for ${l.action}`}
            >
              Details
            </Button>
          )}
        />
      </Card>

      {viewing && <DetailModal log={viewing} onClose={() => setViewing(null)} />}
    </>
  );
}
