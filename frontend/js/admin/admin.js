// Admin area: login, report list, one report, summary, settings.
// Everything from the server is shown with textContent (never as HTML).
import { api, ApiError, setCsrf } from "../api.js";
import { loadConfig, getConfig, t, applyText } from "../i18n.js";
import { createMap, addPin } from "../map.js";

const view = document.getElementById("view");
const SIGN_CODES = () => [...getConfig().signs.A, ...getConfig().signs.B];
let me = null;
const listState = { from: "", to: "", sign: "", status: "", page: 1 };

// ---------- tiny element helper ----------
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "text") el.textContent = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c !== null && c !== undefined && c !== false) el.append(c instanceof Node ? c : String(c));
  return el;
}
const A = (key, vars) => t(`admin.${key}`, vars);

function message(text, kind = "ok") {
  const m = document.getElementById("msg");
  m.className = `notice ${kind}`;
  m.textContent = text;
  m.hidden = !text;
}

function fmt(iso) {
  if (!iso) return "";
  return new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

async function guarded(fn) {
  try {
    message("");
    return await fn();
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) { me = null; showLogin(A("session_expired")); return; }
    message(e instanceof ApiError ? e.message : A("load_failed"), "error");
    throw e;
  }
}

// ---------- start / routing ----------
async function start() {
  try { await loadConfig({ only: "en" }); } catch { document.getElementById("boot").textContent = "Could not reach the server."; return; }
  applyText();
  document.getElementById("boot").hidden = true;
  document.getElementById("logout").addEventListener("click", logout);
  window.addEventListener("hashchange", route);
  try {
    me = await api("/api/admin/me");
    setCsrf(me.csrf_token);
    route();
  } catch {
    showLogin();
  }
}

function route() {
  if (!me) return showLogin();
  document.getElementById("nav").hidden = false;
  document.getElementById("who").textContent = me.username;
  const [name, arg] = (location.hash.slice(1) || "reports").split("/");
  document.querySelectorAll("[data-route]").forEach((a) => {
    if (a.dataset.route === name || (name === "report" && a.dataset.route === "reports")) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  message("");
  if (name === "report" && arg) return showReport(decodeURIComponent(arg));
  if (name === "summary") return showSummary();
  if (name === "settings") return showSettings();
  return showReports();
}

// ---------- login ----------
function showLogin(note) {
  document.getElementById("nav").hidden = true;
  const user = h("input", { id: "u", class: "input", autocomplete: "username", required: true });
  const pass = h("input", { id: "p", class: "input", type: "password", autocomplete: "current-password", required: true });
  const err = h("p", { class: "notice error", role: "alert", hidden: !note }, note || "");
  const form = h("form", { class: "block login-box", novalidate: true },
    h("h1", { text: A("login_title") }), err,
    h("label", { for: "u", text: A("username") }), user,
    h("label", { for: "p", text: A("password") }), pass,
    h("p", {}, h("button", { class: "btn primary big", type: "submit", text: A("login") })));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      me = await api("/api/admin/login", { method: "POST", json: { username: user.value.trim(), password: pass.value } });
      setCsrf(me.csrf_token);
      route();
    } catch (ex) {
      err.textContent = ex instanceof ApiError ? ex.message : A("load_failed");
      err.hidden = false;
      pass.value = "";
      pass.focus();
    }
  });
  view.replaceChildren(form);
  user.focus();
}

async function logout() {
  try { await api("/api/admin/logout", { method: "POST" }); } catch { /* already logged out */ }
  me = null;
  setCsrf("");
  location.hash = "";
  showLogin();
}

// ---------- reports list ----------
function query(extra = {}) {
  const p = new URLSearchParams();
  const s = { ...listState, ...extra };
  if (s.from) p.set("from", s.from);
  if (s.to) p.set("to", s.to);
  if (s.sign) p.set("sign", s.sign);
  if (s.status) p.set("status", s.status);
  if (s.page) p.set("page", s.page);
  return p.toString();
}

function statusOptions(selected, withAny = true) {
  const opts = withAny ? [["", A("any")]] : [];
  opts.push(["new", A("status_new")], ["reviewed", A("status_reviewed")], ["ignored", A("status_ignored")]);
  return opts.map(([v, label]) => h("option", { value: v, selected: v === selected }, label));
}

