import { Link } from "react-router-dom";
import { History } from "lucide-react";
import { apiGet } from "../../api/client";
import { Badge, Card, PageHeader, ProgressBar } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { useApi } from "../../hooks/useApi";
import { formatPercent } from "../../utils/format";

export default function Courses() {
  const courses = useApi(() => apiGet("/courses/", { page_size: 100, ordering: "code" }), []);
  const stats = useApi(() => apiGet("/analytics/student/"), []);
  const byCourse = Object.fromEntries((stats.data?.courses || []).map((c) => [c.course, c]));
  return (
    <>
      <PageHeader title="My courses" subtitle="The course units you are enrolled in this semester." />
      <Card flush>
        <DataTable caption="My courses" rows={courses.data} loading={courses.loading} error={courses.error} onRetry={courses.reload}
          emptyTitle="You are not enrolled in any course yet" emptyText="Your department enrols students. Contact them if this looks wrong."
          columns={[
            { key: "code", header: "Course Unit", render: (c) => <><strong>{c.code}</strong><div className="muted">{c.title}</div></> },
            { key: "semester_label", header: "Semester" },
            { key: "credit_units", header: "Credits" },
            { key: "lecturers", header: "Lecturer(s)", render: (c) => (c.assigned_lecturers.length ? c.assigned_lecturers.map((l) => l.name).join(", ") : "Not assigned yet") },
            { key: "rate", header: "Attendance", render: (c) => {
              const s = byCourse[c.id];
              if (!s) return <span className="muted">—</span>;
              return <div style={{ minWidth: 120 }}>{formatPercent(s.rate)} {s.below_threshold && <Badge tone="warn">Low</Badge>}<ProgressBar value={s.rate} threshold={s.threshold} /></div>;
            } },
          ]}
          actions={(c) => <Link className="btn secondary small" to={`/student/history?course=${c.id}`}><History size={16} aria-hidden="true" />History</Link>} />
      </Card>
    </>
  );
}
