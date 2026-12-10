import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { Plus, Pencil } from "lucide-react";
import { apiGet, apiPatch, apiPost } from "../api/client";
import { Alert, Button, Card, PageHeader } from "./ui";
import { DataTable } from "./DataTable";
import { Modal, ConfirmDialog } from "./Modal";
import { CheckboxField, FilterInput, FilterSelect, SelectField, TextAreaField, TextField } from "./Fields";
import RemoteSelect from "./RemoteSelect";
import { useToast } from "../context/ToastContext";
import { useAction, useApi } from "../hooks/useApi";
import { useDebounce } from "../hooks/useDebounce";
import { useOptions } from "../hooks/useOptions";
import { errorMessage, fieldErrors } from "../utils/format";

/* ---- filter bar -------------------------------------------------------------------------------------------------------- */
function FilterControl({ f, value, onChange }) {
  const [options] = useOptions(f.optionsFrom?.url, f.optionsFrom?.map, f.optionsFrom?.params);
  if (f.type === "search") return <FilterInput label={f.label} value={value} onChange={onChange} placeholder={f.placeholder} />;
  if (f.type === "date") return <FilterInput label={f.label} type="date" value={value} onChange={onChange} />;
  return <FilterSelect label={f.label} value={value} onChange={onChange} options={f.options || options} placeholder={f.placeholder || "All"} />;
}

/* ---- form -------------------------------------------------------------------------------------------------------------- */
function FormField({ f, register, control, errors, watch }) {
  const [options] = useOptions(f.type === "select" ? f.optionsFrom?.url : undefined, f.optionsFrom?.map, typeof f.optionsFrom?.params === "function" ? f.optionsFrom.params(watch) : f.optionsFrom?.params);
  const error = errors[f.name]?.message;
  const rules = { required: f.required ? `${f.label} is required.` : false, ...(f.rules || {}) };
  const reg = (n) => register(n, rules);
  if (f.type === "checkbox") return <CheckboxField label={f.label} name={f.name} register={register} />;
  if (f.type === "textarea") return <TextAreaField label={f.label} name={f.name} hint={f.hint} register={reg} error={error} />;
  if (f.type === "select") return <SelectField label={f.label} name={f.name} hint={f.hint} options={f.options || options} placeholder={f.required ? "Choose…" : "None"} register={reg} error={error} />;
  if (f.type === "remote") {
    return <Controller name={f.name} control={control} rules={{ required: f.required ? `${f.label} is required.` : false }}
      render={({ field }) => <><RemoteSelect label={f.label} hint={f.hint} value={field.value || null} onChange={field.onChange} load={f.load} placeholder={f.placeholder} />{error && <span className="error" role="alert">{error}</span>}</>} />;
  }
  return <TextField label={f.label} name={f.name} type={f.type || "text"} hint={f.hint} register={reg} error={error} {...(f.inputProps || {})} />;
}

const initialValue = (f, row) => {
  if (row) { const v = f.get ? f.get(row) : row[f.name]; return v ?? (f.type === "checkbox" ? false : ""); }
  return f.default ?? (f.type === "checkbox" ? false : f.type === "remote" ? null : "");
};

function toApiValue(f, v, editing) {
  if (f.type === "checkbox") return Boolean(v);
  if (f.type === "remote") return v ? v.value : editing ? null : undefined;
  if (v === "" || v === undefined || v === null) return editing && f.type !== "text" && f.type !== "email" && f.type !== "tel" && f.type !== "textarea" ? null : editing ? "" : undefined;
  if (f.type === "number") return Number(v);
  if (f.type === "datetime-local") return new Date(v).toISOString();
  return typeof v === "string" ? v.trim() : v;
}

