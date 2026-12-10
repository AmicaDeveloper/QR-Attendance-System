import axios from "axios";
import { api, API_BASE } from "../api/client";

/**
 * Replace the network with in-memory handlers.
 * handlers: { "GET /auth/profile/": (req) => data | { status, data, headers } | throws }
 * Returns { calls } where calls is a list of { method, path, params, body }.
 */
export function mockApi(handlers) {
  const calls = [];
  const adapter = async (config) => {
    const method = (config.method || "get").toUpperCase();
    let url = config.url || "";
    url = url.replace(API_BASE, "").replace(/^https?:\/\/[^/]+/, "").split("?")[0];
    let body = config.data;
    if (typeof body === "string") { try { body = JSON.parse(body); } catch { /* leave as is */ } }
    const call = { method, path: url, params: config.params, body, headers: config.headers };
    calls.push(call);
    const handler = handlers[`${method} ${url}`];
    const respond = (status, data, headers = {}) => ({ data, status, statusText: String(status), headers, config, request: {} });
    if (!handler) return respond(404, { success: false, error: { code: "not_found", message: `No mock for ${method} ${url}`, details: null } });
    const out = typeof handler === "function" ? await handler(call) : handler;
    const res = out && typeof out === "object" && "status" in out && ("data" in out || "error" in out)
      ? respond(out.status, out.error ? { success: false, error: out.error } : out.data, out.headers)
      : respond(200, { success: true, data: out, ...(out && out.__pagination ? { pagination: out.__pagination } : {}) });
    if (res.status >= 400) {
      const err = new axios.AxiosError(`Request failed with status code ${res.status}`, "ERR_BAD_REQUEST", config, {}, res);
      throw err;
    }
    return res;
  };
  api.defaults.adapter = adapter;
  axios.defaults.adapter = adapter;
  return { calls };
}

export const ok = (data, pagination) => ({ status: 200, data: { success: true, data, ...(pagination ? { pagination } : {}) } });
export const fail = (status, code, message, details = null) => ({ status, error: { code, message, details } });

export const USERS = {
  student: { id: "u1", email: "stu@example.test", full_name: "Stella Student", phone: "", is_active: true, roles: [{ role: "STUDENT", department: null }], student_id: "s1", lecturer_id: null },
  lecturer: { id: "u2", email: "lec@example.test", full_name: "Leo Lecturer", phone: "", is_active: true, roles: [{ role: "LECTURER", department: null }], student_id: null, lecturer_id: "l1" },
  both: { id: "u3", email: "both@example.test", full_name: "Bea Both", phone: "", is_active: true, roles: [{ role: "STUDENT", department: null }, { role: "LECTURER", department: null }] },
  admin: { id: "u4", email: "admin@example.test", full_name: "Sam Superadmin", phone: "", is_active: true, roles: [{ role: "SUPER_ADMIN", department: null }] },
  academic: { id: "u5", email: "academic@example.test", full_name: "Alice Academic", phone: "", is_active: true, roles: [{ role: "ACADEMIC_ADMIN", department: "d1" }] },
  audit: { id: "u6", email: "audit@example.test", full_name: "Audrey Auditor", phone: "", is_active: true, roles: [{ role: "AUDIT_REVIEWER", department: null }] },
};
