import { useState } from "react";
import { Download, FileSpreadsheet } from "lucide-react";
import { apiDownload, apiGet } from "../../api/client";
import { Async, Button, Card, PageHeader, StatCard } from "../../components/ui";
import { BarsChart, DistributionChart, LinesChart } from "../../components/Charts";
import { FilterInput, FilterSelect } from "../../components/Fields";
import { useToast } from "../../context/ToastContext";
import { useAction, useApi } from "../../hooks/useApi";
import { errorMessage, formatDate, formatPercent } from "../../utils/format";

export default function Statistics() {
  const toast = useToast();
  const [course, setCourse] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const params = { course: course || undefined, date_from: from || undefined, date_to: to || undefined };
  const state = useApi(() => apiGet("/analytics/student/", params), [course, from, to]);
  const [download, busy] = useAction(async (output) => {
    const name = await apiDownload("/reports/students/", { ...params, output }, `attendance-report.${output}`);
    toast.success(`Downloaded ${name}`);
  }, { onError: (e) => toast.error(errorMessage(e)) });

  return (
    <>
      <PageHeader title="Attendance statistics" subtitle="Based on closed sessions. Excused sessions and records under review are left out of the percentage."
        actions={<>
          <Button icon={Download} loading={busy} onClick={() => download("pdf")}>Download PDF</Button>
          <Button variant="secondary" icon={FileSpreadsheet} disabled={busy} onClick={() => download("xlsx")}>Download Excel</Button>
        </>} />
      <Async state={state} loadingLines={8} empty={() => false}>
        {(d) => (
          <div className="stack">
            <div className="filters">
              <FilterSelect label="Course" value={course} onChange={setCourse} options={d.courses.map((c) => ({ value: c.course, label: c.course_code }))} placeholder="All courses" />
              <FilterInput label="From" type="date" value={from} onChange={setFrom} />
              <FilterInput label="To" type="date" value={to} onChange={setTo} />
            </div>
            <div className="grid cols-4">
              <StatCard label="Attendance" value={formatPercent(d.attendance.rate)} hint={`${d.attendance.sessions} sessions`} />
              <StatCard label="Attended" value={d.attendance.attended} hint={`of ${d.attendance.total} records`} />
              <StatCard label="Late" value={d.attendance.late} />
              <StatCard label="Absent" value={d.attendance.absent} />
            </div>
            <div className="grid cols-2">
              <BarsChart title="Attendance by course" description="Attendance percentage per course" data={d.courses.map((c) => ({ course: c.course_code, rate: c.rate ?? 0 }))} xKey="course" series={[{ key: "rate", name: "Attendance %" }]} unit="%" />
              <DistributionChart distribution={d.distribution} />
            </div>
            <LinesChart title="Weekly trend" description="Attendance percentage by week" data={d.trend.map((t) => ({ week: formatDate(t.week), rate: t.rate }))} xKey="week" series={[{ key: "rate", name: "Attendance %" }]} unit="%" domain={[0, 100]} />
          </div>
        )}
      </Async>
    </>
  );
}
