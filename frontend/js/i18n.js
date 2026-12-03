// All wording comes from the backend's translation file via /api/config/public.
// The last copy is kept on the phone so the page still opens with weak signal.
import { api } from "./api.js";

const CACHE_KEY = "ayt-config-en";
let config = null;

async function fetchAndKeep() {
  const fresh = await api("/api/config/public?lang=en", { timeoutMs: 15000 });
  try { localStorage.setItem(CACHE_KEY, JSON.stringify(fresh)); } catch { /* storage full or blocked */ }
  return fresh;
}

const lookup = (cfg, path) => path.split(".").reduce((o, k) => (o && o[k] !== undefined ? o[k] : undefined), cfg);

// An older saved copy may lack wording added in an update; then wait for a fresh one.
function coversPage(cfg) {
  const keys = [...document.querySelectorAll("[data-i18n]")].map((el) => el.dataset.i18n);
  document.querySelectorAll("[data-i18n-attr]").forEach((el) =>
    el.dataset.i18nAttr.split(";").forEach((pair) => keys.push(pair.split(":")[1].trim())));
  return keys.every((k) => typeof lookup(cfg, k) === "string");
}

// If the phone already has a copy, use it at once (no waiting on weak signal) and
// quietly fetch a fresh copy for next time. First visit: wait for the server.
export async function loadConfig() {
  let cached = null;
  try { cached = JSON.parse(localStorage.getItem(CACHE_KEY)); } catch { cached = null; }
  if (cached && cached.text && cached.signs && coversPage(cached)) {
    config = cached;
    fetchAndKeep().catch(() => { /* keep using the saved copy */ });
    return config;
  }
  config = await fetchAndKeep();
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
