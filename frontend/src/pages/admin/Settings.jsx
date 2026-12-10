import { useState } from "react";
import { useForm } from "react-hook-form";
import { Edit2, Plus, Sliders, Trash2 } from "lucide-react";
import { apiDelete, apiGet, apiPatch, apiPost } from "../../api/client";
import { Alert, Badge, Button, Card, PageHeader } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { Modal } from "../../components/Modal";
import { InputField, SelectField } from "../../components/Fields";
import { ConfirmDialog, useConfirmedAction } from "../../components/ResourceManager";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { opt, useOptions } from "../../hooks/useOptions";
import { errorMessage, formatDateTime } from "../../utils/format";

function RuleModal({ rule, onClose, onDone }) {
  const toast = useToast();
  const [error, setError] = useState(null);
  const [depts] = useOptions("/departments/", opt.department);
  const [courses] = useOptions("/courses/", opt.course);

  const isEdit = Boolean(rule?.id);
  const { register, handleSubmit, watch, formState: { errors, isSubmitting } } = useForm({
    defaultValues: {
      department: rule?.department || "",
      course: rule?.course || "",
      late_after_minutes: rule?.late_after_minutes ?? 15,
      token_ttl_seconds: rule?.token_ttl_seconds ?? 30,
      token_grace_seconds: rule?.token_grace_seconds ?? 10,
      refresh_interval_seconds: rule?.refresh_interval_seconds ?? 15,
      low_attendance_threshold: rule?.low_attendance_threshold ?? 75,
      correction_window_days: rule?.correction_window_days ?? 14,
    },
  });

  const ttl = watch("token_ttl_seconds");

  const submit = async (values) => {
    setError(null);
    try {
      const payload = {
        late_after_minutes: Number(values.late_after_minutes),
        token_ttl_seconds: Number(values.token_ttl_seconds),
        token_grace_seconds: Number(values.token_grace_seconds),
        refresh_interval_seconds: Number(values.refresh_interval_seconds),
        low_attendance_threshold: Number(values.low_attendance_threshold),
        correction_window_days: Number(values.correction_window_days),
      };
      if (!isEdit) {
        payload.department = values.department || null;
        payload.course = values.course || null;
      }

      if (isEdit) {
        await apiPatch(`/attendance/rules/${rule.id}/`, payload);
        toast.success("Attendance rule updated.");
      } else {
        await apiPost("/attendance/rules/", payload);
        toast.success("Attendance rule created.");
      }
      onDone();
    } catch (e) {
      setError(e);
    }
  };

  return (
    <Modal title={isEdit ? "Edit attendance rule" : "Configure attendance rule"} onClose={onClose} wide>
      <p className="muted">
        Rules govern dynamic QR rotation timers, late-arrival tolerance, student correction request windows, and low-attendance alerts.
      </p>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      <form onSubmit={handleSubmit(submit)} noValidate>
        {!isEdit && (
          <div className="grid-2">
            <SelectField
              label="Department scope (optional)"
              name="department"
              options={[{ value: "", label: "Institutional default (no dept)" }, ...depts]}
              register={register}
            />
            <SelectField
              label="Course scope (optional)"
              name="course"
              options={[{ value: "", label: "Institutional default (no course)" }, ...courses]}
              register={register}
            />
          </div>
        )}

        <div className="grid-2">
          <InputField
            label="Late tolerance (minutes)"
            name="late_after_minutes"
            type="number"
            required
            hint="0 to 180 minutes after session starts."
            register={(n) => register(n, { min: { value: 0, message: "Min 0" }, max: { value: 180, message: "Max 180" } })}
            error={errors.late_after_minutes?.message}
          />
          <InputField
            label="QR Token TTL (seconds)"
            name="token_ttl_seconds"
            type="number"
            required
            hint="10 to 300 seconds."
            register={(n) => register(n, { min: { value: 10, message: "Min 10" }, max: { value: 300, message: "Max 300" } })}
            error={errors.token_ttl_seconds?.message}
          />
        </div>

        <div className="grid-2">
          <InputField
            label="QR Refresh interval (seconds)"
            name="refresh_interval_seconds"
            type="number"
            required
            hint="How frequently the projector screen rotates QR codes (5 to 300 s)."
            register={(n) =>
              register(n, {
                min: { value: 5, message: "Min 5" },
                max: { value: 300, message: "Max 300" },
                validate: (v) => Number(v) <= Number(ttl) || "Refresh interval cannot exceed Token TTL.",
              })
            }
            error={errors.refresh_interval_seconds?.message}
          />
          <InputField
            label="Grace period (seconds)"
            name="token_grace_seconds"
            type="number"
            required
            hint="Network transit buffer after token expiration (0 to 60 s)."
            register={(n) => register(n, { min: { value: 0, message: "Min 0" }, max: { value: 60, message: "Max 60" } })}
            error={errors.token_grace_seconds?.message}
          />
        </div>

        <div className="grid-2">
          <InputField
            label="Low attendance threshold (%)"
            name="low_attendance_threshold"
            type="number"
            required
            hint="Attendance % below which warnings are triggered (0 to 100%)."
            register={(n) => register(n, { min: { value: 0, message: "Min 0" }, max: { value: 100, message: "Max 100" } })}
            error={errors.low_attendance_threshold?.message}
          />
          <InputField
            label="Correction window (days)"
            name="correction_window_days"
            type="number"
            required
            hint="Allowed window for students to submit correction requests (1 to 90 days)."
            register={(n) => register(n, { min: { value: 1, message: "Min 1" }, max: { value: 90, message: "Max 90" } })}
            error={errors.correction_window_days?.message}
          />
        </div>

        <div className="form-actions">
          <Button variant="secondary" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" icon={Sliders} loading={isSubmitting}>
            {isEdit ? "Save changes" : "Create rule"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export default function Settings() {
  const [editing, setEditing] = useState(null);
  const [creating, setCreating] = useState(false);
  const state = useApi(() => apiGet("/attendance/rules/"), []);

  const deleteAction = useConfirmedAction({
    run: (r) => apiDelete(`/attendance/rules/${r.id}/`),
    success: "Rule removed.",
    onDone: state.reload,
  });

  return (
    <>
      <PageHeader
        title="System Attendance Rules"
        subtitle="Configure institution-wide or department-specific attendance validation, QR token lifetimes, and thresholds."
        actions={
          <Button icon={Plus} onClick={() => setCreating(true)}>
            Add custom rule
          </Button>
        }
      />

      <Card flush>
        <DataTable
          caption="Configured attendance rules"
          rows={state.data}
          loading={state.loading}
          error={state.error}
          onRetry={state.reload}
          emptyTitle="No attendance rules configured"
          columns={[
            {
              key: "scope",
              header: "Scope",
              render: (r) => {
                if (!r.department && !r.course) return <Badge tone="good">Institutional default</Badge>;
                if (r.department) return <Badge tone="info">Department override</Badge>;
                return <Badge tone="purple">Course override</Badge>;
              },
            },
            { key: "qr", header: "QR Token TTL & Refresh", render: (r) => `${r.token_ttl_seconds}s TTL · ${r.refresh_interval_seconds}s refresh (+${r.token_grace_seconds}s grace)` },
            { key: "late", header: "Late tolerance", render: (r) => `${r.late_after_minutes} mins` },
            { key: "threshold", header: "Low attendance alert", render: (r) => `${r.low_attendance_threshold}%` },
            { key: "window", header: "Correction window", render: (r) => `${r.correction_window_days} days` },
            { key: "updated_at", header: "Last updated", render: (r) => formatDateTime(r.updated_at) },
          ]}
          actions={(r) => (
            <div className="row" style={{ justifyContent: "flex-end", gap: "0.25rem" }}>
              <Button variant="ghost" size="small" icon={Edit2} onClick={() => setEditing(r)} aria-label="Edit rule">Edit</Button>
              {(r.department || r.course) && (
                <Button variant="ghost" size="small" icon={Trash2} onClick={() => deleteAction.ask(r)} aria-label="Delete rule">Delete</Button>
              )}
            </div>
          )}
        />
      </Card>

      {(creating || editing) && (
        <RuleModal
          rule={editing}
          onClose={() => { setCreating(false); setEditing(null); }}
          onDone={() => { setCreating(false); setEditing(null); state.reload(); }}
        />
      )}

      {deleteAction.target && (
        <ConfirmDialog
          title="Delete custom attendance rule?"
          danger
          confirmLabel="Delete rule"
          loading={deleteAction.busy}
          onConfirm={deleteAction.confirm}
          onClose={deleteAction.cancel}
          message="Deleting this override will cause the scope to inherit the general institutional default rules."
        />
      )}
    </>
  );
}
