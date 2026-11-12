import axios from "axios";

export const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;

export const api = axios.create({
  baseURL: API,
  withCredentials: true,
});

// Normalise FastAPI/pydantic validation errors (array of {msg}) into one readable string
api.interceptors.response.use(
  (r) => r,
  (err) => {
    const d = err?.response?.data;
    if (d && Array.isArray(d.detail)) d.detail = d.detail.map((e) => (e?.msg || "").replace(/^Value error, /, "")).filter(Boolean).join(" ");
    // Single-device rule: this session was replaced/ended on the server → send the device back to login with the reason
    const detail = typeof d?.detail === "string" ? d.detail : "";
    const path = window.location.pathname;
    if (err?.response?.status === 401 && path.startsWith("/admin") && !path.startsWith("/admin/login") && /another device|session has ended|Session expired/i.test(detail)) {
      sessionStorage.setItem("logout_reason", detail);
      window.location.assign("/admin/login");
    }
    return Promise.reject(err);
  }
);

export function formatApiError(detail) {
  if (detail == null) return "Something went wrong. Please try again.";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail))
    return detail.map((e) => (e && typeof e.msg === "string" ? e.msg : JSON.stringify(e))).join(" ");
  if (detail && typeof detail.msg === "string") return detail.msg;
  return String(detail);
}

export function formatCurrency(n) {
  if (n == null) return "—";
  if (n >= 10000000) return `₹${(n / 10000000).toFixed(2)} Cr`;
  if (n >= 100000) return `₹${(n / 100000).toFixed(2)} L`;
  return `₹${n.toLocaleString("en-IN")}`;
}
