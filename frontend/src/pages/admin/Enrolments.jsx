import { useState } from "react";
import { UserMinus, Users } from "lucide-react";
import { apiGet, apiPost } from "../../api/client";
import { Alert, Badge, Button } from "../../components/ui";
import { Modal } from "../../components/Modal";
import { FilterInput, FilterSelect } from "../../components/Fields";
import ResourceManager, { ConfirmDialog, useConfirmedAction } from "../../components/ResourceManager";
import { useToast } from "../../context/ToastContext";
import { opt, useOptions } from "../../hooks/useOptions";
import { errorMessage, formatDate } from "../../utils/format";
import PeopleToolbar from "./PeopleToolbar";

function BulkModal({ onClose, onDone }) {
  const toast = useToast();
  const [mode, setMode] = useState("list");
  const [course, setCourse] = useState("");
  const [regs, setRegs] = useState("");
  const [programme, setProgramme] = useState("");
  const [year, setYear] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const [courses] = useOptions("/courses/", opt.course);
  const [programmes] = useOptions("/programmes/", opt.programme);
  const submit = async () => {
    setBusy(true); setError(null); setResult(null);
    const body = mode === "list" ? { course, registration_numbers: regs.split(/[\s,;]+/).filter(Boolean) } : { course, programme, ...(year ? { year_of_study: Number(year) } : {}) };
    try { const { data } = await apiPost("/enrolments/bulk/", body); setResult(data); toast.success(`Enrolled ${data.enrolled} student(s).`); onDone(); }
    catch (e) { setError(e); } finally { setBusy(false); }
  };
  const ready = course && (mode === "list" ? regs.trim() : programme);
  return (
    <Modal title="Enrol many students" onClose={onClose} wide>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      <FilterSelect label="Course Unit" value={course} onChange={setCourse} options={courses} placeholder="Choose a course Unit" />
      <div className="tabs" role="tablist" aria-label="How to choose students">
        {[["list", "By registration numbers"], ["cohort", "Whole cohort"]].map(([k, l]) => <button key={k} type="button" role="tab" aria-selected={mode === k} onClick={() => setMode(k)}>{l}</button>)}
      </div>
      {mode === "list" ? (
        <div className="field">
          <label htmlFor="bulk-regs">Registration numbers</label>
          <textarea id="bulk-regs" className="textarea" value={regs} onChange={(e) => setRegs(e.target.value)} />
          <span className="hint">Separate with spaces, commas or new lines (up to 2,000).</span>
        </div>
      ) : (
        <>
          <FilterSelect label="Programme" value={programme} onChange={setProgramme} options={programmes} placeholder="Choose a programme" />
          <FilterInput label="Year of study (optional)" type="number" min="1" value={year} onChange={setYear} />
        </>
      )}
      {result && (
        <Alert type="success">
          <div>Enrolled {result.enrolled}, re-activated {result.reactivated}, already enrolled {result.already_enrolled}.
            {result.not_found_or_inactive.length > 0 && <> Not found or inactive: {result.not_found_or_inactive.join(", ")}.</>}</div>
        </Alert>
      )}
      <div className="form-actions"><Button variant="secondary" onClick={onClose}>Close</Button><Button icon={Users} disabled={!ready} loading={busy} onClick={submit}>Enrol students</Button></div>
    </Modal>
  );
}

export default function Enrolments() {
  const [version, setVersion] = useState(0);
  const [bulk, setBulk] = useState(false);
  const drop = useConfirmedAction({ run: (e) => apiPost(`/enrolments/${e.id}/drop/`), success: "Student dropped from the course.", onDone: () => setVersion((v) => v + 1) });
  const [semesters] = useOptions("/semesters/", opt.semester);
  return (
    <>
      <ResourceManager key={version} title="Course enrolments" subtitle="Which students take which courses. Dropping a student keeps their attendance history." endpoint="/enrolments/" entity="enrolment" ordering="-created_at" canEdit={false} createLabel="Enrol a student"
        filters={[
          { name: "search", type: "search", label: "Search", placeholder: "Student or course" },
          { name: "course Unit", label: "Course Unit", optionsFrom: { url: "/courses/", map: opt.course } },
          { name: "status", label: "Status", options: [{ value: "ACTIVE", label: "Active" }, { value: "DROPPED", label: "Dropped" }] },
        ]}
        columns={[
          { key: "student", header: "Student", render: (e) => <>{e.student_name}<div className="muted">{e.student_registration_number}</div></> },
          { key: "course_code", header: "Course Unit" }, { key: "status", header: "Status", render: (e) => <Badge value={e.status} /> }, { key: "created_at", header: "Since", render: (e) => formatDate(e.created_at) },
        ]}
        fields={[
          { name: "student", label: "Student", type: "remote", required: true, placeholder: "Search by name or registration number",
            load: (q) => apiGet("/students/", { search: q, page_size: 10 }).then((r) => r.data.map((s) => ({ value: s.id, label: `${s.registration_number} — ${s.full_name}` }))) },
          { name: "course", label: "Course Unit", type: "select", required: true, optionsFrom: { url: "/courses/", map: opt.course } },
        ]}
        toolbar={(h) => (
          <>
            <Button variant="secondary" icon={Users} onClick={() => setBulk(true)}>Enrol many</Button>
            <PeopleToolbar label="enrolments" endpoint="/enrolments/" columns="registration_number, course_code (and choose the semester below)" example="2026/U/001,CSC101" params={h.params} reload={h.reload} fileName="enrolments.xlsx"
              selects={[{ name: "semester", label: "Semester (used to find the course codes)", options: semesters, required: true }]} />
          </>
        )}
        rowActions={(e) => (e.status === "ACTIVE" ? <Button variant="ghost" size="small" icon={UserMinus} onClick={() => drop.ask(e)} aria-label={`Drop ${e.student_name} from ${e.course_code}`}>Drop</Button> : null)} />
      {bulk && <BulkModal onClose={() => setBulk(false)} onDone={() => setVersion((v) => v + 1)} />}
      {drop.target && <ConfirmDialog title="Drop this student from the course?" danger confirmLabel="Drop student" loading={drop.busy} onConfirm={drop.confirm} onClose={drop.cancel}
        message={`${drop.target.student_name} will no longer be able to check in to ${drop.target.course_code}. Their past attendance is kept.`} />}
    </>
  );
}
