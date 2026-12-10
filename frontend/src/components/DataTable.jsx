import { ChevronLeft, ChevronRight } from "lucide-react";
import { useMediaQuery } from "../hooks/useMediaQuery";
import { Button, EmptyState, ErrorState, SkeletonBlock } from "./ui";

export function Pagination({ pagination, onPage }) {
  if (!pagination) return null;
  const { count, page, page_size: size } = pagination;
  const pages = Math.max(1, Math.ceil(count / size));
  return (
    <nav className="pagination" aria-label="Pagination">
      <span className="muted">{count === 0 ? "No results" : `${(page - 1) * size + 1}–${Math.min(page * size, count)} of ${count}`}</span>
      <div className="row">
        <Button variant="secondary" size="small" icon={ChevronLeft} disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Previous page">Prev</Button>
        <span aria-live="polite">Page {page} of {pages}</span>
        <Button variant="secondary" size="small" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-label="Next page">Next<ChevronRight size={18} aria-hidden="true" /></Button>
      </div>
    </nav>
  );
}

/**
 * Responsive table: a real <table> on wide screens, labelled cards on phones.
 * columns: [{ key, header, render?(row), className? }]
 */
export function DataTable({ columns, rows, loading, error, onRetry, caption, rowKey = (r) => r.id, emptyTitle = "No records found", emptyText, pagination, onPage, actions }) {
  const wide = useMediaQuery("(min-width: 760px)");
  const allColumns = actions ? [...columns, { key: "_actions", header: "Actions", render: actions, className: "text-right" }] : columns;
  if (loading && !rows?.length) return <div style={{ padding: "1rem 1.25rem" }}><SkeletonBlock lines={5} label="Loading table" /></div>;
  if (error && !rows?.length) return <ErrorState error={error} onRetry={onRetry} />;
  if (!rows?.length) return <EmptyState title={emptyTitle} text={emptyText} />;
  const cell = (c, r) => (c.render ? c.render(r) : r[c.key] ?? "—");
  return (
    <div aria-busy={loading || undefined}>
      {wide ? (
        <div className="table-wrap">
          <table className="data">
            {caption && <caption className="sr-only">{caption}</caption>}
            <thead><tr>{allColumns.map((c) => <th key={c.key} scope="col" className={c.className}>{c.header}</th>)}</tr></thead>
            <tbody>{rows.map((r) => <tr key={rowKey(r)}>{allColumns.map((c) => <td key={c.key} className={c.className}>{cell(c, r)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      ) : (
        <div className="card-list" role="list" aria-label={caption}>
          {rows.map((r) => (
            <div className="item" role="listitem" key={rowKey(r)}>
              <dl>{allColumns.map((c) => <div key={c.key} style={{ display: "contents" }}><dt>{c.header}</dt><dd>{cell(c, r)}</dd></div>)}</dl>
            </div>
          ))}
        </div>
      )}
      <Pagination pagination={pagination} onPage={onPage} />
    </div>
  );
}
