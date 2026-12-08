// All wording comes from the backend's translation file via /api/config/public.
// The last copy is kept on the phone so the page still opens with weak signal.
import { api } from "./api.js";
import { DEFAULT_LANG } from "./config.js";

const LANGS = ["en", "cy"];
const LANG_KEY = "ayt-lang";
let config = null;
let lang = null;

// The language to show: the person's own choice, else Welsh if their phone is set to
// Welsh, else DEFAULT_LANG (set in config.js).
export function getLang() {
  if (lang) return lang;
  let saved = null;
  try { saved = localStorage.getItem(LANG_KEY); } catch { /* storage blocked */ }
  if (LANGS.includes(saved)) return saved;
  const phone = (navigator.languages || [navigator.language || ""]).map((l) => String(l).toLowerCase());
  if (phone.some((l) => l === "cy" || l.startsWith("cy-"))) return "cy";
  return LANGS.includes(DEFAULT_LANG) ? DEFAULT_LANG : "en";
}

export function otherLang() { return getLang() === "cy" ? "en" : "cy"; }

export function setLang(next) {
  try { localStorage.setItem(LANG_KEY, next); } catch { /* storage blocked: lasts this visit only */ }
  lang = LANGS.includes(next) ? next : "en";
}

const cacheKey = () => `ayt-config-${lang}`;

async function fetchAndKeep() {
  const fresh = await api(`/api/config/public?lang=${lang}`, { timeoutMs: 15000 });
  try { localStorage.setItem(cacheKey(), JSON.stringify(fresh)); } catch { /* storage full or blocked */ }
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
// `only` fixes the language (the admin area is English only).
export async function loadConfig({ only } = {}) {
  lang = only || getLang();
  document.documentElement.lang = lang;
  let cached = null;
  try { cached = JSON.parse(localStorage.getItem(cacheKey())); } catch { cached = null; }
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