function RecordForm({ fields, row, endpoint, entity, toBody, onClose, onSaved, title }) {
  const toast = useToast();
  const editing = Boolean(row);
  const visible = fields.filter((f) => (editing ? !f.createOnly : !f.editOnly));
  const { register, control, handleSubmit, setError, watch, formState: { errors, isSubmitting } } = useForm({ defaultValues: Object.fromEntries(visible.map((f) => [f.name, initialValue(f, row)])) });
  const [formError, setFormError] = useState(null);
  const submit = async (values) => {
    setFormError(null);
    let body = {};
    visible.forEach((f) => { const v = toApiValue(f, values[f.name], editing); if (v !== undefined) body[f.name] = v; });
    if (toBody) body = toBody(body, values, editing);
    try {
      if (editing) await apiPatch(`${endpoint}${row.id}/`, body); else await apiPost(endpoint, body);
      const label = entity.charAt(0).toUpperCase() + entity.slice(1);
      toast.success(editing ? `${label} updated.` : `${label} created.`);
      onSaved();
    } catch (e) {
      const fe = fieldErrors(e);
      Object.entries(fe).forEach(([k, v]) => setError(k, { message: v }));
      if (!Object.keys(fe).length || e.details?.detail || e.details?.non_field_errors) setFormError(e);
      else if (Object.keys(fe).some((k) => !visible.some((f) => f.name === k))) setFormError(e);
    }
  };
  const multiCol = visible.length >= 5;
  return (
    <Modal title={title || (editing ? `Edit ${entity}` : `Add ${entity}`)} onClose={onClose} wide={multiCol}>
      {formError && <Alert type="error">{errorMessage(formError)}</Alert>}
      <form onSubmit={handleSubmit(submit)} noValidate>
        <div className={multiCol ? "form-grid-2" : undefined}>
          {visible.map((f) => (
            <div key={f.name} className={multiCol && (f.type === "textarea" || f.type === "checkbox" || f.fullWidth) ? "span-full" : undefined}>
              <FormField f={f} register={register} control={control} errors={errors} watch={watch} />
            </div>
          ))}
        </div>
        <div className="form-actions">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" icon={editing ? Pencil : Plus} loading={isSubmitting}>{editing ? "Save changes" : "Create"}</Button>
        </div>
      </form>
    </Modal>
  );
}

/** A confirmed, one-click server action (deactivate, activate, unlock, end…). */
export function useConfirmedAction({ run, onDone, success }) {
  const toast = useToast();
  const [target, setTarget] = useState(null);
  const [go, busy] = useAction(async () => { await run(target); toast.success(typeof success === "function" ? success(target) : success); setTarget(null); onDone?.(); },
    { onError: (e) => { toast.error(errorMessage(e)); setTarget(null); } });
  return { target, ask: setTarget, cancel: () => setTarget(null), confirm: go, busy };
}

/* ---- the manager ------------------------------------------------------------------------------------------------------- */
export default function ResourceManager({
  title, subtitle, endpoint, columns, filters = [], fields = [], canCreate = true, canEdit = true, createLabel, entity = "record", rowActions, toolbar,
  ordering, toBody, rowKey, emptyTitle, emptyText, caption, embedded,
}) {
  const [values, setValues] = useState(() => Object.fromEntries(filters.map((f) => [f.name, f.default ?? ""])));
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState(null);
  const searchFilter = filters.find((f) => f.type === "search");
  const debouncedSearch = useDebounce(searchFilter ? values[searchFilter.name] : "");
  const params = { ...Object.fromEntries(filters.filter((f) => f.type !== "search").map((f) => [f.name, values[f.name] || undefined])), ...(searchFilter ? { [searchFilter.name]: debouncedSearch || undefined } : {}), page, ordering };
  const state = useApi(() => apiGet(endpoint, params), [endpoint, JSON.stringify(params)]);
  const set = (name) => (v) => { setValues((s) => ({ ...s, [name]: v })); setPage(1); };
  const helpers = { reload: state.reload, params };
  const allActions = (r) => (
    <div className="row" style={{ justifyContent: "flex-end" }}>
      {rowActions?.(r, helpers)}
      {canEdit && <Button variant="ghost" size="small" icon={Pencil} onClick={() => setEditing(r)} aria-label={`Edit ${r.__label || r.name || r.code || r.title || r.email || r.registration_number || r.label || "record"}`}>Edit</Button>}
    </div>
  );
  return (
    <>
      {(() => {
        const actions = <>{toolbar?.(helpers)}{canCreate && <Button icon={Plus} onClick={() => setEditing("new")}>{createLabel || `Add ${entity}`}</Button>}</>;
        return embedded
          ? <div className="row between" style={{ marginBottom: "0.75rem" }}><div><h2 style={{ margin: 0 }}>{title}</h2>{subtitle && <p className="muted" style={{ margin: 0 }}>{subtitle}</p>}</div><div className="row">{actions}</div></div>
          : <PageHeader title={title} subtitle={subtitle} actions={actions} />;
      })()}
      {filters.length > 0 && <div className="filters">{filters.map((f) => <FilterControl key={f.name} f={f} value={values[f.name]} onChange={set(f.name)} />)}</div>}
      <Card flush>
        <DataTable caption={caption || title} rows={state.data} loading={state.loading} error={state.error} onRetry={state.reload} pagination={state.pagination} onPage={setPage}
          rowKey={rowKey} emptyTitle={emptyTitle || `No ${entity}s found`} emptyText={emptyText} columns={columns} actions={canEdit || rowActions ? allActions : undefined} />
      </Card>
      {editing && <RecordForm fields={fields} row={editing === "new" ? null : editing} endpoint={endpoint} entity={entity} toBody={toBody} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); state.reload(); }} />}
    </>
  );
}

export { ConfirmDialog };
