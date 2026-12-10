import { useState } from "react";
import { Link } from "react-router-dom";
import { BookOpen, CalendarClock, QrCode, Users, Percent, UserX } from "lucide-react";
import { apiGet } from "../../api/client";
import { Alert, Async, Badge, Card, PageHeader, ProgressBar, StatCard } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { DistributionChart, LinesChart } from "../../components/Charts";
import { FilterSelect } from "../../components/Fields";
import { useApi } from "../../hooks/useApi";
import { formatDate, formatPercent, formatTime } from "../../utils/format";

/** One line per course: x = session date, y = attendance percentage. */
function pivotTrend(trend) {
  const rows = {};
  const codes = new Set();
  trend.forEach((t) => {
    const key = `${t.date}`;
    rows[key] ||= { date: formatDate(t.date), _t: t.date };
    rows[key][t.course_code] = t.rate;
    codes.add(t.course_code);
  });
  return { data: Object.values(rows).sort((a, b) => a._t.localeCompare(b._t)), codes: [...codes] };
}

const SessionLink = ({ s, label }) => <Link className="btn secondary small" to={`/lecturer/sessions/${s.id}/live`}><QrCode size={16} aria-hidden="true" />{label}</Link>;

export default function LecturerDashboard() {
  const [course, setCourse] = useState("");
  const state = useApi(() => apiGet("/analytics/lecturer/", { course: course || undefined }), [course]);
  return (
    <>
      <PageHeader title="Lecturer dashboard" subtitle="Your courses, today's classes and attendance trends." />
      <Async state={state} loadingLines={8} empty={() => false}>
        {(d) => {
          const a = d.attendance;
          const trend = pivotTrend(d.trend);
          return (
            <div className="stack">
              {d.active_sessions.length > 0 && (
                <Alert type="info">
                  <div style={{ width: "100%" }}>
                    <strong>Attendance is open now</strong>
                    <ul className="activity">{d.active_sessions.map((s) => (
                      <li key={s.id}><span>{s.course_code} {s.year_of_study ? `(YR${s.year_of_study})` : ""} · {s.attended}/{s.enrolled} checked in ({formatPercent(s.rate)})</span><SessionLink s={s} label="Show QR and monitor" /></li>
                    ))}</ul>
                  </div>
                </Alert>
              )}
              <div className="grid cols-4">
                <StatCard label="Courses" value={d.courses.length} icon={BookOpen} />
                <StatCard label="Enrolled students" value={d.total_enrolled_students} icon={Users} />
                <StatCard label="Attendance" value={formatPercent(a.rate)} icon={Percent} tone={a.rate === null ? "" : a.rate < 75 ? "warn" : "good"} hint={`${a.sessions} closed sessions`} />
                <StatCard label="Students to follow up" value={d.follow_up.total} icon={UserX} tone={d.follow_up.total ? "warn" : ""} />
              </div>
              <Card title="Today's classes" flush>
                <DataTable caption="Today's classes" rows={d.today_classes} emptyTitle="No classes scheduled today" emptyText="Schedule one from Sessions and QR."
                  columns={[
                    { key: "time", header: "Time", render: (s) => `${formatTime(s.scheduled_start)}–${formatTime(s.scheduled_end)}` },
                    { key: "course_code", header: "Course", render: (s) => <>{s.course_code}<div className="muted">{s.title}</div></> },
                    { key: "year_of_study", header: "Year", render: (s) => <Badge tone="info">{`YR${s.year_of_study || 1}`}</Badge> },
                    { key: "status", header: "Status", render: (s) => <Badge value={s.status} /> },
                    { key: "checked", header: "Checked in", render: (s) => `${s.attended}/${s.enrolled}` },
                  ]}
                  actions={(s) => (["SCHEDULED", "OPEN"].includes(s.status) ? <SessionLink s={s} label={s.status === "OPEN" ? "Show QR and monitor" : "Open session"} /> : null)} />
              </Card>
              <div className="filters"><FilterSelect label="Course" value={course} onChange={setCourse} options={d.courses.map((c) => ({ value: c.id, label: `${c.code} (YR${c.year_of_study || 1})` }))} placeholder="All my courses" /></div>
              <div className="grid cols-2">
                <LinesChart title="Attendance trend by session" description="Attendance percentage for recent sessions of each course" data={trend.data} xKey="date"
                  series={trend.codes.map((c) => ({ key: c, name: c }))} unit="%" domain={[0, 100]} />
                <DistributionChart distribution={d.distribution} />
              </div>
              <Card title="My courses" flush>
                <DataTable caption="My courses" rows={d.courses} emptyTitle="You have no assigned courses" emptyText="Your department assigns courses to you."
                  columns={[
                    { key: "code", header: "Course", render: (c) => <Link to={`/lecturer/courses/${c.id}`}><strong>{c.code}</strong></Link> },
                    { key: "title", header: "Title" },
                    { key: "enrolled", header: "Enrolled" },
                    { key: "sessions_closed", header: "Sessions" },
                    { key: "rate", header: "Attendance", render: (c) => <div style={{ minWidth: 120 }}>{formatPercent(c.rate)} {c.below_threshold && <Badge tone="warn">Low</Badge>}<ProgressBar value={c.rate} threshold={c.threshold} /></div> },
                  ]} />
              </Card>
              <Card title="Recent sessions" flush>
                <DataTable caption="Recent sessions" rows={d.recent_sessions} emptyTitle="No sessions yet"
                  columns={[
                    { key: "scheduled_start", header: "Date", render: (s) => formatDate(s.scheduled_start) },
                    { key: "course_code", header: "Course" },
                    { key: "title", header: "Session", render: (s) => s.title || "—" },
                    { key: "status", header: "Status", render: (s) => <Badge value={s.status} /> },
                    { key: "attended", header: "Attended", render: (s) => `${s.attended}/${s.enrolled}` },
                    { key: "rate", header: "Rate", render: (s) => formatPercent(s.rate) },
                  ]} />
              </Card>
              <Card title={`Students with low attendance (at least ${d.follow_up.min_sessions} sessions)`} flush>
                <DataTable caption="Students with low attendance" rows={d.follow_up.students} rowKey={(s) => `${s.student}-${s.course}`} emptyTitle="No students below the threshold" emptyText="Nobody needs follow-up right now."
                  columns={[
                    { key: "registration_number", header: "Reg. no." }, { key: "name", header: "Student" }, { key: "course_code", header: "Course" },
                    { key: "total", header: "Sessions" }, { key: "attended", header: "Attended" },
                    { key: "rate", header: "Rate", render: (s) => <Badge tone="warn">{formatPercent(s.rate)} (min {s.threshold}%)</Badge> },
                  ]} />
              </Card>
            </div>
          );
        }}
      </Async>
    </>
  );
}
