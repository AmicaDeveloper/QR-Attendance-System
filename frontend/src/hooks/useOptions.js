import { apiGet } from "../api/client";
import { useApi } from "./useApi";

/** Load <select> options from a list endpoint. Returns [options, state]. */
export function useOptions(url, map, params = { page_size: 200 }) {
  const state = useApi(() => apiGet(url, params).then((r) => ({ data: r.data.map(map), pagination: null })), [url, JSON.stringify(params)], { enabled: Boolean(url) });
  return [state.data || [], state];
}

export const opt = {
  department: (d) => ({ value: d.id, label: `${d.code} — ${d.name}` }),
  programme: (p) => ({ value: p.id, label: `${p.code} — ${p.name}` }),
  course: (c) => ({ value: c.id, label: `${c.code} — ${c.title}` }),
  semester: (s) => ({ value: s.id, label: `${s.academic_year_label} · semester ${s.number}` }),
  year: (y) => ({ value: y.id, label: y.label }),
};
