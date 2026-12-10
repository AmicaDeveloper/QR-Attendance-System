import { useState } from "react";
import { FileUp } from "lucide-react";
import { apiUpload } from "../api/client";
import { Alert, Button } from "./ui";
import { Modal } from "./Modal";
import { FilterSelect } from "./Fields";
import { DataTable } from "./DataTable";
import { useToast } from "../context/ToastContext";
import { errorMessage } from "../utils/format";

/** Bulk import from a CSV file with a dry-run check, row-level errors and an all-or-nothing default. */
export default function CsvImportModal({ title, endpoint, columns, example, selects = [], onClose, onDone }) {
  const toast = useToast();
  const [file, setFile] = useState(null);
  const [skipInvalid, setSkipInvalid] = useState(false);
  const [extra, setExtra] = useState({});
  const missing = selects.some((x) => x.required && !extra[x.name]);
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);

  const run = async (dry) => {
    setBusy(true); setError(null);
    const form = new FormData();
    form.append("file", file);
    form.append("dry_run", dry ? "true" : "false");
    form.append("skip_invalid", skipInvalid ? "true" : "false");
    Object.entries(extra).forEach(([k, v]) => v && form.append(k, v));
    try {
      const { data } = await apiUpload(endpoint, form);
      setReport(data);
      if (!dry) { toast.success(`Imported ${data.valid_rows} of ${data.total_rows} rows.`); onDone(); }
    } catch (e) {
      if (e.code === "import_failed" && e.details) setReport({ ...e.details, failed: true }); else setError(e);
    } finally { setBusy(false); }
  };
  const errors = (report?.errors || []).map((e, i) => ({ id: i, ...e }));
  return (
    <Modal title={title} onClose={onClose} wide>
      <p className="muted">CSV with a header row and these columns: <strong>{columns}</strong>. {example && <>Example: <code>{example}</code>. </>}The file is read once and not stored. Check it first: nothing is saved until you press Import.</p>
      {error && <Alert type="error">{errorMessage(error)}</Alert>}
      {selects.map((x) => <FilterSelect key={x.name} label={x.label} value={extra[x.name]} onChange={(v) => { setExtra((e) => ({ ...e, [x.name]: v })); setReport(null); }} options={x.options} placeholder={x.placeholder || "Choose…"} />)}
      <div className="field">
        <label htmlFor="csv-file">CSV file</label>
        <input id="csv-file" className="input" type="file" accept=".csv,text/csv" onChange={(e) => { setFile(e.target.files?.[0] || null); setReport(null); }} />
      </div>
      <div className="checkbox"><input id="skip-invalid" type="checkbox" checked={skipInvalid} onChange={(e) => setSkipInvalid(e.target.checked)} /><label htmlFor="skip-invalid">Import the valid rows even if some rows have errors</label></div>
      {report && (
        <div className="stack" aria-live="polite">
          <Alert type={report.invalid_rows ? "warn" : "success"}>
            {report.dry_run ? "Check complete. " : report.failed ? "Nothing was imported. " : "Done. "}{report.valid_rows} of {report.total_rows} rows are valid{report.invalid_rows ? `; ${report.invalid_rows} have errors` : ""}.
          </Alert>
          {errors.length > 0 && <DataTable caption="Rows with errors" rows={errors} columns={[{ key: "row", header: "Row" }, { key: "message", header: "Problem" }]} />}
          {report.errors_truncated && <p className="muted">Only the first 200 errors are shown.</p>}
        </div>
      )}
      <div className="form-actions">
        <Button variant="secondary" onClick={onClose}>Close</Button>
        <Button variant="secondary" disabled={!file || missing || busy} loading={busy} onClick={() => run(true)}>Check file</Button>
        <Button icon={FileUp} disabled={!file || missing || busy} onClick={() => run(false)}>Import</Button>
      </div>
    </Modal>
  );
}
