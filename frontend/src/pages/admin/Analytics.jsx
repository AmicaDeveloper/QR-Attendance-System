import { useState } from "react";
import { CheckCircle2, Filter, RefreshCw, X } from "lucide-react";
import { apiGet } from "../../api/client";
import { Async, Badge, Button, Card, PageHeader, ProgressBar, StatCard } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { FilterInput, FilterSelect } from "../../components/Fields";
import { BarsChart, DistributionChart, LinesChart } from "../../components/Charts";
import { useApi } from "../../hooks/useApi";
import { opt, useOptions } from "../../hooks/useOptions";
import { percent } from "../../utils/format";

export default function Analytics() {
  const [department, setDepartment] = useState("");
  const [semester, setSemester] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [days, setDays] = useState(30);

  const [depts] = useOptions("/departments/", opt.department);
  const [semesters] = useOptions("/semesters/", opt.semester);

  const queryParams = {
    department: department || undefined,
    semester: semester || undefined,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
    days,
  };

  const state = useApi(() => apiGet("/analytics/admin/", queryParams), [department, semester, dateFrom, dateTo, days]);

  const clearFilters = () => {
    setDepartment("");
    setSemester("");
    setDateFrom("");
    setDateTo("");
  };

  const hasFilters = Boolean(department || semester || dateFrom || dateTo);

  return (
    <>
      <PageHeader
        title="Institutional Analytics"
        subtitle="Deep dive into attendance performance, patterns, and departmental comparisons."
        actions={
          <div className="row" style={{ gap: "0.5rem" }}>
            {hasFilters && (
              <Button variant="ghost" size="small" icon={X} onClick={clearFilters}>
                Clear filters
              </Button>
            )}
            <Button variant="secondary" icon={RefreshCw} onClick={state.reload}>
              Refresh
            </Button>
          </div>
        }
      />

      <div className="filters">
        <FilterSelect
          label="Department"
          value={department}
          onChange={setDepartment}
          options={depts}
          placeholder="All departments"
        />
        <FilterSelect
          label="Semester"
          value={semester}
          onChange={setSemester}
          options={semesters}
          placeholder="All semesters"
        />
        <FilterInput
          label="From date"
          type="date"
          value={dateFrom}
          onChange={setDateFrom}
        />
        <FilterInput
          label="To date"
          type="date"
          value={dateTo}
          onChange={setDateTo}
        />
        <FilterSelect
          label="Trend window"
          value={String(days)}
          onChange={(v) => setDays(Number(v))}
          options={[
            { value: "7", label: "7 days" },
            { value: "14", label: "14 days" },
            { value: "30", label: "30 days" },
            { value: "60", label: "60 days" },
            { value: "90", label: "90 days" },
          ]}
        />
      </div>

      <Async state={state} empty={() => false}>
        {(d) => {
          const att = d.attendance || {};
          const trend = (d.usage_trend || []).map((r) => ({
            day: String(r.day).slice(5),
            checkIns: r.check_ins || 0,
            manual: r.manual_entries || 0,
            students: r.students || 0,
          }));

          const deptsData = d.by_department || [];
          const deptBars = deptsData.map((r) => ({
            code: r.code,
            rate: r.rate != null ? Math.round(r.rate) : 0,
            attended: r.attended || 0,
            total: r.total || 0,
          }));

          return (
            <div className="stack" style={{ gap: "1.25rem" }}>
              <div className="grid-4">
                <StatCard
                  label="Attendance rate"
                  value={percent(att.rate)}
                  icon={CheckCircle2}
                  tone={att.rate != null && att.rate < 75 ? "bad" : "good"}
                  hint="Excused & pending excluded"
                />
                <StatCard
                  label="Valid check-ins"
                  value={att.attended || 0}
                  hint={`Present: ${att.present || 0} · Late: ${att.late || 0}`}
                />
                <StatCard
                  label="Absences"
                  value={att.absent || 0}
                  tone={att.absent > 0 ? "warn" : ""}
                  hint="Unexcused missed sessions"
                />
                <StatCard
                  label="Closed sessions"
                  value={att.sessions || 0}
                  hint="Counted in metrics"
                />
              </div>

              <div className="grid-2">
                <DistributionChart
                  title="Attendance status distribution"
                  distribution={d.distribution}
                />
                <LinesChart
                  title={`Daily trend (last ${days} days)`}
                  data={trend}
                  xKey="day"
                  series={[
                    { key: "checkIns", name: "QR Scans", color: "#2f6fdc" },
                    { key: "students", name: "Students", color: "#15803d" },
                  ]}
                  description="Check-ins volume over time"
                />
              </div>

              {deptBars.length > 0 && (
                <BarsChart
                  title="Comparative department attendance rates (%)"
                  data={deptBars}
                  xKey="code"
                  unit="%"
                  series={[{ key: "rate", name: "Rate %", color: "#2f6fdc" }]}
                  description="Average attendance rates by department"
                />
              )}

              <Card title="Departmental performance breakdown" flush>
                <DataTable
                  caption="Department attendance summaries"
                  rows={deptsData}
                  emptyTitle="No department records match criteria"
                  columns={[
                    { key: "code", header: "Code", render: (r) => <strong>{r.code}</strong> },
                    { key: "name", header: "Department name" },
                    {
                      key: "rate",
                      header: "Attendance rate",
                      render: (r) => (
                        <div style={{ minWidth: 140 }}>
                          <div className="row between">
                            <span>{percent(r.rate)}</span>
                          </div>
                          <ProgressBar value={r.rate} />
                        </div>
                      ),
                    },
                    { key: "attended", header: "Attended", render: (r) => `${r.attended || 0} / ${r.total || 0}` },
                    { key: "present", header: "Present", render: (r) => r.present || 0 },
                    { key: "late", header: "Late", render: (r) => r.late || 0 },
                    { key: "absent", header: "Absent", render: (r) => r.absent || 0 },
                    { key: "excused", header: "Excused", render: (r) => r.excused || 0 },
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
