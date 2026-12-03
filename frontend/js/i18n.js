// All wording comes from the backend's translation file via /api/config/public.
// The last copy is kept on the phone so the page still opens with weak signal.
import { api } from "./api.js";

const CACHE_KEY = "ayt-config-en";
let config = null;

export async function loadConfig() {
  try {
    config = await api("/api/config/public?lang=en", { timeoutMs: 15000 });
    try { localStorage.setItem(CACHE_KEY, JSON.stringify(config)); } catch { /* storage full or blocked */ }
  } catch (e) {
    try { config = JSON.parse(localStorage.getItem(CACHE_KEY)); } catch { config = null; }
    if (!config) throw e;
  }
  return config;
}

export function getConfig() { return config; }

// t("text.send") or t("admin.login"); {name} placeholders are filled from vars.
export function t(path, vars = {}) {
  let value = path.split(".").reduce((o, k) => (o && o[k] !== undefined ? o[k] : undefined), config);
  if (typeof value !== "string") return path;
  for (const [k, v] of Object.entries(vars)) value = value.replaceAll(`{${k}}`, String(v));
  return value;
}

// Fill every element marked data-i18n="text.key" (always as plain text, never HTML).
export function applyText(root = document) {
  root.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  root.querySelectorAll("[data-i18n-attr]").forEach((el) => {
    el.dataset.i18nAttr.split(";").forEach((pair) => {
      const [attr, key] = pair.split(":");
      el.setAttribute(attr.trim(), t(key.trim()));
    });
  });
}
