import { useState } from "react";
import { Link } from "react-router-dom";
import { apiGet } from "../../api/client";
import { Badge, Card, PageHeader, ProgressBar } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { FilterSelect } from "../../components/Fields";
import { useApi } from "../../hooks/useApi";
import { formatPercent } from "../../utils/format";

const YEAR_OPTIONS = [
  { value: "1", label: "Year 1 (YR1)" },
  { value: "2", label: "Year 2 (YR2)" },
  { value: "3", label: "Year 3 (YR3)" },
  { value: "4", label: "Year 4 (YR4)" },
];

export default function LecturerCourses() {
  const [year, setYear] = useState("");
  const courses = useApi(() => apiGet("/courses/", { page_size: 100, ordering: "code" }), []);
  const stats = useApi(() => apiGet("/analytics/lecturer/"), []);
  const by = Object.fromEntries((stats.data?.courses || []).map((c) => [c.id, c]));

  const rows = (courses.data || []).filter((c) => !year || String(c.year_of_study) === String(year));

  return (
    <>
      <PageHeader title="My courses" subtitle="Courses you are currently assigned to teach across year levels (YR1 to YR4)." />
      <div className="filters">
        <FilterSelect label="Year of study" value={year} onChange={setYear} options={YEAR_OPTIONS} placeholder="All years (YR1–YR4)" />
      </div>
      <Card flush>
        <DataTable caption="My courses" rows={rows} loading={courses.loading} error={courses.error} onRetry={courses.reload} emptyTitle="You have no assigned courses" emptyText="Your department assigns courses to you."
          columns={[
            { key: "code", header: "Course", render: (c) => <><strong>{c.code}</strong><div className="muted">{c.title}</div></> },
            { key: "semester_label", header: "Semester" },
            { key: "year_of_study", header: "Year", render: (c) => <Badge tone="info">{`Year ${c.year_of_study} (YR${c.year_of_study})`}</Badge> },
            { key: "enrolled", header: "Enrolled", render: (c) => by[c.id]?.enrolled ?? "—" },
            { key: "rate", header: "Attendance", render: (c) => { const s = by[c.id]; return s ? <div style={{ minWidth: 120 }}>{formatPercent(s.rate)} {s.below_threshold && <Badge tone="warn">Low</Badge>}<ProgressBar value={s.rate} threshold={s.threshold} /></div> : "—"; } },
          ]}
          actions={(c) => <Link className="btn secondary small" to={`/lecturer/courses/${c.id}`}>Open</Link>} />
      </Card>
    </>
  );
}