function filterBar(onApply, { withSign = true } = {}) {
  const from = h("input", { type: "date", class: "input", id: "f-from", value: listState.from });
  const to = h("input", { type: "date", class: "input", id: "f-to", value: listState.to });
  const sign = h("select", { class: "input", id: "f-sign" }, h("option", { value: "" }, A("any")),
    SIGN_CODES().map((s) => h("option", { value: s.code, selected: s.code === listState.sign }, `${s.code} ${s.label}`)));
  const status = h("select", { class: "input", id: "f-status" }, statusOptions(listState.status));
  const form = h("form", { class: "filters" },
    h("label", { for: "f-from" }, A("from"), from),
    h("label", { for: "f-to" }, A("to"), to),
    withSign ? h("label", { for: "f-sign" }, A("sign"), sign) : null,
    h("label", { for: "f-status" }, A("status"), status),
    h("button", { class: "btn primary", type: "submit", text: A("apply") }));
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    Object.assign(listState, { from: from.value, to: to.value, sign: withSign ? sign.value : listState.sign, status: status.value, page: 1 });
    onApply();
  });
  return form;
}

async function download(path, fallbackName) {
  await guarded(async () => {
    const res = await api(path, { raw: true });
    const blob = await res.blob();
    const cd = res.headers.get("Content-Disposition") || "";
    const name = (cd.match(/filename="([^"]+)"/) || [])[1] || fallbackName;
    const a = h("a", { href: URL.createObjectURL(blob), download: name });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  });
}

async function showReports() {
  const q = query();
  const exportQ = query({ page: "" });
  const data = await guarded(() => api(`/api/admin/reports?${q}&page_size=25`));
  if (!data) return;
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));
  const rows = data.items.map((r) => {
    const flags = [];
    if (r.closed_period_may_apply) flags.push(h("span", { class: "flag", text: A("flag_closed") }));
    if (r.merge_group_id) flags.push(h("span", { class: "flag", text: A("flag_group") }));
    const open = () => { location.hash = `report/${encodeURIComponent(r.id)}`; };
    return h("tr", { class: "clickable", onclick: open },
      h("td", { class: "nowrap" }, fmt(r.event_time)),
      h("td", {}, h("a", { href: `#report/${encodeURIComponent(r.id)}`, text: r.reference })),
      h("td", {}, r.signs.join(" ")),
      h("td", {}, r.operational_catchment || ""),
      h("td", {}, flags),
      h("td", {}, h("span", { class: `pill ${r.status}`, text: A(`status_${r.status}`) })));
  });
  const table = data.items.length
    ? h("div", { class: "scroll" }, h("table", {},
        h("thead", {}, h("tr", {}, ["col_seen", "col_ref", "col_signs", "col_place", "col_flags", "col_status"].map((k) => h("th", { scope: "col", text: A(k) })))),
        h("tbody", {}, rows)))
    : h("p", { class: "hint", text: A("no_reports") });
  const pager = h("div", { class: "toolbar" },
    h("button", { class: "btn small secondary", disabled: listState.page <= 1, onclick: () => { listState.page--; showReports(); }, text: A("prev") }),
    h("span", { class: "hint", text: A("page_of", { page: listState.page, pages, total: data.total }) }),
    h("button", { class: "btn small secondary", disabled: listState.page >= pages, onclick: () => { listState.page++; showReports(); }, text: A("next") }));
  view.replaceChildren(
    h("h1", { text: A("nav_reports") }),
    h("section", { class: "block" }, filterBar(showReports),
      h("div", { class: "toolbar" },
        h("button", { class: "btn small secondary", onclick: () => download(`/api/admin/export.csv?${exportQ}`, "reports.csv"), text: A("export_csv") }),
        h("button", { class: "btn small secondary", onclick: () => download(`/api/admin/export.geojson?${exportQ}`, "reports.geojson"), text: A("export_geojson") }))),
    h("section", { class: "block" }, table, pager));
}

// ---------- one report ----------
function row(label, value) {
  return [h("dt", { text: label }), h("dd", {}, value === null || value === undefined || value === "" ? A("none") : value)];
}

async function photoImg(p, i) {
  const img = h("img", { alt: `${A("photos")} ${i + 1}`, width: p.width, height: p.height });
  try {
    const res = await api(p.url, { raw: true });
    img.src = URL.createObjectURL(await res.blob());
  } catch { img.alt += ` (${A("not_available")})`; }
  return h("a", { href: "#", onclick: (e) => { e.preventDefault(); if (img.src) window.open(img.src, "_blank", "noopener"); } }, img);
}

