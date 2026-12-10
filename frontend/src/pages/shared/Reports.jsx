import { useMemo, useState } from "react";
import { Download, Eye, FileSpreadsheet } from "lucide-react";
import { apiDownload, apiGet } from "../../api/client";
import { Alert, Async, Button, Card, PageHeader } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { CheckboxField, FilterInput, FilterSelect } from "../../components/Fields";
import RemoteSelect from "../../components/RemoteSelect";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { useAction, useApi } from "../../hooks/useApi";
import { errorMessage, formatDate } from "../../utils/format";
import { hasAnyRole } from "../../utils/roles";

// Which of the catalogue's parameters make sense on the form for each report, in display order.
const FORM = {
  students: ["student", "course", "date_from", "date_to"],
  courses: ["course", "date_from", "date_to", "detail"],
  sessions: ["session", "lecturer", "course", "date_from", "date_to"],
  departments: ["department", "date_from", "date_to", "min_sessions"],
  programmes: ["programme", "date_from", "date_to", "min_sessions"],
  semesters: ["semester", "department", "date_from", "date_to"],
  "academic-years": ["academic_year", "department", "date_from", "date_to"],
  absenteeism: ["min_absences", "course", "department", "programme", "semester", "date_from", "date_to"],
  late: ["min_late", "course", "department", "programme", "semester", "date_from", "date_to"],
  corrections: ["course", "department", "semester", "date_from", "date_to"],
  audit: ["action", "outcome", "actor", "date_from", "date_to"],
};
const REQUIRED = { students: ["student"], courses: ["course"], departments: ["department"], programmes: ["programme"], semesters: ["semester"], "academic-years": ["academic_year"] };
const LABELS = { student: "Student", course: "Course", session: "Session", lecturer: "Lecturer", department: "Department", programme: "Programme", semester: "Semester", academic_year: "Academic year",
  date_from: "From", date_to: "To", detail: "Include every record", min_sessions: "Minimum sessions", min_absences: "Minimum absences", min_late: "Minimum late arrivals", action: "Action", outcome: "Outcome", actor: "Actor (email)" };
const NUMBERS = { min_sessions: 3, min_absences: 3, min_late: 1 };

const list = (url, map) => () => apiGet(url, { page_size: 200 }).then((r) => ({ data: r.data.map(map), pagination: null }));
const SELECTS = {
  course: ["/courses/", (c) => ({ value: c.id, label: `${c.code} — ${c.title}` })],
  department: ["/departments/", (d) => ({ value: d.id, label: `${d.code} — ${d.name}` })],
  programme: ["/programmes/", (p) => ({ value: p.id, label: `${p.code} — ${p.name}` })],
  semester: ["/semesters/", (s) => ({ value: s.id, label: `${s.academic_year_label} · semester ${s.number}` })],
  academic_year: ["/academic-years/", (y) => ({ value: y.id, label: y.label })],
};

function SelectParam({ name, value, onChange }) {
  const [url, map] = SELECTS[name];
  const state = useApi(list(url, map), []);
  return <FilterSelect label={LABELS[name]} value={value} onChange={onChange} options={state.data || []} placeholder={name in { course: 1 } ? "Choose a course" : "Choose…"} />;
}

function Preview({ data }) {
  return (
    <div className="stack">
      <h2>{data.title}</h2>
      <p className="muted">{data.period} · reference {data.reference}</p>
      {data.info.length > 0 && <dl style={{ display: "grid", gridTemplateColumns: "max-content 1fr", gap: "0.3rem 1rem", margin: 0 }}>{data.info.map(([k, v]) => <div key={k} style={{ display: "contents" }}><dt className="muted">{k}</dt><dd style={{ margin: 0 }}>{String(v)}</dd></div>)}</dl>}
      {data.summary.length > 0 && <div className="grid cols-4">{data.summary.map(([k, v]) => <div key={k} className="card"><div className="stat-value" style={{ fontSize: "1.3rem" }}>{String(v)}</div><div className="stat-label">{k}</div></div>)}</div>}
      {data.notes.map((n) => <p key={n} className="muted" style={{ margin: 0 }}>{n}</p>)}
      {data.tables.map((t) => (
        <Card key={t.title} title={t.title} flush>
          <DataTable caption={t.title} rows={t.rows.map((r, i) => ({ id: i, cells: r }))} emptyTitle="No records for this selection"
            columns={t.columns.map((c, i) => ({ key: `c${i}`, header: c, render: (r) => String(r.cells[i] ?? "—") }))} />
          {t.note && <p className="muted" style={{ padding: "0 1.25rem 1rem" }}>{t.note}</p>}
        </Card>
      ))}
    </div>
  );
}

