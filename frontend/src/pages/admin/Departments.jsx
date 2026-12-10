import { useState } from "react";
import { UserCog } from "lucide-react";
import { apiGet, apiPatch } from "../../api/client";
import { Alert, Badge, Button } from "../../components/ui";
import { Modal } from "../../components/Modal";
import RemoteSelect from "../../components/RemoteSelect";
import ResourceManager from "../../components/ResourceManager";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { errorMessage } from "../../utils/format";
import { hasAnyRole } from "../../utils/roles";

function AdminModal({ department, onClose, onDone }) {
  const toast = useToast();
  const [user, setUser] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const save = async (value) => {
    setBusy(true); setError(null);
    try { await apiPatch(`/departments/${department.id}/`, { admin: value }); toast.success(value ? "Administrator assigned." : "Administrator cleared."); onDone(); }
    catch (e) { setError(e); } finally { setBusy(false); }
  };
  return (
    <Modal title={`Administrator of ${department.code}`} onClose={onClose}>
      <p className="muted">The person must already hold the Academic Administrator role for this department (assign it under Users).</p>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      <RemoteSelect label="Administrator" value={user} onChange={setUser} placeholder="Search by name or email"
        load={(q) => apiGet("/users/", { search: q, role: "ACADEMIC_ADMIN", page_size: 10 }).then((r) => r.data.map((u) => ({ value: u.id, label: `${u.full_name} — ${u.email}` })))} />
      <div className="form-actions">
        <Button variant="secondary" disabled={busy} onClick={() => save(null)}>Clear administrator</Button>
        <Button disabled={!user} loading={busy} onClick={() => save(user.value)}>Assign</Button>
      </div>
    </Modal>
  );
}

export default function Departments() {
  const { user } = useAuth();
  const isSuperAdmin = hasAnyRole(user, ["SUPER_ADMIN"]);
  const [assigning, setAssigning] = useState(null);
  const [version, setVersion] = useState(0);
  return (
    <>
      <ResourceManager
        key={version}
        title="Departments"
        subtitle="Academic departments of the institution."
        endpoint="/departments/"
        entity="department"
        ordering="name"
        canCreate={isSuperAdmin}
        toBody={(body) => ({ ...body, ...(body.code ? { code: body.code.trim().toUpperCase() } : {}) })}
        filters={[
          { name: "search", type: "search", label: "Search", placeholder: "Name or code" },
          { name: "is_active", label: "Status", options: [{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }] },
        ]}
        columns={[
          { key: "code", header: "Code", render: (d) => <strong>{d.code}</strong> },
          { key: "name", header: "Name" },
          { key: "programme_count", header: "Programmes" },
          { key: "course_count", header: "Course units" },
          { key: "is_active", header: "Status", render: (d) => <Badge value={d.is_active ? "ACTIVE" : "EXPIRED"}>{d.is_active ? "Active" : "Inactive"}</Badge> },
        ]}
        fields={[
          { name: "name", label: "Name", required: true, rules: { maxLength: { value: 150, message: "Use 150 characters or fewer." } } },
          { name: "code", label: "Code", required: true, hint: "Short unique code (up to 20 characters), e.g. CIT.", rules: { maxLength: { value: 20, message: "Use 20 characters or fewer." } } },
          { name: "description", label: "Description", type: "textarea" },
          { name: "is_active", label: "Active", type: "checkbox", editOnly: true },
        ]}
        rowActions={isSuperAdmin ? (d) => <Button variant="ghost" size="small" icon={UserCog} onClick={() => setAssigning(d)} aria-label={`Set administrator for ${d.code}`}>Administrator</Button> : undefined}
      />
      {assigning && <AdminModal department={assigning} onClose={() => setAssigning(null)} onDone={() => { setAssigning(null); setVersion((v) => v + 1); }} />}
    </>
  );
}
