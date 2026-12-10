import axios from "axios";

export const API_BASE = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");

/** The access token lives only in memory. The refresh token is an HttpOnly cookie the browser sends automatically. */
let accessToken = null;
let onAuthFailure = () => {};
export const tokenStore = { get: () => accessToken, set: (t) => { accessToken = t; } };
export const setAuthFailureHandler = (fn) => { onAuthFailure = fn || (() => {}); };

export class ApiError extends Error {
  constructor({ status = 0, code = "error", message = "Something went wrong.", details = null }) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export const api = axios.create({ baseURL: API_BASE, withCredentials: true, timeout: 30000 });

api.interceptors.request.use((config) => {
  const token = tokenStore.get();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

let refreshPromise = null;
/** One refresh at a time: concurrent 401s wait for the same request. */
export function refreshAccessToken() {
  if (!refreshPromise) {
    refreshPromise = axios
      .post(`${API_BASE}/auth/refresh/`, null, { withCredentials: true, timeout: 30000 })
      .then((res) => {
        const token = res.data?.data?.access;
        if (!token) throw new Error("No access token in refresh response");
        accessToken = token;
        return token;
      })
      .finally(() => { refreshPromise = null; });
  }
  return refreshPromise;
}

async function blobToJson(blob) {
  try { return JSON.parse(await blob.text()); } catch { return null; }
}

export async function toApiError(error) {
  if (error instanceof ApiError) return error;
  const res = error.response;
  if (!res) {
    if (error.code === "ECONNABORTED") return new ApiError({ code: "timeout", message: "The server took too long to respond. Please try again." });
    return new ApiError({ code: "network", message: "Cannot reach the server. Check your connection and try again." });
  }
  let body = res.data;
  if (typeof Blob !== "undefined" && body instanceof Blob) body = await blobToJson(body);
  const err = body?.error;
  let message = err?.message;
  if (res.status === 429) message = "Too many requests. Please wait a moment and try again.";
  if (!message) message = res.status >= 500 ? "The server had a problem. Please try again shortly." : "The request could not be completed.";
  return new ApiError({ status: res.status, code: err?.code || (res.status === 429 ? "throttled" : "error"), message, details: err?.details ?? null });
}

const isAuthEndpoint = (url = "") => /\/auth\/(login|refresh|password-reset|logout)\//.test(url);

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && original && !original._retried && !isAuthEndpoint(original.url)) {
      original._retried = true;
      try {
        await refreshAccessToken();
      } catch {
        // The refresh cookie is missing, expired or revoked: the session is over.
        tokenStore.set(null);
        onAuthFailure();
        throw new ApiError({ status: 401, code: "session_expired", message: "Your session has expired. Please sign in again." });
      }
      original.headers = { ...(original.headers || {}), Authorization: `Bearer ${tokenStore.get()}` };
      return api(original); // any error from the retry is normalised by this same interceptor
    }
    throw await toApiError(error);
  },
);

/** Unwraps the {success, data, pagination} envelope. */
const unwrap = (res) => ({ data: res.data?.data ?? res.data, pagination: res.data?.pagination ?? null });

export const apiGet = (url, params) => api.get(url, { params }).then(unwrap);
export const apiPost = (url, body, config) => api.post(url, body, config).then(unwrap);
export const apiPatch = (url, body) => api.patch(url, body).then(unwrap);
export const apiDelete = (url) => api.delete(url).then(unwrap);
export const apiUpload = (url, formData) => api.post(url, formData, { headers: { "Content-Type": "multipart/form-data" } }).then(unwrap);

/** Fetch a file (PDF/Excel) with the auth header and hand it to the browser as a download. */
export async function apiDownload(url, params, fallbackName = "download") {
  const res = await api.get(url, { params, responseType: "blob" });
  const disposition = res.headers?.["content-disposition"] || "";
  const match = /filename="?([^";]+)"?/i.exec(disposition);
  const name = match ? match[1] : fallbackName;
  const href = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = href;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
  return name;
}
