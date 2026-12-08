// PREVIEW ONLY. A pretend backend that runs inside the browser, so the real
// frontend can be tried without a server. Nothing is sent anywhere. Reports
// sent in the preview are kept in this browser only (localStorage), so the
// admin preview can show them. Sample reports come from preview/seed.js,
// which was made with the real backend (real catchment and river lookups).
// Not used by the real website.
(function () {
  "use strict";
  const API_ORIGIN = "https://api.preview.invalid";
  const KEY = "ayt-preview-state-v1";
  const SESSION_KEY = "ayt-preview-session-v1";
  const SEED = window.__AYT_PREVIEW_SEED;
  let cfg = SEED.config;  // switched to SEED.config_cy for requests made in Welsh (?lang=cy)
  const realFetch = window.fetch.bind(window);

  // ---------- storage (works without it, but then nothing is shared between pages) ----------
  function fresh() {
    // Sample reports were made with the real backend; no email was sent for them outside the test computer.
    return { reports: SEED.reports.map((r) => Object.assign({}, r, { email_status: "not sent (preview)" })), photos: Object.assign({}, SEED.photos), periods: SEED.periods,
      users: [{ id: 1, username: "demo", password: "preview-password", is_active: true, last_login_at: null }] };
  }
  function load() {
    try { const s = JSON.parse(localStorage.getItem(KEY)); if (s && s.reports) return s; } catch (e) { /* no storage */ }
    return fresh();
  }
  let state = load();
  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* storage full or blocked: keep in memory */ }
  }
  let session = null;
  try { session = JSON.parse(sessionStorage.getItem(SESSION_KEY)); } catch (e) { session = null; }
  function setSession(s) { session = s; try { sessionStorage.setItem(SESSION_KEY, JSON.stringify(s)); } catch (e) { /* ignore */ } }

  // ---------- helpers ----------
  const json = (status, body, headers) => new Response(status === 204 ? null : JSON.stringify(body),
    { status, headers: Object.assign({ "Content-Type": "application/json" }, headers || {}) });
  const err = (status, code, field) => json(status, { error: Object.assign({ code, message: cfg.errors[code] || code }, field ? { field } : {}) });
  const nowIso = () => new Date().toISOString().replace(/\.\d+Z$/, "Z");
  const uuid = () => (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2));
  const REF = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  const newRef = () => "AYT-" + Array.from({ length: 5 }, () => REF[Math.floor(Math.random() * REF.length)]).join("");
  const signLabel = (code) => [...cfg.signs.A, ...cfg.signs.B].find((s) => s.code === code)?.label || code;
  // UK calendar date (YYYY-MM-DD) of an ISO time
  const ukDay = (iso) => new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/London" }).format(new Date(iso));

  function inPeriod(md, start, end) { return start <= end ? start <= md && md <= end : md >= start || md <= end; }
  function closedPeriodFlag(iso) {
    const day = ukDay(iso), md = day.slice(5);
    const matches = state.periods.closed_periods.filter((p) => inPeriod(md, p.start_md, p.end_md))
      .map((p) => ({ land: p.land, soil: p.soil, from: p.start_md, to: p.end_md }));
    const ex = state.periods.exemptions.find((e) => e.start_date <= day && day <= e.end_date);
    const exemption = ex ? { year: ex.year, from: ex.start_date, to: ex.end_date, note: ex.note } : null;
    let text = null;
    if (matches.length) { text = cfg.flags.closed_period; if (exemption) text += ` ${cfg.flags.exemption} ${exemption.note}`; }
    return { closed_period: { may_apply: matches.length > 0, date_checked: day, matches, exemption, text } };
  }
  function summaryOf(r) {
    return { id: r.id, reference: r.reference, status: r.status, received_at: r.received_at, event_time: r.event_time,
      lat: r.location.lat, lng: r.location.lng, signs: r.signs.map((s) => s.code), photo_count: r.photos.length,
      still_happening: r.still_happening, weather_status: r.weather.status,
      closed_period_may_apply: !!(r.flags.closed_period && r.flags.closed_period.may_apply),
      operational_catchment: r.place.catchment.operational_catchment, merge_group_id: null };
  }
  function filtered(q, excludeIgnored) {
    const from = q.get("from"), to = q.get("to"), status = q.get("status"), signs = q.getAll("sign");
    return state.reports.filter((r) => {
      const d = ukDay(r.event_time);
      if (from && d < from) return false;
      if (to && d > to) return false;
      if (signs.some((c) => !r.signs.some((s) => s.code === c))) return false;
      if (status) return r.status === status;
      return !(excludeIgnored && r.status === "ignored");
    });
  }
  function buildSummary(list, q) {
    const events = list.length, byMonth = {}, bySign = {}, byCatch = {}, still = { yes: 0, no: 0, not_sure: 0, not_answered: 0 };
    for (const r of list) {
      const m = ukDay(r.event_time).slice(0, 7);
      byMonth[m] = (byMonth[m] || 0) + 1;
      r.signs.forEach((s) => { bySign[s.code] = (bySign[s.code] || 0) + 1; });
      const c = r.place.catchment.operational_catchment || "Not identified";
      byCatch[c] = (byCatch[c] || 0) + 1;
      still[r.still_happening || "not_answered"] += 1;
    }
    return { from: q.get("from"), to: q.get("to"), total_reports: list.length, total_events: events,
      by_month: Object.keys(byMonth).sort().map((m) => ({ month: m, reports: byMonth[m], events: byMonth[m] })),
      by_sign: [...cfg.signs.A, ...cfg.signs.B].filter((s) => bySign[s.code]).map((s) => ({ code: s.code, label: s.label, reports: bySign[s.code] })),
      by_catchment: Object.entries(byCatch).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ operational_catchment: k, reports: v })),
      by_still_happening: still,
      closed_period_may_apply: list.filter((r) => r.flags.closed_period && r.flags.closed_period.may_apply).length,
      weather_available: 0 };
  }
  function dataUrlToBlob(url) {
    const [head, b64] = url.split(",");
    const bin = atob(b64), bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new Blob([bytes], { type: head.slice(5).split(";")[0] || "image/jpeg" });
  }
  async function readBody(init) { try { return JSON.parse(init.body || "{}"); } catch (e) { return null; } }
  function photoSize(blob) {
    return createImageBitmap(blob).then((b) => ({ w: b.width, h: b.height })).catch(() => ({ w: null, h: null }));
  }
  function toDataUrl(blob) {
    return new Promise((res, rej) => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.onerror = rej; fr.readAsDataURL(blob); });
  }

  // ---------- public: send a report ----------
  async function createReport(init) {
    const form = init.body;
    let rep;
    try { rep = JSON.parse(form.get("report")); } catch (e) { return err(400, "VALIDATION_ERROR", "report"); }
    if (!rep.location) return err(400, "LOCATION_REQUIRED", "location");
    if ((rep.comments || "").length > cfg.limits.comments_max_chars) return err(400, "VALIDATION_ERROR", "comments");
    const existing = state.reports.find((r) => r.client_submission_id === rep.client_submission_id);
    if (existing) return json(200, { id: existing.id, reference: existing.reference, message: cfg.text.confirmation });
    const files = form.getAll("photos").filter((f) => f && f.size);
    if (files.length > cfg.limits.max_photos) return err(400, "TOO_MANY_PHOTOS", "photos");
    const photos = [];
    for (const f of files) {
      if (f.size > cfg.limits.max_photo_mb * 1024 * 1024) return err(413, "PHOTO_TOO_LARGE", "photos");
      if (!/^image\/(jpeg|png|webp)$/.test(f.type)) return err(400, "PHOTO_TYPE_NOT_ALLOWED", "photos");
      const id = uuid(), dims = await photoSize(f);
      state.photos[id] = await toDataUrl(f);
      photos.push({ id, url: `/api/admin/photos/${id}`, width: dims.w, height: dims.h });
    }
    const received = nowIso(), eventTime = rep.observed_at || received;
    const r = { id: uuid(), client_submission_id: rep.client_submission_id, reference: newRef(), status: "new",
      status_changed_at: null, status_changed_by: null, received_at: received, observed_at: rep.observed_at || null,
      device_time: rep.device_time || null, event_time: eventTime,
      location: { lat: rep.location.lat, lng: rep.location.lng, source: rep.location.source, accuracy_m: rep.location.accuracy_m ?? null },
      site_location: rep.site_location || null,
      signs: (rep.signs || []).map((c) => ({ code: c, label: signLabel(c) })),
      still_happening: rep.still_happening || null, comments: rep.comments || null, photos,
      weather: { status: "not_available" }, river_level: { status: "not_available" },
      // The river and catchment lookup needs the real server, so it is left empty in the preview.
      place: { status: "preview", grid_ref: null, catchment: { operational_catchment: null, water_body_id: null, water_body_name: null },
        watercourse: { name: null, os_river_id: null, distance_m: null } },
      flags: closedPeriodFlag(eventTime), merge_group: null, email_status: "not sent (preview)", personal_data_cleared_at: null };
    state.reports.unshift(r);
    save();
    return json(201, { id: r.id, reference: r.reference, message: cfg.text.confirmation });
  }

  // ---------- admin ----------
  async function admin(method, path, q, init) {
    if (path === "/login" && method === "POST") {
      const b = await readBody(init) || {};
      const u = state.users.find((x) => x.username.toLowerCase() === String(b.username || "").toLowerCase() && x.password === b.password);
      if (!u) return err(401, "LOGIN_FAILED");
      if (!u.is_active) return err(403, "ACCOUNT_DISABLED");
      u.last_login_at = nowIso(); save();
      setSession({ username: u.username, csrf_token: uuid() });
      return json(200, session);
    }
    if (!session) return err(401, "NOT_LOGGED_IN");
    const me = state.users.find((x) => x.username === session.username);
    if (path === "/me") return json(200, session);
    if (path === "/logout") { setSession(null); return json(204); }
    if (path === "/me/password") {
      const b = await readBody(init) || {};
      if (b.current_password !== me.password) return err(400, "VALIDATION_ERROR", "current_password");
      if (String(b.new_password || "").length < 12) return err(400, "VALIDATION_ERROR", "new_password");
      me.password = b.new_password; save(); return json(204);
    }
    if (path === "/reports") {
      const list = filtered(q, false).sort((a, b) => (a.received_at < b.received_at ? 1 : -1));
      const page = Math.max(1, +q.get("page") || 1), size = Math.min(100, Math.max(1, +q.get("page_size") || 25));
      return json(200, { items: list.slice((page - 1) * size, page * size).map(summaryOf), total: list.length, page, page_size: size });
    }
    let m = path.match(/^\/reports\/([^/]+)$/);
    if (m) {
      const r = state.reports.find((x) => x.id === decodeURIComponent(m[1]));
      if (!r) return err(404, "NOT_FOUND");
      if (method === "PATCH") {
        const b = await readBody(init) || {};
        if (!["new", "reviewed", "ignored"].includes(b.status)) return err(400, "VALIDATION_ERROR", "status");
        Object.assign(r, { status: b.status, status_changed_at: nowIso(), status_changed_by: session.username }); save();
      }
      return json(200, r);
    }
    m = path.match(/^\/photos\/([^/]+)$/);
    if (m) {
      const url = state.photos[m[1]];
      if (!url) return err(404, "NOT_FOUND");
      return new Response(dataUrlToBlob(url), { status: 200, headers: { "Content-Type": "image/jpeg" } });
    }
    if (path === "/summary") return json(200, buildSummary(filtered(q, true), q));
    if (/^\/(export\.(csv|geojson)|summary\.csv)$/.test(path)) {
      // Files cannot be saved from the preview; the real site downloads them.
      return new Response("Preview: exports work on the real site.", { status: 200, headers: { "Content-Type": "text/plain" } });
    }
    if (path === "/closed-periods") {
      if (method === "PUT") {
        const b = await readBody(init);
        if (!b || !Array.isArray(b.closed_periods) || !Array.isArray(b.exemptions)) return err(400, "VALIDATION_ERROR");
        if (b.exemptions.some((e) => !e.start_date || !e.end_date || e.end_date < e.start_date)) return err(400, "VALIDATION_ERROR", "exemptions");
        state.periods = { closed_periods: b.closed_periods.map((p) => Object.assign({ regulation: "18" }, p)), exemptions: b.exemptions }; save();
      }
      return json(200, state.periods);
    }
    if (path === "/users") {
      if (method === "POST") {
        const b = await readBody(init) || {};
        if (String(b.password || "").length < 12) return err(400, "VALIDATION_ERROR", "password");
        if (!/^[A-Za-z0-9._@-]{3,64}$/.test(b.username || "") || state.users.some((u) => u.username === b.username)) return err(400, "VALIDATION_ERROR", "username");
        const u = { id: Math.max(...state.users.map((x) => x.id)) + 1, username: b.username, password: b.password, is_active: true, last_login_at: null };
        state.users.push(u); save();
        return json(201, { id: u.id, username: u.username, is_active: true, last_login_at: null });
      }
      return json(200, state.users.map((u) => ({ id: u.id, username: u.username, is_active: u.is_active, last_login_at: u.last_login_at })));
    }
    m = path.match(/^\/users\/(\d+)$/);
    if (m && method === "PATCH") {
      const u = state.users.find((x) => x.id === +m[1]);
      if (!u) return err(404, "NOT_FOUND");
      const b = await readBody(init) || {};
      if (b.is_active === false && u.username === session.username) return err(400, "VALIDATION_ERROR", "is_active");
      if (b.password !== undefined) { if (String(b.password).length < 12) return err(400, "VALIDATION_ERROR", "password"); u.password = b.password; }
      if (typeof b.is_active === "boolean") u.is_active = b.is_active;
      save();
      return json(200, { id: u.id, username: u.username, is_active: u.is_active, last_login_at: u.last_login_at });
    }
    return err(404, "NOT_FOUND");
  }

  async function handle(url, init) {
    const method = (init.method || "GET").toUpperCase(), path = url.pathname, q = url.searchParams;
    await new Promise((r) => setTimeout(r, 300)); // feels like a real server
    cfg = (q.get("lang") === "cy" && SEED.config_cy) || SEED.config;
    if (path === "/api/health") return json(200, { ok: true });
    if (path === "/api/config/public") return json(200, cfg);
    if (path === "/api/reports" && method === "POST") return createReport(init);
    if (path.startsWith("/api/admin")) return admin(method, path.slice("/api/admin".length), q, init);
    return err(404, "NOT_FOUND");
  }

  window.fetch = function (input, init) {
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    if (url.origin !== API_ORIGIN) return realFetch(input, init);
    return handle(url, init || {}).catch(() => err(500, "SERVER_ERROR"));
  };

  // "Start again" link in the preview banner
  document.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest("[data-preview-reset]");
    if (!a) return;
    e.preventDefault();
    state = fresh(); save(); setSession(null);
    location.reload();
  });
})();
