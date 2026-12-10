import { useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Download, FileSpreadsheet, Lock, RefreshCw, ShieldAlert, ShieldCheck, UserCheck, Users } from "lucide-react";
import { apiGet } from "../../api/client";
import { Async, Badge, Button, Card, PageHeader, StatCard } from "../../components/ui";
import { BarsChart, LinesChart } from "../../components/Charts";
import { useApi } from "../../hooks/useApi";

export default function AuditDashboard() {
  const [days, setDays] = useState(30);
  const state = useApi(() => apiGet("/analytics/audit/", { days }), [days]);

  return (
    <>
      <PageHeader
        title="Privacy & Security Audit"
        subtitle="Independent audit log analytics, authentication telemetry, sensitive activity tracking, and privacy compliance."
        actions={
          <div className="row" style={{ gap: "0.5rem" }}>
            <select
              className="select"
              style={{ width: "auto" }}
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              aria-label="Audit time window"
            >
              <option value={7}>Last 7 days</option>
              <option value={14}>Last 14 days</option>
              <option value={30}>Last 30 days</option>
              <option value={60}>Last 60 days</option>
              <option value={90}>Last 90 days</option>
            </select>
            <Button variant="secondary" icon={RefreshCw} onClick={state.reload}>
              Refresh
            </Button>
          </div>
        }
      />

      <Async state={state} empty={() => false}>
        {(d) => {
          const sec = d.security || {};
          const sens = d.sensitive_activity || {};
          const outcomes = d.by_outcome || {};
          const trend = (d.trend || []).map((r) => ({
            day: String(r.day).slice(5),
            total: r.total || 0,
            failures: r.failures || 0,
          }));

          const topActs = (d.top_actions || []).slice(0, 8).map((a) => ({
            action: a.action,
            count: a.count,
          }));

          return (
            <div className="stack" style={{ gap: "1.25rem" }}>
              <div className="grid-4">
                <StatCard
                  label="Total audited events"
                  value={d.events || 0}
                  icon={ShieldCheck}
                  hint={`Last ${days} days`}
                />
                <StatCard
                  label="Failed logins"
                  value={sec.failed_logins || 0}
                  icon={ShieldAlert}
                  tone={sec.failed_logins > 5 ? "bad" : ""}
                  hint={`${sec.denied_logins || 0} denied attempts`}
                />
                <StatCard
                  label="Locked accounts"
                  value={sec.accounts_locked || 0}
                  icon={Lock}
                  tone={sec.accounts_locked > 0 ? "warn" : "good"}
                  hint="Brute force protection"
                />
                <StatCard
                  label="Rejected check-ins"
                  value={sec.rejected_check_ins || 0}
                  icon={AlertTriangle}
                  tone={sec.rejected_check_ins > 0 ? "warn" : ""}
                  hint="Invalid or expired tokens"
                />
              </div>

              <div className="grid-3">
                <StatCard
                  label="Report exports & downloads"
                  value={(sens.report_exports || 0) + (sens.report_downloads || 0)}
                  icon={Download}
                  hint={`${sens.report_exports || 0} generated, ${sens.report_downloads || 0} downloaded`}
                />
                <StatCard
                  label="Attendance modifications"
                  value={(sens.manual_entries || 0) + (sens.attendance_corrections || 0)}
                  icon={FileSpreadsheet}
                  hint={`${sens.manual_entries || 0} manual, ${sens.attendance_corrections || 0} corrections`}
                />
                <StatCard
                  label="Role & user changes"
                  value={(sens.role_changes || 0) + (sens.user_changes || 0)}
                  icon={Users}
                  hint="RBAC adjustments"
                />
              </div>

              <div className="grid-2">
                <LinesChart
                  title={`Audit event volume & failure trend (${days} days)`}
                  data={trend}
                  xKey="day"
                  series={[
                    { key: "total", name: "Total Events", color: "#2f6fdc" },
                    { key: "failures", name: "Failures / Denied", color: "#b91c1c" },
                  ]}
                  description="Security events timeline"
                />

                <Card title="Event outcome distribution">
                  <div className="stack" style={{ gap: "1rem" }}>
                    <div className="row between">
                      <span><Badge tone="good">SUCCESS</Badge> Authorized & accepted</span>
                      <strong>{outcomes.SUCCESS || 0}</strong>
                    </div>
                    <div className="row between">
                      <span><Badge tone="bad">FAILURE</Badge> Errors or failed operations</span>
                      <strong>{outcomes.FAILURE || 0}</strong>
                    </div>
                    <div className="row between">
                      <span><Badge tone="warn">DENIED</Badge> Permission denied / unauthorized</span>
                      <strong>{outcomes.DENIED || 0}</strong>
                    </div>
                    <div className="form-actions" style={{ marginTop: "1rem" }}>
                      <Link to="/audit/logs" className="btn secondary small">
                        Inspect audit events
                      </Link>
                    </div>
                  </div>
                </Card>
              </div>

              <div className="grid-2">
                {topActs.length > 0 && (
                  <BarsChart
                    title="Most frequent audit actions"
                    data={topActs}
                    xKey="action"
                    series={[{ key: "count", name: "Occurrences", color: "#2f6fdc" }]}
                    description="Action distribution"
                  />
                )}

                <Card title="Top active actors">
                  {(!d.top_actors || d.top_actors.length === 0) ? (
                    <p className="muted">No non-login activity recorded.</p>
                  ) : (
                    <ol className="activity" aria-label="Top active actors">
                      {d.top_actors.map((ac, i) => (
                        <li key={i}>
                          <strong>{ac.actor}</strong>
                          <Badge>{ac.count} actions</Badge>
                        </li>
                      ))}
                    </ol>
                  )}
                  <div className="form-actions" style={{ marginTop: "1rem" }}>
                    <Link to="/audit/revisions" className="btn secondary small">
                      Attendance revisions log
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
