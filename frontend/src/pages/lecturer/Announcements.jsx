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
import { errorMessage, formatDateTime } from "../../utils/format";

function ComposeModal({ courses, onClose, onDone }) {
  const toast = useToast();
  const [error, setError] = useState(null);

  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm({
    defaultValues: { title: "", body: "", course: courses[0]?.value || "" },
  });

  const submit = async (values) => {
    setError(null);
    try {
      const payload = {
        title: values.title.trim(),
        body: values.body.trim(),
        audience_role: "STUDENT",
        course: values.course,
      };
      const res = await apiPost("/announcements/", payload);
      toast.success(`Announcement sent to ${res.data.recipient_count || 0} enrolled student(s).`);
      onDone();
    } catch (e) {
      setError(e);
    }
  };

  return (
    <Modal title="Send course announcement" onClose={onClose} wide>
      <p className="muted">
        Dispatched directly to the notifications inbox of all students enrolled in the selected course.
      </p>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      <form onSubmit={handleSubmit(submit)} noValidate>
        <SelectField
          label="Course"
          name="course"
          required
          options={courses}
          register={(n) => register(n, { required: "Please select a course." })}
          error={errors.course?.message}
        />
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
          register={(n) => register(n, { required: "Body is required." })}
          error={errors.body?.message}
        />
        <div className="form-actions">
          <Button variant="secondary" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button type="submit" icon={Send} loading={isSubmitting}>
            Send to students
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export default function LecturerAnnouncements() {
  const [page, setPage] = useState(1);
  const [composing, setComposing] = useState(false);
  const coursesApi = useApi(() => apiGet("/courses/", { page_size: 100 }), []);
  const state = useApi(() => apiGet("/announcements/", { page, ordering: "-published_at" }), [page]);

  const courseOptions = (coursesApi.data || []).map((c) => ({
    value: c.id,
    label: `${c.code} — ${c.title}`,
  }));

  return (
    <>
      <PageHeader
        title="Course Announcements"
        subtitle="Post class updates, assignment alerts, or session room adjustments to your students."
        actions={
          <Button
            icon={Megaphone}
            disabled={courseOptions.length === 0}
            onClick={() => setComposing(true)}
          >
            New announcement
          </Button>
        }
      />

      <Card flush>
        <DataTable
          caption="Published course announcements"
          rows={state.data}
          loading={state.loading}
          error={state.error}
          onRetry={state.reload}
          pagination={state.pagination}
          onPage={setPage}
          emptyTitle="No announcements sent"
          emptyText="Keep your class informed by publishing timely course notifications."
          columns={[
            {
              key: "title",
              header: "Announcement",
              render: (a) => (
                <div style={{ maxWidth: 380 }}>
                  <strong>{a.title}</strong>
                  <div className="muted" style={{ whiteSpace: "pre-line", maxHeight: 60, overflow: "hidden" }}>
                    {a.body}
                  </div>
                </div>
              ),
            },
            {
              key: "recipients",
              header: "Enrolled students notified",
              render: (a) => (
                <div className="row" style={{ gap: "0.3rem" }}>
                  <Users size={16} className="muted" aria-hidden="true" />
                  <span>{a.recipient_count ?? "—"}</span>
                </div>
              ),
            },
            {
              key: "published",
              header: "Sent at",
              render: (a) => formatDateTime(a.published_at),
            },
          ]}
        />
      </Card>

      {composing && (
        <ComposeModal
          courses={courseOptions}
          onClose={() => setComposing(false)}
          onDone={() => { setComposing(false); state.reload(); }}
        />
      )}
    </>
  );
}
