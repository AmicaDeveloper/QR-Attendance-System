import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, AlertTriangle, BookOpen, CheckCircle2, FileClock, GraduationCap, RefreshCw, UserCheck, Users } from "lucide-react";
import { apiGet } from "../../api/client";
import { Alert, Async, Badge, Button, Card, PageHeader, ProgressBar, StatCard } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { BarsChart, DistributionChart } from "../../components/Charts";
import { useApi } from "../../hooks/useApi";
import { formatDate, percent } from "../../utils/format";

export default function AcademicDashboard() {
  const [minSessions, setMinSessions] = useState(3);
  const state = useApi(() => apiGet("/analytics/academic/", { min_sessions: minSessions }), [minSessions]);

  return (
    <>
      <PageHeader
        title="Department Academic Dashboard"
        subtitle="Departmental attendance monitoring, course trends, lecturer activity, and at-risk student intervention."
        actions={
          <div className="row" style={{ gap: "0.5rem" }}>
            <label htmlFor="min-sess" className="muted" style={{ fontSize: "0.85rem" }}>
              Min sessions for follow-up:
            </label>
            <select
              id="min-sess"
              className="select"
              style={{ width: "auto" }}
              value={minSessions}
              onChange={(e) => setMinSessions(Number(e.target.value))}
            >
              <option value={1}>1 session</option>
              <option value={2}>2 sessions</option>
              <option value={3}>3 sessions</option>
              <option value={5}>5 sessions</option>
            </select>
            <Button variant="secondary" icon={RefreshCw} onClick={state.reload}>
              Refresh
            </Button>
          </div>
        }
      />

      <Async state={state} empty={() => false}>
        {(d) => {
          const att = d.attendance || {};
          const exc = d.exceptions || {};
          const followUp = d.follow_up || { total: 0, students: [] };
          const courses = d.courses || [];
          const lecturers = d.lecturers || [];

          const courseBars = courses.slice(0, 8).map((c) => ({
            code: c.code,
            rate: c.rate != null ? Math.round(c.rate) : 0,
            threshold: c.threshold || 75,
          }));

          return (
            <div className="stack" style={{ gap: "1.25rem" }}>
              {exc.pending_corrections > 0 && (
                <Alert type="warn">
                  <AlertTriangle size={18} aria-hidden="true" />
                  <div>
                    <strong>{exc.pending_corrections} correction request(s)</strong> awaiting departmental review.{" "}
                    <Link to="/academic/corrections">Review requests</Link>
                  </div>
                </Alert>
              )}

              <div className="grid-4">
                <StatCard
                  label="Average attendance"
                  value={percent(att.rate)}
                  icon={CheckCircle2}
                  tone={att.rate != null && att.rate < 75 ? "bad" : "good"}
                  hint={`${att.attended || 0} / ${att.total || 0} valid check-ins`}
                />
                <StatCard
                  label="Students needing follow-up"
                  value={followUp.total}
                  icon={AlertCircle}
                  tone={followUp.total > 0 ? "warn" : "good"}
                  hint={`Below course threshold (${minSessions}+ sessions)`}
                />
                <StatCard
                  label="Pending corrections"
                  value={exc.pending_corrections || 0}
                  icon={FileClock}
                  tone={exc.pending_corrections > 0 ? "warn" : ""}
                  hint="Awaiting decision"
                />
                <StatCard
                  label="Monitored courses"
                  value={courses.length}
                  icon={BookOpen}
                  hint="In assigned department(s)"
                />
              </div>

              <div className="grid-2">
                <DistributionChart
                  title="Department attendance distribution"
                  distribution={d.distribution}
                />
                {courseBars.length > 0 && (
                  <BarsChart
                    title="Course attendance rates vs threshold (%)"
                    data={courseBars}
                    xKey="code"
                    unit="%"
                    series={[
                      { key: "rate", name: "Attendance %", color: "#2f6fdc" },
                      { key: "threshold", name: "Required %", color: "#b91c1c" },
                    ]}
                    description="Attendance performance across department courses"
                  />
                )}
              </div>

              {followUp.students.length > 0 && (
                <Card title={`At-risk students (${followUp.total} flagged for follow-up)`} flush>
                  <DataTable
                    caption="Students below attendance threshold"
                    rows={followUp.students}
                    emptyTitle="No at-risk students"
                    columns={[
                      {
                        key: "student",
                        header: "Student",
                        render: (s) => (
                          <>
                            <strong>{s.name}</strong>
                            <div className="muted">{s.registration_number} · {s.programme}</div>
                          </>
                        ),
                      },
                      { key: "course_code", header: "Course" },
                      {
                        key: "rate",
                        header: "Attendance",
                        render: (s) => (
                          <div style={{ minWidth: 120 }}>
                            <div className="row between">
                              <strong>{percent(s.rate)}</strong>
                              <span className="muted" style={{ fontSize: "0.78rem" }}>Goal: {s.threshold}%</span>
                            </div>
                            <ProgressBar value={s.rate} threshold={s.threshold || 75} />
                          </div>
                        ),
                      },
                      { key: "sessions", header: "Sessions", render: (s) => `${s.attended || 0} / ${s.total || 0}` },
                      { key: "absent", header: "Absences", render: (s) => <Badge tone="bad">{s.absent || 0} absent</Badge> },
                    ]}
                  />
                </Card>
              )}

              <Card title="Department courses overview" flush>
                <DataTable
                  caption="Department courses"
                  rows={courses}
                  emptyTitle="No courses found"
                  columns={[
                    {
                      key: "code",
                      header: "Course",
                      render: (c) => (
                        <>
                          <strong>{c.code}</strong>
                          <div className="muted">{c.title}</div>
                        </>
                      ),
                    },
                    {
                      key: "rate",
                      header: "Attendance rate",
                      render: (c) => (
                        <div style={{ minWidth: 120 }}>
                          <span>{percent(c.rate)}</span>
                          <ProgressBar value={c.rate} threshold={c.threshold || 75} />
                        </div>
                      ),
                    },
                    { key: "enrolled", header: "Enrolled", render: (c) => c.enrolled || 0 },
                    { key: "sessions", header: "Sessions held", render: (c) => c.sessions || 0 },
                    {
                      key: "status",
                      header: "Threshold status",
                      render: (c) =>
                        c.below_threshold ? (
                          <Badge tone="bad">Below {c.threshold}% threshold</Badge>
                        ) : (
                          <Badge tone="good">On track ({c.threshold}%)</Badge>
                        ),
                    },
                  ]}
                />
              </Card>

              <Card title="Lecturer instructional sessions" flush>
                <DataTable
                  caption="Department lecturers"
                  rows={lecturers}
                  emptyTitle="No lecturer sessions recorded"
                  columns={[
                    {
                      key: "lecturer",
                      header: "Instructor",
                      render: (l) => (
                        <>
                          <strong>{l.name}</strong>
                          <div className="muted">{l.staff_id}</div>
                        </>
                      ),
                    },
                    { key: "sessions", header: "Total sessions", render: (l) => l.sessions || 0 },
                    { key: "closed", header: "Closed", render: (l) => l.closed || 0 },
                    { key: "open", header: "Open now", render: (l) => l.open > 0 ? <Badge tone="good">{l.open} open</Badge> : "0" },
                    { key: "last_session", header: "Last session", render: (l) => l.last_session ? formatDate(l.last_session) : "Never" },
                    { key: "rate", header: "Avg. attendance", render: (l) => percent(l.average_attendance_rate) },
                  ]}
                />
              </Card>
            </div>
          );
        }}
      </Async>
    </>
  );
}