async function showReport(id) {
  const r = await guarded(() => api(`/api/admin/reports/${encodeURIComponent(id)}`));
  if (!r) return;
  const status = h("select", { class: "input", id: "status-select" }, statusOptions(r.status, false));
  status.addEventListener("change", async () => {
    await guarded(() => api(`/api/admin/reports/${encodeURIComponent(id)}`, { method: "PATCH", json: { status: status.value } }));
    message(A("saved"));
  });
  const cp = (r.flags && r.flags.closed_period) || {};
  const flagBox = cp.may_apply ? h("div", { class: "flag-box" }, h("strong", { text: cp.text }),
    h("ul", {}, cp.matches.map((m) => h("li", { text: `${t(`flags.land.${m.land}`)}, ${t(`flags.soil.${m.soil}`)} (${m.from} – ${m.to})` })))) : null;
  const w = r.weather, rl = r.river_level, pl = r.place;
  const na = A("not_available");
  const weatherText = w.status === "ok" ? `${w.rainfall_mm} mm / ${w.window_hours} h · ${w.gauge_name} (${w.distance_km} km) · NRW (unverified)` : na;
  const riverText = rl.status === "ok" ? `${rl.level_m} m, ${rl.trend} · ${rl.station_name} (${rl.distance_km} km) · NRW (unverified)` : na;
  const loc = `${r.location.lat.toFixed(5)}, ${r.location.lng.toFixed(5)} (${r.location.source}${r.location.accuracy_m ? `, ±${Math.round(r.location.accuracy_m)} m` : ""})`;
  const group = r.merge_group ? r.merge_group.report_ids.filter((x) => x !== r.id).map((x) => h("a", { href: `#report/${encodeURIComponent(x)}`, text: x.slice(0, 8) + "…" })) : null;

  const mapEl = h("div", { class: "map", role: "region", "aria-label": `${A("location")}: ${loc}` });
  const photos = h("div", { class: "photos" });
  view.replaceChildren(
    h("p", {}, h("a", { href: "#reports", text: `← ${A("back")}` })),
    h("h1", { text: r.reference }),
    h("div", { class: "inline-form" }, h("label", { for: "status-select" }, A("status"), status)),
    h("div", { class: "detail-grid" },
      h("section", { class: "block" }, flagBox,
        h("dl", { class: "kv" },
          row(A("seen"), fmt(r.event_time)),
          row(A("received"), fmt(r.received_at)),
          row(A("location"), loc),
          r.site_location ? row(A("site_pin"), `${r.site_location.lat.toFixed(5)}, ${r.site_location.lng.toFixed(5)}`) : [],
          row(A("grid_ref"), pl.grid_ref),
          row(A("watercourse"), pl.watercourse.name ? `${pl.watercourse.name} (${Math.round(pl.watercourse.distance_m)} m)` : null),
          row(A("catchment"), pl.catchment.operational_catchment),
          row(A("water_body"), pl.catchment.water_body_name ? `${pl.catchment.water_body_name} (${pl.catchment.water_body_id})` : null),
          row(A("col_signs"), r.signs.length ? h("ul", {}, r.signs.map((s) => h("li", { text: `${s.code} ${s.label}` }))) : null),
          row(A("still"), r.still_happening ? t(`text.still_${r.still_happening}`) : null),
          row(A("rainfall"), weatherText),
          row(A("river_level"), riverText),
          row(A("comments"), r.comments),
          group ? row(A("group"), group) : [],
          row(A("email"), r.email_status))),
      h("section", { class: "block" }, mapEl, h("h2", { text: A("photos") }), photos)));

  const map = createMap(mapEl);
  addPin(map, [r.location.lat, r.location.lng], "main", { draggable: false, title: A("location") });
  if (r.site_location) addPin(map, [r.site_location.lat, r.site_location.lng], "site", { draggable: false, title: A("site_pin") });
  map.setView([r.location.lat, r.location.lng], 14);
  photos.replaceChildren(...(r.photos.length ? await Promise.all(r.photos.map(photoImg)) : [h("p", { class: "hint", text: A("none") })]));
}

