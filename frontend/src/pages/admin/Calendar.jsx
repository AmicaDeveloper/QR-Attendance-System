import { useState } from "react";
import { Power } from "lucide-react";
import { apiPost } from "../../api/client";
import { Badge, Button, PageHeader } from "../../components/ui";
import ResourceManager, { ConfirmDialog, useConfirmedAction } from "../../components/ResourceManager";
import { opt } from "../../hooks/useOptions";
import { formatDate } from "../../utils/format";

function useToggle(base, onDone) {
  return useConfirmedAction({ run: (r) => apiPost(`${base}${r.id}/${r.is_active ? "deactivate" : "activate"}/`), success: (r) => (r.is_active ? "Deactivated." : "Activated."), onDone });
}
const StatusBadge = ({ r }) => <Badge value={r.is_active ? "ACTIVE" : "EXPIRED"}>{r.is_active ? "Active (current)" : "Inactive"}</Badge>;

function Years() {
  const [version, setVersion] = useState(0);
  const toggle = useToggle("/academic-years/", () => setVersion((v) => v + 1));
  return (
    <>
      <ResourceManager embedded key={version} title="Academic years" subtitle="One academic year is current at a time." endpoint="/academic-years/" entity="academic year" ordering="-start_date"
        columns={[{ key: "label", header: "Year", render: (y) => <strong>{y.label}</strong> }, { key: "dates", header: "Dates", render: (y) => `${formatDate(y.start_date)} – ${formatDate(y.end_date)}` }, { key: "is_active", header: "Status", render: (y) => <StatusBadge r={y} /> }]}
        fields={[{ name: "label", label: "Label", required: true, hint: "Consecutive years, e.g. 2026/2027." }, { name: "start_date", label: "Starts", type: "date", required: true }, { name: "end_date", label: "Ends", type: "date", required: true }]}
        rowActions={(y) => <Button variant="secondary" size="small" icon={Power} onClick={() => toggle.ask(y)} aria-label={`${y.is_active ? "Deactivate" : "Make current"} ${y.label}`}>{y.is_active ? "Deactivate" : "Make current"}</Button>} />
      {toggle.target && <ConfirmDialog title={toggle.target.is_active ? "Deactivate this academic year?" : "Make this the current academic year?"} loading={toggle.busy} onConfirm={toggle.confirm} onClose={toggle.cancel}
        confirmLabel={toggle.target.is_active ? "Deactivate" : "Make current"} message={toggle.target.is_active ? "Its semesters will be deactivated too." : "Any other current academic year and semester will be deactivated."} />}
    </>
  );
}

function Semesters() {
  const [version, setVersion] = useState(0);
  const toggle = useToggle("/semesters/", () => setVersion((v) => v + 1));
  return (
    <>
      <ResourceManager embedded key={version} title="Semesters" subtitle="Semester dates must sit inside their academic year." endpoint="/semesters/" entity="semester" ordering="-start_date"
        columns={[{ key: "academic_year_label", header: "Academic year" }, { key: "number", header: "Semester", render: (s) => <strong>{s.number}</strong> }, { key: "dates", header: "Dates", render: (s) => `${formatDate(s.start_date)} – ${formatDate(s.end_date)}` },
          { key: "reg", header: "Registration", render: (s) => (s.registration_start ? `${formatDate(s.registration_start)} – ${formatDate(s.registration_end)}` : "—") }, { key: "is_active", header: "Status", render: (s) => <StatusBadge r={s} /> }]}
        fields={[
          { name: "academic_year", label: "Academic year", type: "select", required: true, createOnly: true, optionsFrom: { url: "/academic-years/", map: opt.year } },
          { name: "number", label: "Semester number", type: "number", required: true, default: 1, inputProps: { min: 1, max: 4 } },
          { name: "start_date", label: "Starts", type: "date", required: true }, { name: "end_date", label: "Ends", type: "date", required: true },
          { name: "registration_start", label: "Registration opens", type: "date" }, { name: "registration_end", label: "Registration closes", type: "date" },
        ]}
        rowActions={(s) => <Button variant="secondary" size="small" icon={Power} onClick={() => toggle.ask(s)} aria-label={`${s.is_active ? "Deactivate" : "Make current"} semester ${s.number} of ${s.academic_year_label}`}>{s.is_active ? "Deactivate" : "Make current"}</Button>} />
      {toggle.target && <ConfirmDialog title={toggle.target.is_active ? "Deactivate this semester?" : "Make this the current semester?"} loading={toggle.busy} onConfirm={toggle.confirm} onClose={toggle.cancel}
        confirmLabel={toggle.target.is_active ? "Deactivate" : "Make current"} message={toggle.target.is_active ? "No semester will be current until you choose one." : "Its academic year must already be current. Any other current semester will be deactivated."} />}
    </>
  );
}

export default function Calendar() {
  const [tab, setTab] = useState("years");
  return (
    <>
      <PageHeader title="Academic calendar" subtitle="Academic years and semesters." />
      <div className="tabs" role="tablist" aria-label="Calendar sections">
        {[["years", "Academic years"], ["semesters", "Semesters"]].map(([k, l]) => <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>{l}</button>)}
      </div>
      {tab === "years" ? <Years /> : <Semesters />}
    </>
  );
}
