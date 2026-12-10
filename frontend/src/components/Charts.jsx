import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card } from "./ui";

export const PALETTE = ["#2f6fdc", "#15803d", "#b45309", "#b91c1c", "#6d28d9", "#14284b", "#6b7488"];
const STATUS_COLORS = { present: "#15803d", late: "#b45309", manual_entry: "#2f6fdc", excused: "#6d28d9", absent: "#b91c1c", pending_review: "#6b7488" };

function ChartShell({ title, description, empty, children, height = 280 }) {
  return (
    <Card title={title}>
      {empty ? <div className="chart-empty">No data for this selection</div> : (
        <div className="chart" style={{ height }} role="img" aria-label={`${title}. ${description || ""}`}>
          <ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}

export function BarsChart({ title, data, xKey, series, stacked, unit = "", description, height }) {
  return (
    <ChartShell title={title} description={description} empty={!data?.length} height={height}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e1e5ee" />
        <XAxis dataKey={xKey} tick={{ fontSize: 12 }} interval="preserveStartEnd" />
        <YAxis tick={{ fontSize: 12 }} unit={unit} allowDecimals={false} />
        <Tooltip />
        {series.length > 1 && <Legend />}
        {series.map((s, i) => <Bar key={s.key} dataKey={s.key} name={s.name || s.key} stackId={stacked ? "a" : undefined} fill={s.color || PALETTE[i % PALETTE.length]} radius={stacked ? 0 : [4, 4, 0, 0]} />)}
      </BarChart>
    </ChartShell>
  );
}

export function LinesChart({ title, data, xKey, series, unit = "", description, domain, height }) {
  return (
    <ChartShell title={title} description={description} empty={!data?.length} height={height}>
      <LineChart data={data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e1e5ee" />
        <XAxis dataKey={xKey} tick={{ fontSize: 12 }} interval="preserveStartEnd" />
        <YAxis tick={{ fontSize: 12 }} unit={unit} domain={domain} />
        <Tooltip />
        {series.length > 1 && <Legend />}
        {series.map((s, i) => <Line key={s.key} type="monotone" dataKey={s.key} name={s.name || s.key} stroke={s.color || PALETTE[i % PALETTE.length]} strokeWidth={2} dot={{ r: 3 }} connectNulls />)}
      </LineChart>
    </ChartShell>
  );
}

/** Attendance status distribution from the API's `distribution` list ([{status,label,count}]). */
export function DistributionChart({ title = "Attendance distribution", distribution }) {
  const data = (distribution || []).filter((d) => d.count > 0);
  return (
    <ChartShell title={title} description={data.map((d) => `${d.label}: ${d.count}`).join(", ")} empty={!data.length}>
      <PieChart>
        <Pie data={data} dataKey="count" nameKey="label" innerRadius="48%" outerRadius="80%" paddingAngle={2}>
          {data.map((d) => <Cell key={d.status} fill={STATUS_COLORS[d.status] || "#6b7488"} />)}
        </Pie>
        <Tooltip />
        <Legend />
      </PieChart>
    </ChartShell>
  );
}
