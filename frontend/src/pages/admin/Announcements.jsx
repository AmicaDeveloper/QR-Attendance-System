import { useState } from "react";
import { useForm } from "react-hook-form";
import { Megaphone, Send, Users } from "lucide-react";
import { apiGet, apiPost } from "../../api/client";
import { Alert, Badge, Button, Card, PageHeader } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { Modal } from "../../components/Modal";
import { InputField, SelectField, TextAreaField } from "../../components/Fields";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { opt, useOptions } from "../../hooks/useOptions";
import { errorMessage, formatDateTime } from "../../utils/format";
import { ROLES } from "../../utils/roles";

const ROLE_OPTIONS = [
  { value: "", label: "Everyone (all roles)" },
  { value: "STUDENT", label: "Students only" },
  { value: "LECTURER", label: "Lecturers only" },
  { value: "ACADEMIC_ADMIN", label: "Academic administrators only" },
];

function ComposeModal({ onClose, onDone }) {
  const toast = useToast();
  const [error, setError] = useState(null);
  const [depts] = useOptions("/departments/", opt.department);
  const [courses] = useOptions("/courses/", opt.course);

  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({
    defaultValues: { title: "", body: "", audience_role: "", department: "", course: "" },
  });

  const submit = async (values) => {
    setError(null);
    try {
      const payload = {
        title: values.title.trim(),
        body: values.body.trim(),
        audience_role: values.audience_role || "",
        department: values.department || null,
        course: values.course || null,
      };
      const res = await apiPost("/announcements/", payload);
      toast.success(`Announcement published to ${res.data.recipient_count || 0} user(s).`);
      onDone();
    } catch (e) {
      setError(e);
    }
  };

  return (
    <Modal title="Publish campus announcement" onClose={onClose} wide>
      <p className="muted">
        Announcements are delivered immediately to user notification centres. Published announcements cannot be edited once dispatched.
      </p>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      <form onSubmit={handleSubmit(submit)} noValidate>
        <InputField
          label="Announcement title"
          name="title"
          required
          maxLength={200}
          register={(n) => register(n, { required: "Title is required." })}
          error={errors.title?.message}
        />
        <TextAreaField
          label="Message body"
          name="body"
          required
          maxLength={5000}
          register={(n) => register(n, { required: "Message body is required." })}
          error={errors.body?.message}
        />
        <div className="grid-3">
          <SelectField
            label="Target audience"
            name="audience_role"
            options={ROLE_OPTIONS}
            register={register}
          />
          <SelectField
            label="Department (optional)"
            name="department"
            options={[{ value: "", label: "All departments" }, ...depts]}
            register={register}
          />
          <SelectField
            label="Course (optional)"
            name="course"
            options={[{ value: "", label: "All courses" }, ...courses]}
            register={register}
          />
        </div>
        <div className="form-actions">
          <Button variant="secondary" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" icon={Send} loading={isSubmitting}>
            Publish announcement
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export default function Announcements() {
  const [page, setPage] = useState(1);
  const [composing, setComposing] = useState(false);
  const state = useApi(() => apiGet("/announcements/", { page, ordering: "-published_at" }), [page]);

  return (
    <>
      <PageHeader
        title="Announcements"
        subtitle="Broadcast messages and urgent notices to students, instructors, or departments."
        actions={
          <Button icon={Megaphone} onClick={() => setComposing(true)}>
            New announcement
          </Button>
        }
      />

      <Card flush>
        <DataTable
          caption="Published announcements"
          rows={state.data}
          loading={state.loading}
          error={state.error}
          onRetry={state.reload}
          pagination={state.pagination}
          onPage={setPage}
          emptyTitle="No announcements published yet"
          emptyText="Publish notices to inform students and staff about schedule changes or deadlines."
          columns={[
            {
              key: "title",
              header: "Announcement",
              render: (a) => (
                <div style={{ maxWidth: 360 }}>
                  <strong>{a.title}</strong>
                  <div className="muted" style={{ whiteSpace: "pre-line", maxHeight: 60, overflow: "hidden" }}>
                    {a.body}
                  </div>
                </div>
              ),
            },
            {
              key: "target",
              header: "Target audience",
              render: (a) => (
                <div className="row" style={{ gap: "0.25rem", flexWrap: "wrap" }}>
                  <Badge tone="info">
                    {a.audience_role ? (ROLES[a.audience_role]?.label || a.audience_role) : "Everyone"}
                  </Badge>
                  {a.department && <Badge>Dept</Badge>}
                  {a.course && <Badge tone="purple">Course</Badge>}
                </div>
              ),
            },
            {
              key: "recipients",
              header: "Recipients",
              render: (a) => (
                <div className="row" style={{ gap: "0.3rem" }}>
                  <Users size={16} className="muted" aria-hidden="true" />
                  <span>{a.recipient_count ?? "—"}</span>
                </div>
              ),
            },
            {
              key: "published",
              header: "Published",
              render: (a) => (
                <>
                  {formatDateTime(a.published_at)}
                  <div className="muted">by {a.author_name}</div>
                </>
              ),
            },
          ]}
        />
      </Card>

      {composing && (
        <ComposeModal
          onClose={() => setComposing(false)}
          onDone={() => { setComposing(false); state.reload(); }}
        />
      )}
    </>
  );
}
