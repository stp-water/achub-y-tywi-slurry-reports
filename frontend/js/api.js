// Talking to the backend. Errors always come back in the API's single format:
// {"error": {"code", "message", "field"}}.
import { API_BASE } from "./config.js";

export class ApiError extends Error {
  constructor(status, code, message, field) {
    super(message || code);
    this.status = status;
    this.code = code;
    this.field = field;
  }
}

// Thrown when there is no signal or the server cannot be reached.
export class NetworkError extends Error {}

let csrfToken = "";
export function setCsrf(token) { csrfToken = token || ""; }

export async function api(path, { method = "GET", json, form, timeoutMs = 30000, raw = false } = {}) {
  const headers = {};
  let body;
  if (json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
  if (form) body = form;
  if (method !== "GET" && csrfToken) headers["X-CSRF-Token"] = csrfToken;

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let res;
  try {
    res = await fetch(API_BASE + path, { method, headers, body, credentials: "include", signal: controller.signal });
  } catch (e) {
    throw new NetworkError(e.message);
  } finally {
    clearTimeout(timer);
  }
  if (!res.ok) {
    let err = {};
    try { err = (await res.json()).error || {}; } catch { /* not JSON */ }
    if (res.status >= 500 && !err.code) throw new NetworkError("server " + res.status);
    throw new ApiError(res.status, err.code || "SERVER_ERROR", err.message, err.field);
  }
  if (raw) return res;
  if (res.status === 204) return null;
  return res.json();
}
