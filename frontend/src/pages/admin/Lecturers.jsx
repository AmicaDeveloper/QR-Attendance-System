import { useState } from "react";
import { MailPlus, Power } from "lucide-react";
import { apiPost } from "../../api/client";
import { Badge, Button } from "../../components/ui";
import ResourceManager, { ConfirmDialog, useConfirmedAction } from "../../components/ResourceManager";
import { useToast } from "../../context/ToastContext";
import { opt } from "../../hooks/useOptions";
import { errorMessage } from "../../utils/format";
import PeopleToolbar from "./PeopleToolbar";

export default function Lecturers() {
  const toast = useToast();
  const [version, setVersion] = useState(0);
  const toggle = useConfirmedAction({ run: (l) => apiPost(`/lecturers/${l.id}/${l.is_active ? "deactivate" : "activate"}/`), success: (l) => (l.is_active ? "Lecturer deactivated." : "Lecturer activated."), onDone: () => setVersion((v) => v + 1) });
  const resend = async (l) => { try { await apiPost(`/lecturers/${l.id}/resend-setup/`); toast.success(`Setup email sent to ${l.email}.`); } catch (e) { toast.error(errorMessage(e)); } };
  return (
    <>
      <ResourceManager key={version} title="Lecturers" subtitle="Teaching staff accounts. New lecturers receive an email link to set their password." endpoint="/lecturers/" entity="lecturer" ordering="staff_id" createLabel="Add lecturer"
        filters={[
          { name: "search", type: "search", label: "Search", placeholder: "Name, email or staff no." },
          { name: "department", label: "Department", optionsFrom: { url: "/departments/", map: opt.department } },
          { name: "user__is_active", label: "Status", options: [{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }] },
        ]}
        columns={[
          { key: "staff_id", header: "Staff no.", render: (l) => <strong>{l.staff_id}</strong> },
          { key: "full_name", header: "Lecturer", render: (l) => <>{l.full_name}<div className="muted">{l.email}</div></> },
          { key: "department_code", header: "Department" },
          { key: "is_active", header: "Status", render: (l) => <Badge value={l.is_active ? "ACTIVE" : "EXPIRED"}>{l.is_active ? "Active" : "Inactive"}</Badge> },
        ]}
        fields={[
          { name: "full_name", label: "Full name", required: true }, { name: "email", label: "Email", type: "email", required: true }, { name: "phone", label: "Telephone", type: "tel" },
          { name: "staff_id", label: "Staff number", required: true },
          { name: "department", label: "Department", type: "select", required: true, optionsFrom: { url: "/departments/", map: opt.department } },
        ]}
        toolbar={(h) => <PeopleToolbar label="lecturers" endpoint="/lecturers/" columns="email, full_name, staff_id, department_code (optional: phone)" example="l@example.com,Grace Hopper,STF-010,CIT" params={h.params} reload={h.reload} fileName="lecturers.xlsx" />}
        rowActions={(l) => (
          <>
            <Button variant="ghost" size="small" icon={MailPlus} onClick={() => resend(l)} aria-label={`Resend setup email to ${l.full_name}`}>Resend setup</Button>
            <Button variant="ghost" size="small" icon={Power} onClick={() => toggle.ask(l)} aria-label={`${l.is_active ? "Deactivate" : "Activate"} ${l.full_name}`}>{l.is_active ? "Deactivate" : "Activate"}</Button>
          </>
        )} />
      {toggle.target && <ConfirmDialog title={toggle.target.is_active ? "Deactivate this lecturer?" : "Activate this lecturer?"} danger={toggle.target.is_active} loading={toggle.busy} onConfirm={toggle.confirm} onClose={toggle.cancel}
        confirmLabel={toggle.target.is_active ? "Deactivate" : "Activate"} message={toggle.target.is_active ? `${toggle.target.full_name} will be signed out and unable to sign in. Their course assignments and records are kept.` : `${toggle.target.full_name} will be able to sign in again.`} />}
    </>
  );
}
