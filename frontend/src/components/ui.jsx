import { AlertCircle, Inbox, RefreshCw } from "lucide-react";
import { STATUS } from "../utils/format";

export function Spinner({ label }) {
  return <span className="spinner" role={label ? "status" : undefined} aria-label={label} aria-hidden={label ? undefined : true} />;
}

export function Button({ variant = "primary", size, block, loading, icon: Icon, children, className = "", type = "button", ...rest }) {
  const cls = ["btn", variant === "primary" ? "" : variant, size === "small" ? "small" : "", block ? "block" : "", className].filter(Boolean).join(" ");
  return (
    <button type={type} className={cls} disabled={loading || rest.disabled} aria-busy={loading || undefined} {...rest}>
      {loading ? <Spinner /> : Icon ? <Icon size={18} aria-hidden="true" /> : null}
      {children}
    </button>
  );
}

export const Card = ({ title, actions, children, className = "", flush }) => (
  <section className={`card ${flush ? "flush" : ""} ${className}`}>
    {(title || actions) && (
      <div className="row between" style={{ padding: flush ? "1rem 1.25rem 0" : 0, marginBottom: "0.75rem" }}>
        {title && <h2 style={{ margin: 0 }}>{title}</h2>}
        {actions}
      </div>
    )}
    {children}
  </section>
);

export const PageHeader = ({ title, subtitle, actions }) => (
  <div className="page-header">
    <div>
      <h1>{title}</h1>
      {subtitle && <p>{subtitle}</p>}
    </div>
    {actions && <div className="row">{actions}</div>}
  </div>
);

export function StatCard({ label, value, hint, icon: Icon, tone = "" }) {
  return (
    <div className={`card stat ${tone ? `tone-${tone}` : ""}`}>
      {Icon && <div className="stat-icon"><Icon size={22} aria-hidden="true" /></div>}
      <div>
        <div className="stat-value">{value ?? "—"}</div>
        <div className="stat-label">{label}</div>
        {hint && <div className="stat-hint">{hint}</div>}
      </div>
    </div>
  );
}

export function Badge({ value, tone, children }) {
  const meta = STATUS[value] || {};
  return <span className={`badge ${tone ?? meta.tone ?? ""}`}>{children ?? meta.label ?? value}</span>;
}

export const Skeleton = ({ height = 16, width = "100%", style }) => <div className="skeleton" aria-hidden="true" style={{ height, width, ...style }} />;

export function SkeletonBlock({ lines = 4, label = "Loading" }) {
  return (
    <div role="status" aria-label={label} style={{ display: "grid", gap: 10 }}>
      {Array.from({ length: lines }, (_, i) => <Skeleton key={i} width={i === lines - 1 ? "60%" : "100%"} />)}
    </div>
  );
}

export function EmptyState({ icon: Icon = Inbox, title = "Nothing here yet", text, action }) {
  return (
    <div className="empty">
      <Icon size={40} aria-hidden="true" />
      <h3>{title}</h3>
      {text && <p>{text}</p>}
      {action}
    </div>
  );
}

export function ErrorState({ error, onRetry, title = "Could not load this" }) {
  return (
    <div className="error-state" role="alert">
      <AlertCircle size={40} aria-hidden="true" />
      <h3>{title}</h3>
      <p>{error?.message || "Something went wrong."}</p>
      {onRetry && <Button variant="secondary" icon={RefreshCw} onClick={() => onRetry()}>Try again</Button>}
    </div>
  );
}

export const Alert = ({ type = "info", children }) => (
  <div className={`alert ${type}`} role={type === "error" ? "alert" : "status"}>{children}</div>
);

/** Renders loading, error, empty or children for data returned by useApi. */
export function Async({ state, empty, emptyTitle, emptyText, loadingLines = 4, children }) {
  if (state.loading && state.data == null) return <SkeletonBlock lines={loadingLines} />;
  if (state.error && state.data == null) return <ErrorState error={state.error} onRetry={state.reload} />;
  const isEmpty = empty ? empty(state.data) : Array.isArray(state.data) && state.data.length === 0;
  if (isEmpty) return <EmptyState title={emptyTitle} text={emptyText} />;
  return typeof children === "function" ? children(state.data) : children;
}

export function ProgressBar({ value, threshold = 75 }) {
  const v = Math.max(0, Math.min(100, value ?? 0));
  const tone = value == null ? "" : value < threshold ? "low" : "ok";
  return (
    <div className={`progress ${tone}`} role="progressbar" aria-valuenow={Math.round(v)} aria-valuemin={0} aria-valuemax={100} aria-label="Attendance percentage">
      <span style={{ width: `${v}%` }} />
    </div>
  );
}