export default function Reports() {
  const { user } = useAuth();
  const toast = useToast();
  const catalog = useApi(() => apiGet("/reports/"), []);
  const [type, setType] = useState("");
  const [values, setValues] = useState({});
  const [preview, setPreview] = useState(null);
  const [formError, setFormError] = useState("");
  const staff = hasAnyRole(user, ["SUPER_ADMIN", "ACADEMIC_ADMIN"]);

  const reports = catalog.data?.reports || [];
  const current = reports.find((r) => r.type === type);
  const fields = useMemo(() => (current ? (FORM[current.type] || []).filter((f) => current.parameters.includes(f)) : []), [current]);
  const set = (name) => (v) => setValues((s) => ({ ...s, [name]: v }));
  const choose = (t) => { setType(t); setValues({}); setPreview(null); setFormError(""); };

  const buildParams = () => {
    const needs = (REQUIRED[type] || []).filter((n) => !(n === "student" && !hasAnyRole(user, ["SUPER_ADMIN", "ACADEMIC_ADMIN", "LECTURER"])));
    const missing = needs.filter((n) => !values[n]);
    if (missing.length) { setFormError(`Choose ${missing.map((m) => LABELS[m].toLowerCase()).join(" and ")} first.`); return null; }
    if (type === "sessions" && !values.session && !values.lecturer && !hasAnyRole(user, ["LECTURER"])) { setFormError("Choose a session or a lecturer first."); return null; }
    setFormError("");
    const p = {};
    fields.forEach((f) => {
      const v = values[f];
      if (v === undefined || v === "" || v === null || v === false) return;
      p[f] = typeof v === "object" ? v.value : v === true ? "true" : v;
    });
    return p;
  };

  const [run, running] = useAction(async (output) => {
    const params = buildParams();
    if (!params) return;
    if (output === "json") { const { data } = await apiGet(`/reports/${type}/`, { ...params, output: "json" }); setPreview(data); return; }
    const name = await apiDownload(`/reports/${type}/`, { ...params, output }, `attendance-${type}.${output}`);
    toast.success(`Downloaded ${name}`);
  }, { onError: (e) => { setFormError(errorMessage(e)); } });

  const field = (f) => {
    if (SELECTS[f]) return <SelectParam key={f} name={f} value={values[f]} onChange={set(f)} />;
    if (f === "date_from" || f === "date_to") return <FilterInput key={f} label={LABELS[f]} type="date" value={values[f]} onChange={set(f)} />;
    if (f === "detail") return <CheckboxField key={f} label={LABELS[f]} name="detail" checked={Boolean(values.detail)} onChange={(e) => set("detail")(e.target.checked)} />;
    if (f in NUMBERS) return <FilterInput key={f} label={LABELS[f]} type="number" min="1" value={values[f] ?? NUMBERS[f]} onChange={set(f)} />;
    if (f === "outcome") return <FilterSelect key={f} label={LABELS[f]} value={values[f]} onChange={set(f)} options={["SUCCESS", "FAILURE", "DENIED"].map((o) => ({ value: o, label: o }))} placeholder="Any" />;
    if (f === "action" || f === "actor") return <FilterInput key={f} label={LABELS[f]} value={values[f]} onChange={set(f)} />;
    if (f === "student") {
      const url = staff ? "/students/" : "/enrolments/";
      const map = staff ? (s) => ({ value: s.id, label: `${s.registration_number} — ${s.full_name}` }) : (e) => ({ value: e.student, label: `${e.student_registration_number} — ${e.student_name}` });
      return <RemoteSelect key={f} label={LABELS[f]} value={values[f]} onChange={set(f)} load={(q) => apiGet(url, { search: q, page_size: 10 }).then((r) => r.data.map(map))} placeholder="Search by name or registration number" />;
    }
    if (f === "lecturer") return <RemoteSelect key={f} label={LABELS[f]} value={values[f]} onChange={set(f)} hint={hasAnyRole(user, ["LECTURER"]) ? "Leave empty for your own sessions." : undefined}
      load={(q) => apiGet("/lecturers/", { search: q, page_size: 10 }).then((r) => r.data.map((l) => ({ value: l.id, label: `${l.staff_id} — ${l.full_name}` })))} placeholder="Search by name or staff number" />;
    if (f === "session") return <RemoteSelect key={f} label={LABELS[f]} value={values[f]} onChange={set(f)} hint="Or choose a lecturer instead."
      load={(q) => apiGet("/attendance/sessions/", { search: q, page_size: 10 }).then((r) => r.data.map((s) => ({ value: s.id, label: `${s.course_code} ${s.title || ""} · ${formatDate(s.scheduled_start)}`.replace("  ", " ") })))} placeholder="Search by course code or title" />;
    return null;
  };

  return (
    <>
      <PageHeader title="Reports" subtitle="Download a PDF or Excel report, or preview it first. You only see data you are authorised to view." />
      <Async state={catalog} empty={(d) => !d.reports.length} emptyTitle="No reports available for your role">
        {() => (
          <div className="grid cols-2" style={{ alignItems: "start" }}>
            <Card title="Choose a report">
              <FilterSelect label="Report" value={type} onChange={choose} options={reports.map((r) => ({ value: r.type, label: r.title }))} placeholder="Select a report" />
              {current && <p className="muted">{current.description}</p>}
              {current && (
                <form onSubmit={(e) => { e.preventDefault(); run("json"); }} noValidate>
                  <div className="stack">{fields.map(field)}</div>
                  {formError && <Alert type="error">{formError}</Alert>}
                  <div className="form-actions">
                    <Button variant="secondary" type="submit" icon={Eye} loading={running}>Preview</Button>
                    <Button icon={Download} disabled={running} onClick={() => run("pdf")}>Download PDF</Button>
                    <Button variant="secondary" icon={FileSpreadsheet} disabled={running} onClick={() => run("xlsx")}>Download Excel</Button>
                  </div>
                </form>
              )}
            </Card>
            <div>{preview ? <Preview data={preview} /> : <Card><p className="muted">Pick a report and choose Preview to see it here.</p></Card>}</div>
          </div>
        )}
      </Async>
    </>
  );
}
