import { useState } from "react";
import { Users } from "lucide-react";
import { apiGet, apiPost } from "../../api/client";
import { Alert, Badge, Button } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { Modal } from "../../components/Modal";
import RemoteSelect from "../../components/RemoteSelect";
import ResourceManager, { ConfirmDialog, useConfirmedAction } from "../../components/ResourceManager";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { opt } from "../../hooks/useOptions";
import { errorMessage } from "../../utils/format";

function AssignmentsModal({ course, onClose, onChanged }) {
  const toast = useToast();
  const [lecturer, setLecturer] = useState(null);
  const [primary, setPrimary] = useState(true);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const list = useApi(() => apiGet("/course-assignments/", { course: course.id, active: "true", page_size: 50 }), [course.id]);
  const end = useConfirmedAction({ run: (a) => apiPost(`/course-assignments/${a.id}/end/`), success: "Assignment ended.", onDone: () => { list.reload(); onChanged(); } });
  const add = async () => {
    setBusy(true); setError(null);
    try {
      await apiPost("/course-assignments/", { course: course.id, lecturer: lecturer.value, is_primary: primary });
      toast.success("Lecturer assigned."); setLecturer(null); list.reload(); onChanged();
    } catch (e) { setError(e); } finally { setBusy(false); }
  };
  return (
    <Modal title={`Lecturers for ${course.code}`} onClose={onClose} wide>
      <DataTable caption="Current lecturers" rows={list.data} loading={list.loading} error={list.error} onRetry={list.reload} emptyTitle="No lecturer assigned yet"
        columns={[{ key: "lecturer_name", header: "Lecturer" }, { key: "is_primary", header: "Role", render: (a) => (a.is_primary ? <Badge tone="info">Primary</Badge> : "Co-lecturer") }]}
        actions={(a) => <Button variant="secondary" size="small" onClick={() => end.ask(a)} aria-label={`End assignment of ${a.lecturer_name}`}>End assignment</Button>} />
      <h3 style={{ marginTop: "1rem" }}>Assign a lecturer</h3>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      <RemoteSelect label="Lecturer" value={lecturer} onChange={setLecturer} placeholder="Search by name or staff number"
        load={(q) => apiGet("/lecturers/", { search: q, page_size: 10 }).then((r) => r.data.map((l) => ({ value: l.id, label: `${l.staff_id} — ${l.full_name}` })))} />
      <div className="checkbox"><input id="primary" type="checkbox" checked={primary} onChange={(e) => setPrimary(e.target.checked)} /><label htmlFor="primary">Primary lecturer (only one per course)</label></div>
      <div className="form-actions"><Button disabled={!lecturer} loading={busy} onClick={add}>Assign</Button></div>
      {end.target && <ConfirmDialog title="End this assignment?" message={`${end.target.lecturer_name} will no longer be able to run sessions for ${course.code}. Past records are kept.`} confirmLabel="End assignment" danger loading={end.busy} onConfirm={end.confirm} onClose={end.cancel} />}
    </Modal>
  );
}

export default function Courses() {
  const [managing, setManaging] = useState(null);
  const [version, setVersion] = useState(0);
  return (
    <>
      <ResourceManager key={version} title="Course Unit" subtitle="Course units, their programme, semester and lecturers." endpoint="/courses/" entity="course" ordering="code"
        toBody={(body) => ({
          ...body,
          ...(body.code ? { code: body.code.trim().toUpperCase() } : {}),
          ...(body.credit_units !== undefined ? { credit_units: Number(body.credit_units) } : {}),
          ...(body.year_of_study !== undefined ? { year_of_study: Number(body.year_of_study) } : {}),
        })}
        filters={[
          { name: "search", type: "search", label: "Search", placeholder: "Code or title" },
          { name: "department", label: "Department", optionsFrom: { url: "/departments/", map: opt.department } },
          { name: "year_of_study", label: "Year of study", options: [{ value: "1", label: "Year 1 (YR1)" }, { value: "2", label: "Year 2 (YR2)" }, { value: "3", label: "Year 3 (YR3)" }, { value: "4", label: "Year 4 (YR4)" }] },
          { name: "semester", label: "Semester", optionsFrom: { url: "/semesters/", map: opt.semester } },
          { name: "is_active", label: "Status", options: [{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }] },
        ]}
        columns={[
          { key: "code", header: "Course Unit", render: (c) => <><strong>{c.code}</strong><div className="muted">{c.title}</div></> },
          { key: "department_code", header: "Department" }, { key: "programme_code", header: "Programme" }, { key: "semester_label", header: "Semester" },
          { key: "year_of_study", header: "Year", render: (c) => <Badge tone="info">{`Year ${c.year_of_study} (YR${c.year_of_study})`}</Badge> },
          { key: "lecturers", header: "Lecturers", render: (c) => c.assigned_lecturers.map((l) => l.name).join(", ") || <span className="muted">None</span> },
          { key: "is_active", header: "Status", render: (c) => <Badge value={c.is_active ? "ACTIVE" : "EXPIRED"}>{c.is_active ? "Active" : "Inactive"}</Badge> },
        ]}
        fields={[
          { name: "code", label: "Code", required: true }, { name: "title", label: "Title", required: true }, { name: "description", label: "Description", type: "textarea" },
          { name: "credit_units", label: "Credit units", type: "number", required: true, default: 3, inputProps: { min: 1, max: 30 } },
          { name: "department", label: "Department", type: "select", required: true, optionsFrom: { url: "/departments/", map: opt.department } },
          { name: "programme", label: "Programme", type: "select", required: true, hint: "Must belong to the department.", optionsFrom: { url: "/programmes/", map: opt.programme, params: (watch) => ({ page_size: 200, department: watch("department") || undefined }) } },
          { name: "year_of_study", label: "Year of study", type: "select", required: true, default: 1, options: [{ value: 1, label: "Year 1 (YR1)" }, { value: 2, label: "Year 2 (YR2)" }, { value: 3, label: "Year 3 (YR3)" }, { value: 4, label: "Year 4 (YR4)" }] },
          { name: "semester", label: "Semester", type: "select", required: true, optionsFrom: { url: "/semesters/", map: opt.semester } },
          { name: "is_active", label: "Active", type: "checkbox", editOnly: true },
        ]}
        rowActions={(c) => <Button variant="ghost" size="small" icon={Users} onClick={() => setManaging(c)} aria-label={`Lecturers for ${c.code}`}>Lecturers</Button>} />
      {managing && <AssignmentsModal course={managing} onClose={() => setManaging(null)} onChanged={() => setVersion((v) => v + 1)} />}
    </>
  );
}
