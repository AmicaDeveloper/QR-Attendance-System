import { useState } from "react";
import { Download, FileUp, Power, Mail } from "lucide-react";
import { apiDownload, apiPost } from "../../api/client";
import { Badge, Button } from "../../components/ui";
import CsvImportModal from "../../components/CsvImportModal";
import ResourceManager, { ConfirmDialog, useConfirmedAction } from "../../components/ResourceManager";
import { useToast } from "../../context/ToastContext";
import { useAction } from "../../hooks/useApi";
import { opt } from "../../hooks/useOptions";
import { errorMessage } from "../../utils/format";

const ACTIVE_FILTER = { name: "user__is_active", label: "Status", options: [{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }] };
const StatusBadge = ({ active }) => <Badge value={active ? "ACTIVE" : "EXPIRED"}>{active ? "Active" : "Inactive"}</Badge>;

/** Shared by students and lecturers: activate/deactivate, resend setup email, CSV import, Excel export. */
function usePeopleTools({ base, noun, importInfo }) {
  const toast = useToast();
  const [version, setVersion] = useState(0);
  const [importing, setImporting] = useState(false);
  const toggle = useConfirmedAction({ run: (p) => apiPost(`${base}${p.id}/${p.is_active ? "deactivate" : "activate"}/`), success: (p) => `${p.full_name} ${p.is_active ? "deactivated" : "activated"}.`, onDone: () => setVersion((v) => v + 1) });
  const [resend] = useAction(async (p) => { await apiPost(`${base}${p.id}/resend-setup/`); toast.success(`Setup email sent to ${p.email}.`); }, { onError: (e) => toast.error(errorMessage(e)) });
  const [exportXlsx, exporting] = useAction(async (params) => { const { page, ordering, ...filters } = params; toast.success(`Downloaded ${await apiDownload(`${base}export/`, filters, `${noun}s.xlsx`)}`); }, { onError: (e) => toast.error(errorMessage(e)) });
  const rowActions = (p) => (
    <>
      <Button variant="ghost" size="small" icon={Mail} onClick={() => resend(p)} aria-label={`Resend setup email to ${p.full_name}`}>Resend setup</Button>
      <Button variant="ghost" size="small" icon={Power} onClick={() => toggle.ask(p)} aria-label={`${p.is_active ? "Deactivate" : "Activate"} ${p.full_name}`}>{p.is_active ? "Deactivate" : "Activate"}</Button>
    </>
  );
  const toolbar = ({ params }) => (
    <>
      <Button variant="secondary" icon={FileUp} onClick={() => setImporting(true)}>Import CSV</Button>
      <Button variant="secondary" icon={Download} loading={exporting} onClick={() => exportXlsx(params)}>Export Excel</Button>
    </>
  );
  const dialogs = (
    <>
      {toggle.target && <ConfirmDialog title={toggle.target.is_active ? `Deactivate ${toggle.target.full_name}?` : `Activate ${toggle.target.full_name}?`} danger={toggle.target.is_active} loading={toggle.busy}
        confirmLabel={toggle.target.is_active ? "Deactivate" : "Activate"} onConfirm={toggle.confirm} onClose={toggle.cancel}
        message={toggle.target.is_active ? "They will be signed out and unable to sign in. Their records are kept." : "They will be able to sign in again."} />}
      {importing && <CsvImportModal title={`Import ${noun}s from CSV`} endpoint={`${base}import/`} {...importInfo} onClose={() => setImporting(false)} onDone={() => { setImporting(false); setVersion((v) => v + 1); }} />}
    </>
  );
  return { version, rowActions, toolbar, dialogs };
}

export function Students() {
  const t = usePeopleTools({ base: "/students/", noun: "student", importInfo: { columns: "email, full_name, registration_number, programme_code, year_of_study (optional: phone)", example: "a@x.test,Ada Okello,2026/U/001,BSCS,1" } });
  return (
    <>
      <ResourceManager key={t.version} title="Students" subtitle="Student accounts. New students receive an email link to set their own password." endpoint="/students/" entity="student" ordering="registration_number"
        filters={[
          { name: "search", type: "search", label: "Search", placeholder: "Name, email or reg. no." },
          { name: "programme", label: "Programme", optionsFrom: { url: "/programmes/", map: opt.programme } },
          { name: "department", label: "Department", optionsFrom: { url: "/departments/", map: opt.department } },
          { name: "year_of_study", label: "Year", options: [1, 2, 3, 4, 5, 6].map((y) => ({ value: String(y), label: `Year ${y}` })) }, ACTIVE_FILTER,
        ]}
        columns={[
          { key: "registration_number", header: "Reg. no.", render: (s) => <strong>{s.registration_number}</strong> },
          { key: "full_name", header: "Student", render: (s) => <>{s.full_name}<div className="muted">{s.email}</div></> },
          { key: "programme_code", header: "Programme" }, { key: "department_code", header: "Department" }, { key: "year_of_study", header: "Year" },
          { key: "is_active", header: "Status", render: (s) => <StatusBadge active={s.is_active} /> },
        ]}
        fields={[
          { name: "full_name", label: "Full name", required: true }, { name: "email", label: "Email", type: "email", required: true }, { name: "phone", label: "Telephone", type: "tel" },
          { name: "registration_number", label: "Registration number", required: true },
          { name: "programme", label: "Programme", type: "select", required: true, optionsFrom: { url: "/programmes/", map: opt.programme } },
          { name: "year_of_study", label: "Year of study", type: "number", required: true, default: 1, inputProps: { min: 1 } },
        ]}
        rowActions={t.rowActions} toolbar={t.toolbar} />
      {t.dialogs}
    </>
  );
}

export function Lecturers() {
  const t = usePeopleTools({ base: "/lecturers/", noun: "lecturer", importInfo: { columns: "email, full_name, staff_id, department_code (optional: phone)", example: "l@x.test,Dr Ben Mugisha,STF-014,CIT" } });
  return (
    <>
      <ResourceManager key={t.version} title="Lecturers" subtitle="Lecturer accounts. New lecturers receive an email link to set their own password." endpoint="/lecturers/" entity="lecturer" ordering="staff_id"
        filters={[{ name: "search", type: "search", label: "Search", placeholder: "Name, email or staff no." }, { name: "department", label: "Department", optionsFrom: { url: "/departments/", map: opt.department } }, ACTIVE_FILTER]}
        columns={[
          { key: "staff_id", header: "Staff no.", render: (l) => <strong>{l.staff_id}</strong> },
          { key: "full_name", header: "Lecturer", render: (l) => <>{l.full_name}<div className="muted">{l.email}</div></> },
          { key: "department_code", header: "Department" }, { key: "is_active", header: "Status", render: (l) => <StatusBadge active={l.is_active} /> },
        ]}
        fields={[
          { name: "full_name", label: "Full name", required: true }, { name: "email", label: "Email", type: "email", required: true }, { name: "phone", label: "Telephone", type: "tel" },
          { name: "staff_id", label: "Staff number", required: true },
          { name: "department", label: "Department", type: "select", required: true, optionsFrom: { url: "/departments/", map: opt.department } },
        ]}
        rowActions={t.rowActions} toolbar={t.toolbar} />
      {t.dialogs}
    </>
  );
}
