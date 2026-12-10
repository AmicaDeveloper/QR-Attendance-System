import { useState } from "react";
import { useForm } from "react-hook-form";
import { KeyRound, Lock, MailPlus, Power, Shield, ShieldCheck, Unlock, UserPlus } from "lucide-react";
import { apiGet, apiPost } from "../../api/client";
import { Alert, Badge, Button, Card, PageHeader } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { Modal } from "../../components/Modal";
import { FilterInput, FilterSelect, InputField, SelectField } from "../../components/Fields";
import { ConfirmDialog, useConfirmedAction } from "../../components/ResourceManager";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { useDebounce } from "../../hooks/useDebounce";
import { opt, useOptions } from "../../hooks/useOptions";
import { errorMessage, formatDateTime } from "../../utils/format";
import { ROLES } from "../../utils/roles";

const ROLE_OPTIONS = [
  { value: "SUPER_ADMIN", label: "Super Administrator" },
  { value: "ACADEMIC_ADMIN", label: "Academic Administrator" },
  { value: "LECTURER", label: "Lecturer" },
  { value: "STUDENT", label: "Student" },
  { value: "AUDIT_REVIEWER", label: "Privacy / Audit Reviewer" },
];

function CreateUserModal({ onClose, onDone }) {
  const toast = useToast();
  const [error, setError] = useState(null);
  const [depts] = useOptions("/departments/", opt.department);
  const { register, handleSubmit, watch, formState: { errors, isSubmitting } } = useForm({
    defaultValues: { full_name: "", email: "", phone: "", role: "LECTURER", department: "" },
  });

  const selectedRole = watch("role");
  const needsDept = selectedRole === "ACADEMIC_ADMIN" || selectedRole === "LECTURER";

  const submit = async (values) => {
    setError(null);
    try {
      const payload = {
        full_name: values.full_name.trim(),
        email: values.email.trim().toLowerCase(),
        phone: values.phone.trim() || undefined,
        roles: [
          {
            role: values.role,
            ...(needsDept && values.department ? { department: values.department } : {}),
          },
        ],
      };
      await apiPost("/users/", payload);
      toast.success(`User ${values.full_name} created. Account setup link dispatched via email.`);
      onDone();
    } catch (e) {
      setError(e);
    }
  };

  return (
    <Modal title="Create institutional account" onClose={onClose}>
      <p className="muted">
        The user will receive an email link to configure their credentials securely.
      </p>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      <form onSubmit={handleSubmit(submit)} noValidate>
        <InputField
          label="Full name"
          name="full_name"
          required
          register={(n) => register(n, { required: "Full name is required." })}
          error={errors.full_name?.message}
        />
        <InputField
          label="Email address"
          name="email"
          type="email"
          required
          register={(n) => register(n, { required: "Valid email is required." })}
          error={errors.email?.message}
        />
        <InputField
          label="Telephone (optional)"
          name="phone"
          type="tel"
          register={register}
        />
        <SelectField
          label="Primary system role"
          name="role"
          options={ROLE_OPTIONS}
          register={register}
        />
        {needsDept && (
          <SelectField
            label="Department"
            name="department"
            options={[{ value: "", label: "No department" }, ...depts]}
            register={register}
          />
        )}
        <div className="form-actions">
          <Button variant="secondary" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" icon={UserPlus} loading={isSubmitting}>
            Create user
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function ManageRolesModal({ user, onClose, onDone }) {
  const toast = useToast();
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [depts] = useOptions("/departments/", opt.department);
  const [role, setRole] = useState("LECTURER");
  const [department, setDepartment] = useState("");

  const needsDept = role === "ACADEMIC_ADMIN" || role === "LECTURER";

  const addRole = async () => {
    setBusy(true);
    setError(null);
    try {
      await apiPost(`/users/${user.id}/roles/`, {
        role,
        ...(needsDept && department ? { department } : {}),
      });
      toast.success("Role assigned.");
      onDone();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const revokeRole = async (r) => {
    setBusy(true);
    setError(null);
    try {
      await apiPost(`/users/${user.id}/roles/revoke/`, {
        role: r.role,
        department: r.department || undefined,
      });
      toast.success("Role revoked.");
      onDone();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title={`Roles for ${user.full_name}`} onClose={onClose} wide>
      <p className="muted">{user.email}</p>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}

      <h3>Current roles</h3>
      {(!user.roles || user.roles.length === 0) ? (
        <p className="muted">This account has no assigned roles.</p>
      ) : (
        <div className="stack" style={{ gap: "0.5rem", marginBottom: "1.25rem" }}>
          {user.roles.map((r, i) => (
            <div key={i} className="row between" style={{ padding: "0.5rem 0", borderBottom: "1px solid var(--grey-100)" }}>
              <div className="row" style={{ gap: "0.5rem" }}>
                <Badge tone="info">{ROLES[r.role]?.label || r.role}</Badge>
                {r.department_code && (
                  <span className="muted">Dept: {r.department_code}</span>
                )}
              </div>
              <Button
                variant="ghost"
                size="small"
                disabled={busy}
                onClick={() => revokeRole(r)}
                aria-label={`Revoke ${r.role}`}
              >
                Revoke
              </Button>
            </div>
          ))}
        </div>
      )}

      <h3>Assign new role</h3>
      <div className="filters" style={{ alignItems: "flex-end", marginBottom: "1rem" }}>
        <FilterSelect
          label="Role"
          value={role}
          onChange={setRole}
          options={ROLE_OPTIONS}
        />
        {needsDept && (
          <FilterSelect
            label="Department"
            value={department}
            onChange={setDepartment}
            options={[{ value: "", label: "No department" }, ...depts]}
          />
        )}
        <Button disabled={busy} onClick={addRole} icon={ShieldCheck}>
          Assign
        </Button>
      </div>

      <div className="form-actions">
        <Button variant="secondary" onClick={onClose}>
          Close
        </Button>
      </div>
    </Modal>
  );
}

export default function Users() {
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [managingRoles, setManagingRoles] = useState(null);

  const q = useDebounce(search);

  const queryParams = {
    search: q || undefined,
    role: role || undefined,
    is_active: status === "ACTIVE" ? "true" : status === "INACTIVE" ? "false" : undefined,
    page,
    ordering: "-created_at",
  };

  const state = useApi(() => apiGet("/users/", queryParams), [q, role, status, page]);

  const toggleStatus = useConfirmedAction({
    run: (u) => apiPost(`/users/${u.id}/${u.is_active ? "deactivate" : "activate"}/`),
    success: (u) => (u.is_active ? "User account deactivated." : "User account activated."),
    onDone: () => state.reload(),
  });

  const unlockUser = async (u) => {
    try {
      await apiPost(`/users/${u.id}/unlock/`);
      toast.success(`Account for ${u.full_name} unlocked.`);
      state.reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };

  const sendReset = async (u) => {
    try {
      await apiPost(`/users/${u.id}/send-password-reset/`);
      toast.success(`Password reset instructions sent to ${u.email}.`);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };

  return (
    <>
      <PageHeader
        title="User Accounts"
        subtitle="Manage administrative, academic, staff, and student logins across the university."
        actions={
          <Button icon={UserPlus} onClick={() => setCreating(true)}>
            Add user
          </Button>
        }
      />

      <div className="filters">
        <FilterInput
          label="Search"
          placeholder="Name or email"
          value={search}
          onChange={(v) => { setSearch(v); setPage(1); }}
        />
        <FilterSelect
          label="Role"
          value={role}
          onChange={(v) => { setRole(v); setPage(1); }}
          options={ROLE_OPTIONS}
          placeholder="All roles"
        />
        <FilterSelect
          label="Status"
          value={status}
          onChange={(v) => { setStatus(v); setPage(1); }}
          options={[
            { value: "ACTIVE", label: "Active" },
            { value: "INACTIVE", label: "Inactive" },
          ]}
          placeholder="All statuses"
        />
      </div>

      <Card flush>
        <DataTable
          caption="Institutional user accounts"
          rows={state.data}
          loading={state.loading}
          error={state.error}
          onRetry={state.reload}
          pagination={state.pagination}
          onPage={setPage}
          emptyTitle="No users found"
          columns={[
            {
              key: "user",
              header: "User",
              render: (u) => (
                <>
                  <strong>{u.full_name}</strong>
                  <div className="muted">{u.email}</div>
                  {u.phone && <div className="muted">{u.phone}</div>}
                </>
              ),
            },
            {
              key: "roles",
              header: "Roles",
              render: (u) => (
                <div className="row" style={{ gap: "0.25rem", flexWrap: "wrap" }}>
                  {(u.roles || []).map((r, i) => (
                    <Badge key={i} tone="info">
                      {ROLES[r.role]?.label || r.role}
                      {r.department_code ? ` (${r.department_code})` : ""}
                    </Badge>
                  ))}
                </div>
              ),
            },
            {
              key: "status",
              header: "Status",
              render: (u) => (
                <div className="row" style={{ gap: "0.25rem" }}>
                  {u.is_locked ? (
                    <Badge tone="bad">Locked</Badge>
                  ) : u.is_active ? (
                    <Badge tone="good">Active</Badge>
                  ) : (
                    <Badge>Inactive</Badge>
                  )}
                  {u.must_change_password && <Badge tone="warn">Password setup pending</Badge>}
                </div>
              ),
            },
            {
              key: "last_login",
              header: "Last active",
              render: (u) => (u.last_login ? formatDateTime(u.last_login) : "Never"),
            },
          ]}
          actions={(u) => (
            <div className="row" style={{ justifyContent: "flex-end", gap: "0.25rem" }}>
              <Button
                variant="ghost"
                size="small"
                icon={Shield}
                onClick={() => setManagingRoles(u)}
                aria-label={`Manage roles for ${u.full_name}`}
              >
                Roles
              </Button>
              {u.is_locked && (
                <Button
                  variant="ghost"
                  size="small"
                  icon={Unlock}
                  onClick={() => unlockUser(u)}
                  aria-label={`Unlock account for ${u.full_name}`}
                >
                  Unlock
                </Button>
              )}
              <Button
                variant="ghost"
                size="small"
                icon={MailPlus}
                onClick={() => sendReset(u)}
                aria-label={`Send password reset to ${u.full_name}`}
              >
                Reset password
              </Button>
              <Button
                variant="ghost"
                size="small"
                icon={Power}
                onClick={() => toggleStatus.ask(u)}
                aria-label={`${u.is_active ? "Deactivate" : "Activate"} ${u.full_name}`}
              >
                {u.is_active ? "Deactivate" : "Activate"}
              </Button>
            </div>
          )}
        />
      </Card>

      {creating && (
        <CreateUserModal
          onClose={() => setCreating(false)}
          onDone={() => { setCreating(false); state.reload(); }}
        />
      )}

      {managingRoles && (
        <ManageRolesModal
          user={managingRoles}
          onClose={() => setManagingRoles(null)}
          onDone={() => { setManagingRoles(null); state.reload(); }}
        />
      )}

      {toggleStatus.target && (
        <ConfirmDialog
          title={toggleStatus.target.is_active ? "Deactivate this user account?" : "Activate this user account?"}
          danger={toggleStatus.target.is_active}
          loading={toggleStatus.busy}
          onConfirm={toggleStatus.confirm}
          onClose={toggleStatus.cancel}
          confirmLabel={toggleStatus.target.is_active ? "Deactivate" : "Activate"}
          message={
            toggleStatus.target.is_active
              ? `${toggleStatus.target.full_name} will be immediately signed out and unable to log in until re-activated. Their historical attendance and audit records are preserved.`
              : `${toggleStatus.target.full_name} will be able to log in to their account.`
          }
        />
      )}
    </>
  );
}
