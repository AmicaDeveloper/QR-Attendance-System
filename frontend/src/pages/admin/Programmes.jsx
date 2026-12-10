import { Badge } from "../../components/ui";
import ResourceManager from "../../components/ResourceManager";
import { opt } from "../../hooks/useOptions";

const LEVELS = [["CERTIFICATE", "Certificate"], ["DIPLOMA", "Diploma"], ["BACHELOR", "Bachelor's"], ["PG_DIPLOMA", "Postgraduate Diploma"], ["MASTERS", "Master's"], ["DOCTORATE", "Doctorate"]].map(([value, label]) => ({ value, label }));

export default function Programmes() {
  return (
    <ResourceManager title="Programmes" subtitle="Degree and diploma programmes by department." endpoint="/programmes/" entity="programme" ordering="name"
      filters={[
        { name: "search", type: "search", label: "Search", placeholder: "Name or code" },
        { name: "department", label: "Department", optionsFrom: { url: "/departments/", map: opt.department } },
        { name: "qualification_level", label: "Level", options: LEVELS },
        { name: "is_active", label: "Status", options: [{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }] },
      ]}
      columns={[
        { key: "code", header: "Code", render: (p) => <strong>{p.code}</strong> }, { key: "name", header: "Name" }, { key: "department_code", header: "Department" },
        { key: "duration_years", header: "Years" }, { key: "qualification_level", header: "Level", render: (p) => LEVELS.find((l) => l.value === p.qualification_level)?.label },
        { key: "is_active", header: "Status", render: (p) => <Badge value={p.is_active ? "ACTIVE" : "EXPIRED"}>{p.is_active ? "Active" : "Inactive"}</Badge> },
      ]}
      fields={[
        { name: "name", label: "Name", required: true }, { name: "code", label: "Code", required: true },
        { name: "department", label: "Department", type: "select", required: true, optionsFrom: { url: "/departments/", map: opt.department } },
        { name: "duration_years", label: "Duration (years)", type: "number", required: true, default: 3, inputProps: { min: 1, max: 8 } },
        { name: "qualification_level", label: "Qualification level", type: "select", required: true, options: LEVELS, default: "BACHELOR" },
        { name: "is_active", label: "Active", type: "checkbox", editOnly: true },
      ]} />
  );
}
