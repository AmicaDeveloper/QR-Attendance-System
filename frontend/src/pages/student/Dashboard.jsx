import { useState } from "react";
import { Link } from "react-router-dom";
import { CalendarCheck, CalendarX, Clock, FileClock, Percent, ShieldCheck } from "lucide-react";
import { apiGet } from "../../api/client";
import { Alert, Async, Badge, Card, PageHeader, ProgressBar, StatCard } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { DistributionChart, LinesChart } from "../../components/Charts";
import { FilterSelect } from "../../components/Fields";
import { useApi } from "../../hooks/useApi";
import { formatDate, formatDateTime, formatPercent, METHOD_LABEL } from "../../utils/format";

export default function StudentDashboard() {
  const [course, setCourse] = useState("");
  const state = useApi(() => apiGet("/analytics/student/", { course: course || undefined }), [course]);
  return (
    <>
      <PageHeader title="My attendance" subtitle="Your records from closed sessions. Excused sessions do not count against you." />
      <Async state={state} loadingLines={8} empty={() => false}>
        {(d) => {
          const a = d.attendance;
          return (
            <div className="stack">
              {d.open_sessions.length > 0 && (
                <Alert type="info">Attendance is open for {d.open_sessions.map((s) => s.course_code).join(", ")}. <Link to="/student/scan">Scan the QR code shown in class</Link>.</Alert>
              )}
              {d.low_attendance_courses.length > 0 && <Alert type="warn">Your attendance is below the threshold in {d.low_attendance_courses.join(", ")}. Speak to your lecturer if something is wrong.</Alert>}
              <div className="grid cols-4">
                <StatCard label="Attendance" value={formatPercent(a.rate)} icon={Percent} tone={a.rate === null ? "" : a.rate < 75 ? "warn" : "good"} hint={`${a.sessions} sessions counted`} />
                <StatCard label="Classes attended" value={a.attended} icon={CalendarCheck} tone="good" />
                <StatCard label="Absences" value={a.absent} icon={CalendarX} tone={a.absent ? "bad" : ""} />
                <StatCard label="Late arrivals" value={a.late} icon={Clock} tone={a.late ? "warn" : ""} />
                <StatCard label="Excused" value={a.excused} icon={ShieldCheck} />
                <StatCard label="Correction requests" value={d.pending_correction_requests} icon={FileClock} hint="pending" />
              </div>
              <div className="filters"><FilterSelect label="Course" value={course} onChange={setCourse} options={d.courses.map((c) => ({ value: c.course, label: c.course_code }))} placeholder="All courses" /></div>
              <div className="grid cols-2">
                <DistributionChart distribution={d.distribution} />
                <LinesChart title="Weekly attendance trend" description="Attendance percentage by week" data={d.trend.map((t) => ({ week: formatDate(t.week), rate: t.rate }))} xKey="week" series={[{ key: "rate", name: "Attendance %" }]} unit="%" domain={[0, 100]} />
              </div>
              <Card title="Course by course" flush>
                <DataTable caption="Attendance by course" rows={d.courses} rowKey={(r) => r.course} emptyTitle="You are not enrolled in any course yet" emptyText="Your department will enrol you. Contact them if this looks wrong."
                  columns={[
                    { key: "course_code", header: "Course Unit", render: (r) => <><strong>{r.course_code}</strong><div className="muted">{r.course_title}</div></> },
                    { key: "rate", header: "Attendance", render: (r) => <div style={{ minWidth: 120 }}><span>{formatPercent(r.rate)}</span> {r.below_threshold && <Badge tone="warn">Below {r.threshold}%</Badge>}<ProgressBar value={r.rate} threshold={r.threshold} /></div> },
                    { key: "attended", header: "Attended" }, { key: "late", header: "Late" }, { key: "excused", header: "Excused" }, { key: "absent", header: "Absent" },
                  ]} />
              </Card>
              <Card title="Recent activity">
                {d.recent_activity.length === 0 ? <p className="muted">No attendance recorded yet.</p> : (
                  <ul className="activity">
                    {d.recent_activity.map((r) => (
                      <li key={r.record}><span><strong>{r.course_code}</strong> <span className="muted">· {METHOD_LABEL[r.method] || r.method}</span></span>
                        <span className="row"><Badge value={r.status} /><span className="muted">{formatDateTime(r.recorded_at)}</span></span></li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>
          );
        }}
      </Async>
    </>
  );
}