// ---------- summary ----------
async function showSummary() {
  const p = new URLSearchParams();
  if (listState.from) p.set("from", listState.from);
  if (listState.to) p.set("to", listState.to);
  if (listState.status) p.set("status", listState.status);
  const s = await guarded(() => api(`/api/admin/summary?${p}`));
  if (!s) return;
  const max = Math.max(1, ...s.by_sign.map((x) => x.reports));
  const bars = s.by_sign.map((x) => h("div", { class: "bar-row" },
    h("span", { text: `${x.code} ${x.label}` }),
    h("div", { class: "bar", style: null, "data-w": x.reports / max }),
    h("span", { text: String(x.reports) })));
  const table = (heads, rows) => h("div", { class: "scroll" }, h("table", {},
    h("thead", {}, h("tr", {}, heads.map((x) => h("th", { scope: "col", text: x })))),
    h("tbody", {}, rows.map((r) => h("tr", {}, r.map((c) => h("td", { text: String(c) })))))));
  const still = s.by_still_happening;
  view.replaceChildren(
    h("h1", { text: A("summary_title") }),
    h("section", { class: "block" }, filterBar(showSummary, { withSign: false }),
      h("p", { class: "hint", text: A("ignored_note") }),
      h("div", { class: "toolbar" }, h("button", { class: "btn small secondary", onclick: () => download(`/api/admin/summary.csv?${p}`, "summary.csv"), text: A("download_csv") }))),
    h("section", { class: "block" },
      h("div", { class: "stats" },
        h("div", {}, h("strong", { text: String(s.total_reports) }), `${A("total_reports")} · ${s.total_events} ${A("total_events")}`),
        h("div", {}, h("strong", { text: String(s.closed_period_may_apply) }), A("closed_count")),
        h("div", {}, h("strong", { text: `${still.yes} / ${still.no} / ${still.not_sure} / ${still.not_answered}` }),
          `${A("still_counts")}: ${t("text.still_yes")} / ${t("text.still_no")} / ${t("text.still_not_sure")} / ${A("none")}`)),
      h("h2", { text: A("by_sign") }), bars.length ? bars : h("p", { class: "hint", text: A("none") }),
      h("h2", { text: A("by_month") }), table([A("month"), A("reports"), A("events")], s.by_month.map((m) => [m.month, m.reports, m.events])),
      h("h2", { text: A("by_catchment") }), table([A("catchment"), A("reports")], s.by_catchment.map((c) => [c.operational_catchment, c.reports]))));
  // bar widths set through the CSS object model (allowed by the page's security policy)
  view.querySelectorAll(".bar[data-w]").forEach((b) => { b.style.width = `${Math.max(2, Number(b.dataset.w) * 100)}%`; });
}

