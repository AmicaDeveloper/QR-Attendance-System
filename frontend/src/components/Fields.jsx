import { useId } from "react";

function Field({ label, hint, error, children, id }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children}
      {hint && !error && <span className="hint" id={`${id}-hint`}>{hint}</span>}
      {error && <span className="error" id={`${id}-err`} role="alert">{error}</span>}
    </div>
  );
}

const aria = (id, error, hint) => ({ "aria-invalid": error ? "true" : "false", "aria-describedby": error ? `${id}-err` : hint ? `${id}-hint` : undefined });

export function TextField({ label, hint, error, register, name, type = "text", ...rest }) {
  const id = useId();
  return (
    <Field id={id} label={label} hint={hint} error={error}>
      <input id={id} className="input" type={type} {...aria(id, error, hint)} {...(register ? register(name) : { name })} {...rest} />
    </Field>
  );
}
export const InputField = TextField;

export function SelectField({ label, hint, error, register, name, options, placeholder, ...rest }) {
  const id = useId();
  return (
    <Field id={id} label={label} hint={hint} error={error}>
      <select id={id} className="select" {...aria(id, error, hint)} {...(register ? register(name) : { name })} {...rest}>
        {placeholder !== undefined && <option value="">{placeholder}</option>}
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </Field>
  );
}

export function TextAreaField({ label, hint, error, register, name, ...rest }) {
  const id = useId();
  return (
    <Field id={id} label={label} hint={hint} error={error}>
      <textarea id={id} className="textarea" {...aria(id, error, hint)} {...(register ? register(name) : { name })} {...rest} />
    </Field>
  );
}

export function CheckboxField({ label, register, name, ...rest }) {
  const id = useId();
  return (
    <div className="checkbox">
      <input id={id} type="checkbox" {...(register ? register(name) : { name })} {...rest} />
      <label htmlFor={id}>{label}</label>
    </div>
  );
}

/** Controlled inputs for filter bars (no react-hook-form needed). */
export function FilterInput({ label, value, onChange, type = "text", ...rest }) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} className="input" type={type} value={value ?? ""} onChange={(e) => onChange(e.target.value)} {...rest} />
    </div>
  );
}

export function FilterSelect({ label, value, onChange, options, placeholder = "All" }) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select id={id} className="select" value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
        <option value="">{placeholder}</option>
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </div>
  );
}
