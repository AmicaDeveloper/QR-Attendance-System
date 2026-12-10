import { MailPlus, Power, Smartphone } from "lucide-react";
import { apiPost } from "../../api/client";
import { Badge, Button } from "../../components/ui";
import ResourceManager, { ConfirmDialog, useConfirmedAction } from "../../components/ResourceManager";
import { opt } from "../../hooks/useOptions";
import PeopleToolbar from "./PeopleToolbar";
import { useState } from "react";
import { useToast } from "../../context/ToastContext";
import { errorMessage } from "../../utils/format";

export default function Students() {
  const toast = useToast();
  const [version, setVersion] = useState(0);
  const toggle = useConfirmedAction({ run: (s) => apiPost(`/students/${s.id}/${s.is_active ? "deactivate" : "activate"}/`), success: (s) => (s.is_active ? "Student deactivated." : "Student activated."), onDone: () => setVersion((v) => v + 1) });
  const resend = async (s) => { try { await apiPost(`/students/${s.id}/resend-setup/`); toast.success(`Setup email sent to ${s.email}.`); } catch (e) { toast.error(errorMessage(e)); } };
  const resetDevice = async (s) => {
    try {
      await apiPost(`/students/${s.id}/reset-device/`);
      toast.success(`Registered device reset for ${s.registration_number}.`);
      setVersion((v) => v + 1);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };

  return (
    <>
      <ResourceManager key={version} title="Students" subtitle="Student accounts, registration numbers, and device bindings." endpoint="/students/" entity="student" ordering="registration_number" createLabel="Add student"
        filters={[
          { name: "search", type: "search", label: "Search", placeholder: "Name, reg no, student no, or email" },
          { name: "department", label: "Department", optionsFrom: { url: "/departments/", map: opt.department } },
          { name: "programme", label: "Programme", optionsFrom: { url: "/programmes/", map: opt.programme } },
          { name: "year_of_study", label: "Year", options: [1, 2, 3, 4, 5, 6].map((y) => ({ value: String(y), label: `Year ${y}` })) },
          { name: "user__is_active", label: "Status", options: [{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }] },
        ]}
        columns={[
          { key: "registration_number", header: "Reg. no.", render: (s) => <strong>{s.registration_number}</strong> },
          { key: "student_no", header: "Student no.", render: (s) => <span className="muted">{s.student_no || "—"}</span> },
          { key: "full_name", header: "Student", render: (s) => <>{s.full_name}<div className="muted">{s.email}</div></> },
          { key: "programme_code", header: "Programme" }, { key: "year_of_study", header: "Year" },
          { key: "device_id", header: "Device", render: (s) => s.device_id ? <Badge tone="good">Bound</Badge> : <Badge tone="muted">Unbound</Badge> },
          { key: "is_active", header: "Status", render: (s) => <Badge value={s.is_active ? "ACTIVE" : "EXPIRED"}>{s.is_active ? "Active" : "Inactive"}</Badge> },
        ]}
        fields={[
          { name: "full_name", label: "Full name", required: true },
          { name: "registration_number", label: "Registration number (e.g. KU0049922023, min 12 chars)", required: true },
          { name: "student_no", label: "Student number (e.g. BCSIT/04/028D/AUG/2026, min 22 chars)", required: true },
          { name: "email", label: "Email (optional, auto-generated if blank)", type: "email" },
          { name: "phone", label: "Telephone", type: "tel" },
          { name: "programme", label: "Programme", type: "select", required: true, optionsFrom: { url: "/programmes/", map: opt.programme } },
          { name: "year_of_study", label: "Year of study", type: "number", required: true, default: 1, inputProps: { min: 1 } },
        ]}
        toolbar={(h) => <PeopleToolbar label="students" endpoint="/students/" columns="email, full_name, registration_number, programme_code, year_of_study (optional: phone, student_no)" example="a@example.com,Ada Lovelace,KU0049922023,BSCS,1" params={h.params} reload={h.reload} fileName="students.xlsx" />}
        rowActions={(s) => (
          <>
            {s.device_id && <Button variant="ghost" size="small" icon={Smartphone} onClick={() => resetDevice(s)} aria-label={`Reset device for ${s.full_name}`}>Reset device</Button>}
            <Button variant="ghost" size="small" icon={MailPlus} onClick={() => resend(s)} aria-label={`Resend setup email to ${s.full_name}`}>Resend setup</Button>
            <Button variant="ghost" size="small" icon={Power} onClick={() => toggle.ask(s)} aria-label={`${s.is_active ? "Deactivate" : "Activate"} ${s.full_name}`}>{s.is_active ? "Deactivate" : "Activate"}</Button>
          </>
        )} />
      {toggle.target && <ConfirmDialog title={toggle.target.is_active ? "Deactivate this student?" : "Activate this student?"} danger={toggle.target.is_active} loading={toggle.busy} onConfirm={toggle.confirm} onClose={toggle.cancel}
        confirmLabel={toggle.target.is_active ? "Deactivate" : "Activate"} message={toggle.target.is_active ? `${toggle.target.full_name} will be signed out and unable to sign in. Their attendance records are kept.` : `${toggle.target.full_name} will be able to sign in again.`} />}
    </>
  );
}