// ---------- settings ----------
async function showSettings() {
  const [periods, users] = await Promise.all([
    guarded(() => api("/api/admin/closed-periods")),
    guarded(() => api("/api/admin/users")),
  ]);
  if (!periods || !users) return;

  const sel = (opts, value, label) => h("select", { class: "input", "aria-label": label }, opts.map(([v, l]) => h("option", { value: v, selected: v === value }, l)));
  const landOpts = [["grassland", t("flags.land.grassland")], ["tillage", t("flags.land.tillage")]];
  const soilOpts = [["sandy_or_shallow", t("flags.soil.sandy_or_shallow")], ["other", t("flags.soil.other")]];
  const cpBody = h("tbody");
  const exBody = h("tbody");
  const rm = (tr) => h("button", { type: "button", class: "btn small danger", onclick: () => tr.remove(), text: A("remove") });
  const cpRow = (p = { land: "grassland", soil: "other", start_md: "", end_md: "", regulation: "" }) => {
    const tr = h("tr", { "data-reg": p.regulation || "" });
    tr.append(h("td", {}, sel(landOpts, p.land, A("land"))), h("td", {}, sel(soilOpts, p.soil, A("soil"))),
      h("td", {}, h("input", { class: "input", value: p.start_md, placeholder: "MM-DD", "aria-label": A("start") })),
      h("td", {}, h("input", { class: "input", value: p.end_md, placeholder: "MM-DD", "aria-label": A("end") })),
      h("td", {}, rm(tr)));
    cpBody.append(tr);
  };
  const exRow = (e = { year: new Date().getFullYear(), start_date: "", end_date: "", note: "" }) => {
    const tr = h("tr");
    tr.append(h("td", {}, h("input", { class: "input", type: "number", value: e.year, "aria-label": A("year") })),
      h("td", {}, h("input", { class: "input", type: "date", value: e.start_date, "aria-label": A("start_date") })),
      h("td", {}, h("input", { class: "input", type: "date", value: e.end_date, "aria-label": A("end_date") })),
      h("td", {}, h("input", { class: "input", value: e.note, "aria-label": A("note") })),
      h("td", {}, rm(tr)));
    exBody.append(tr);
  };
  periods.closed_periods.forEach(cpRow);
  periods.exemptions.forEach(exRow);

  const savePeriods = async () => {
    const closed_periods = [...cpBody.rows].map((tr) => {
      const [land, soil, s, e] = tr.querySelectorAll("select, input");
      return { land: land.value, soil: soil.value, start_md: s.value.trim(), end_md: e.value.trim(), regulation: tr.dataset.reg };
    });
    const exemptions = [...exBody.rows].map((tr) => {
      const [y, s, e, n] = tr.querySelectorAll("input");
      return { year: Number(y.value), start_date: s.value, end_date: e.value, note: n.value };
    });
    await guarded(() => api("/api/admin/closed-periods", { method: "PUT", json: { closed_periods, exemptions } }));
    message(A("saved"));
  };

  // admin accounts
  const userRows = users.map((u) => {
    const pw = h("input", { class: "input", type: "password", autocomplete: "new-password", "aria-label": `${A("new_password")} ${u.username}` });
    return h("tr", {},
      h("td", { text: u.username }),
      h("td", { text: u.is_active ? A("active") : A("disabled") }),
      h("td", { text: fmt(u.last_login_at) }),
      h("td", {}, h("div", { class: "inline-form" }, pw,
        h("button", { class: "btn small secondary", text: A("reset_password"), onclick: async () => {
          await guarded(() => api(`/api/admin/users/${u.id}`, { method: "PATCH", json: { password: pw.value } }));
          pw.value = ""; message(A("saved"));
        } }))),
      h("td", {}, u.username === me.username ? "" : h("button", {
        class: `btn small ${u.is_active ? "danger" : "secondary"}`, text: u.is_active ? A("disable") : A("enable"),
        onclick: async () => {
          if (u.is_active && !window.confirm(A("confirm_disable"))) return;
          await guarded(() => api(`/api/admin/users/${u.id}`, { method: "PATCH", json: { is_active: !u.is_active } }));
          showSettings();
        } })));
  });
  const newUser = h("input", { class: "input", id: "nu", autocomplete: "off" });
  const newPw = h("input", { class: "input", id: "np", type: "password", autocomplete: "new-password" });
  const addForm = h("form", { class: "inline-form" },
    h("label", { for: "nu" }, A("username"), newUser),
    h("label", { for: "np" }, A("password"), newPw),
    h("button", { class: "btn primary", type: "submit", text: A("add_admin") }));
  addForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    await guarded(() => api("/api/admin/users", { method: "POST", json: { username: newUser.value.trim(), password: newPw.value } }));
    showSettings();
    message(A("saved"));
  });
  const cur = h("input", { class: "input", id: "cur", type: "password", autocomplete: "current-password" });
  const nxt = h("input", { class: "input", id: "nxt", type: "password", autocomplete: "new-password" });
  const pwForm = h("form", { class: "inline-form" },
    h("label", { for: "cur" }, A("current_password"), cur),
    h("label", { for: "nxt" }, A("new_password"), nxt),
    h("button", { class: "btn primary", type: "submit", text: A("save") }));
  pwForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    await guarded(() => api("/api/admin/me/password", { method: "POST", json: { current_password: cur.value, new_password: nxt.value } }));
    cur.value = nxt.value = "";
    message(A("saved"));
  });

  view.replaceChildren(
    h("h1", { text: A("settings_title") }),
    h("section", { class: "block" },
      h("h2", { text: A("closed_periods") }),
      h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, [A("land"), A("soil"), A("start"), A("end"), ""].map((x) => h("th", { scope: "col", text: x })))), cpBody)),
      h("button", { type: "button", class: "btn small secondary", onclick: () => cpRow(), text: A("add_row") }),
      h("h2", { text: A("exemptions") }),
      h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, [A("year"), A("start_date"), A("end_date"), A("note"), ""].map((x) => h("th", { scope: "col", text: x })))), exBody)),
      h("div", { class: "toolbar" },
        h("button", { type: "button", class: "btn small secondary", onclick: () => exRow(), text: A("add_row") }),
        h("button", { type: "button", class: "btn primary", onclick: savePeriods, text: A("save") }))),
    h("section", { class: "block" },
      h("h2", { text: A("admins") }),
      h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, [A("username"), A("status"), A("last_login"), A("reset_password"), ""].map((x) => h("th", { scope: "col", text: x })))), h("tbody", {}, userRows))),
      h("p", { class: "hint", text: A("password_rule") }),
      addForm),
    h("section", { class: "block" }, h("h2", { text: A("my_password") }), pwForm));
}

start();
