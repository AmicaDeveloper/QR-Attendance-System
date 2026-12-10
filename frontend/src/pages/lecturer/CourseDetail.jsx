import { Link, useParams } from "react-router-dom";
import { CalendarPlus, Download, FileSpreadsheet, History } from "lucide-react";
import { apiDownload, apiGet } from "../../api/client";
import { Async, Badge, Button, Card, PageHeader, StatCard } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { useToast } from "../../context/ToastContext";
import { useAction, useApi } from "../../hooks/useApi";
import { errorMessage, formatDate, formatPercent, formatTime } from "../../utils/format";

export default function CourseDetail() {
  const { id } = useParams();
  const toast = useToast();
  const course = useApi(() => apiGet(`/courses/${id}/`), [id]);
  const roster = useApi(() => apiGet("/enrolments/", { course: id, status: "ACTIVE", page_size: 200, ordering: "created_at" }), [id]);
  const sessions = useApi(() => apiGet("/attendance/sessions/", { course: id, page_size: 10 }), [id]);
  const stats = useApi(() => apiGet("/analytics/lecturer/", { course: id }), [id]);
  const [download, busy] = useAction(async (output) => {
    const name = await apiDownload("/reports/courses/", { course: id, output, detail: "true" }, `course-report.${output}`);
    toast.success(`Downloaded ${name}`);
  }, { onError: (e) => toast.error(errorMessage(e)) });
  const mine = stats.data?.courses?.find((c) => c.id === id);
  return (
    <Async state={course} empty={() => false}>
      {(c) => (
        <>
          <PageHeader title={`${c.code} — ${c.title}`} subtitle={`${c.semester_label} · year ${c.year_of_study} · ${c.credit_units} credits`}
            actions={<>
              <Link className="btn" to={`/lecturer/sessions?course=${id}&new=1`}><CalendarPlus size={18} aria-hidden="true" />Schedule a session</Link>
              <Link className="btn secondary" to={`/lecturer/attendance?course=${id}`}><History size={18} aria-hidden="true" />Attendance history</Link>
              <Button variant="secondary" icon={Download} loading={busy} onClick={() => download("pdf")}>PDF report</Button>
              <Button variant="secondary" icon={FileSpreadsheet} disabled={busy} onClick={() => download("xlsx")}>Excel</Button>
            </>} />
          <div className="stack">
            <div className="grid cols-4">
              <StatCard label="Enrolled students" value={mine?.enrolled ?? roster.pagination?.count} />
              <StatCard label="Attendance" value={formatPercent(mine?.rate)} tone={mine?.below_threshold ? "warn" : "good"} hint={mine ? `threshold ${mine.threshold}%` : undefined} />
              <StatCard label="Closed sessions" value={mine?.sessions_closed} />
              <StatCard label="Students to follow up" value={stats.data?.follow_up?.total} tone={stats.data?.follow_up?.total ? "warn" : ""} />
            </div>
            <Card title="Recent sessions" flush>
              <DataTable caption="Recent sessions" rows={sessions.data} loading={sessions.loading} error={sessions.error} onRetry={sessions.reload} emptyTitle="No sessions yet" emptyText="Schedule the first one."
                columns={[
                  { key: "scheduled_start", header: "Date", render: (s) => `${formatDate(s.scheduled_start)} ${formatTime(s.scheduled_start)}` },
                  { key: "title", header: "Session", render: (s) => s.title || "—" },
                  { key: "status", header: "Status", render: (s) => <Badge value={s.status} /> },
                ]}
                actions={(s) => (["SCHEDULED", "OPEN"].includes(s.status) ? <Link className="btn secondary small" to={`/lecturer/sessions/${s.id}/live`}>{s.status === "OPEN" ? "Monitor" : "Open"}</Link> : null)} />
            </Card>
            <Card title="Enrolled students" flush>
              <DataTable caption="Enrolled students" rows={roster.data} loading={roster.loading} error={roster.error} onRetry={roster.reload} emptyTitle="No students enrolled yet" emptyText="The department enrols students in this course."
                rowKey={(e) => e.id}
                columns={[{ key: "student_registration_number", header: "Reg. no." }, { key: "student_name", header: "Student" }]} />
            </Card>
            <Card title="Lecturers">
              <p>{c.assigned_lecturers.map((l) => l.name).join(", ") || "—"}</p>
            </Card>
          </div>
        </>
      )}
    </Async>
  );
}
