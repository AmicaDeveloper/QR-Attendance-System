import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, BookOpen, Building2, CheckCircle2, Clock, FileClock, GraduationCap, QrCode, RefreshCw, ShieldAlert, Users } from "lucide-react";
import { apiGet } from "../../api/client";
import { Alert, Async, Badge, Button, Card, PageHeader, StatCard } from "../../components/ui";
import { BarsChart, DistributionChart, LinesChart } from "../../components/Charts";
import { useApi } from "../../hooks/useApi";
import { formatDateTime, percent } from "../../utils/format";

export default function AdminDashboard() {
  const [days, setDays] = useState(30);
  const state = useApi(() => apiGet("/analytics/admin/", { days }), [days]);

  return (
    <>
      <PageHeader
        title="Institution Overview"
        subtitle="Live attendance metrics, academic hierarchy stats, and recent system activities."
        actions={
          <div className="row" style={{ gap: "0.5rem" }}>
            <select
              className="select"
              style={{ width: "auto" }}
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              aria-label="Trend window"
            >
              <option value={7}>Last 7 days</option>
              <option value={14}>Last 14 days</option>
              <option value={30}>Last 30 days</option>
              <option value={60}>Last 60 days</option>
              <option value={90}>Last 90 days</option>
            </select>
            <Button variant="secondary" icon={RefreshCw} onClick={state.reload} aria-label="Refresh dashboard">
              Refresh
            </Button>
          </div>
        }
      />

      <Async state={state} empty={() => false}>
        {(d) => {
          const t = d.totals || {};
          const att = d.attendance || {};
          const sess = d.sessions_by_status || {};
          const trend = (d.usage_trend || []).map((r) => ({
            day: String(r.day).slice(5),
            checkIns: r.check_ins || 0,
            manual: r.manual_entries || 0,
            students: r.students || 0,
          }));
          const deptBars = (d.by_department || []).map((r) => ({
            code: r.code,
            rate: r.rate != null ? Math.round(r.rate) : 0,
            attended: r.attended || 0,
            total: r.total || 0,
          }));

          return (
            <div className="stack" style={{ gap: "1.25rem" }}>
              {d.pending_corrections > 0 && (
                <Alert type="warn">
                  <AlertTriangle size={18} aria-hidden="true" />
                  <div>
                    <strong>{d.pending_corrections} correction request(s)</strong> require administrative review.{" "}
                    <Link to="/admin/corrections">Review requests</Link>
                  </div>
                </Alert>
              )}

              <div className="grid-4">
                <StatCard
                  label="Enrolled students"
                  value={t.students}
                  icon={GraduationCap}
                  hint="Active student accounts"
                />
                <StatCard
                  label="Teaching staff"
                  value={t.lecturers}
                  icon={Users}
                  hint="Active lecturer accounts"
                />
                <StatCard
                  label="Overall attendance"
                  value={percent(att.rate)}
                  icon={CheckCircle2}
                  tone={att.rate != null && att.rate < 75 ? "bad" : "good"}
                  hint={`${att.attended || 0} / ${att.total || 0} valid check-ins`}
                />
                <StatCard
                  label="Open QR sessions"
                  value={sess.OPEN || 0}
                  icon={QrCode}
                  tone={sess.OPEN > 0 ? "warn" : ""}
                  hint={`${sess.CLOSED || 0} closed sessions`}
                />
              </div>

              <div className="grid-3">
                <StatCard
                  label="Departments"
                  value={t.departments}
                  icon={Building2}
                  hint={`${t.programmes || 0} programmes`}
                />
                <StatCard
                  label="Active courses"
                  value={t.courses}
                  icon={BookOpen}
                  hint="Current catalog"
                />
                <StatCard
                  label="Pending corrections"
                  value={d.pending_corrections || 0}
                  icon={FileClock}
                  tone={d.pending_corrections > 0 ? "warn" : ""}
                  hint="Awaiting decision"
                />
              </div>

              <div className="grid-2">
                <LinesChart
                  title={`Check-in activity (last ${days} days)`}
                  data={trend}
                  xKey="day"
                  series={[
                    { key: "checkIns", name: "QR Scans", color: "#2f6fdc" },
                    { key: "students", name: "Unique students", color: "#15803d" },
                    { key: "manual", name: "Manual entries", color: "#b45309" },
                  ]}
                  description={`Daily attendance check-in volumes over ${days} days`}
                />
                <DistributionChart
                  title="Institution attendance distribution"
                  distribution={d.distribution}
                />
              </div>

              {deptBars.length > 0 && (
                <BarsChart
                  title="Attendance rate by department (%)"
                  data={deptBars}
                  xKey="code"
                  unit="%"
                  series={[{ key: "rate", name: "Attendance %", color: "#2f6fdc" }]}
                  description="Average attendance percentage per academic department"
                />
              )}

              <div className="grid-2">
                <Card title="Attendance sessions breakdown">
                  <div className="stack" style={{ gap: "0.75rem" }}>
                    <div className="row between">
                      <span><Badge tone="info">SCHEDULED</Badge> Scheduled</span>
                      <strong>{sess.SCHEDULED || 0}</strong>
                    </div>
                    <div className="row between">
                      <span><Badge tone="good">OPEN</Badge> Currently live / scanning</span>
                      <strong>{sess.OPEN || 0}</strong>
                    </div>
                    <div className="row between">
                      <span><Badge>CLOSED</Badge> Closed & finalized</span>
                      <strong>{sess.CLOSED || 0}</strong>
                    </div>
                    <div className="row between">
                      <span><Badge tone="bad">CANCELLED</Badge> Cancelled</span>
                      <strong>{sess.CANCELLED || 0}</strong>
                    </div>
                    <div className="form-actions" style={{ marginTop: "1rem" }}>
                      <Link to="/admin/sessions" className="btn secondary small">
                        Manage all sessions
                      </Link>
                    </div>
                  </div>
                </Card>

                <Card title="Recent system & audit events">
                  {(!d.recent_activity || d.recent_activity.length === 0) ? (
                    <p className="muted">No recent activity recorded.</p>
                  ) : (
                    <ol className="activity" aria-label="Recent system events">
                      {d.recent_activity.map((ev, i) => (
                        <li key={i}>
                          <div>
                            <strong>{ev.action}</strong>
                            <div className="muted">
                              {ev.actor} · {ev.target_type || "system"}
                            </div>
                          </div>
                          <div style={{ textAlign: "right" }}>
                            <Badge
                              tone={
                                ev.outcome === "SUCCESS"
                                  ? "good"
                                  : ev.outcome === "DENIED"
                                  ? "warn"
                                  : "bad"
                              }
                            >
                              {ev.outcome}
                            </Badge>
                            <div className="muted">{formatDateTime(ev.at)}</div>
                          </div>
                        </li>
                      ))}
                    </ol>
                  )}
                  <div className="form-actions" style={{ marginTop: "1rem" }}>
                    <Link to="/admin/audit-logs" className="btn secondary small">
                      View all audit logs
                    </Link>
                  </div>
                </Card>
              </div>
            </div>
          );
        }}
      </Async>
    </>
  );
}
