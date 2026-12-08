// The public report form.
import { api, ApiError, NetworkError } from "./api.js";
import { loadConfig, getConfig, t, applyText, getLang, otherLang, setLang } from "./i18n.js";
import { saveDraft, loadDraft, clearDraft } from "./draft.js";
import { shrinkPhoto } from "./photos.js";
import { createMap, addPin } from "./map.js";

const $ = (id) => document.getElementById(id);

const state = {
  submissionId: newId(),
  location: null,      // {lat, lng, source: "gps"|"pin", accuracy_m}
  site: null,          // {lat, lng} or null
  photos: [],          // [{blob, url}]
  sending: false,
};
let map, mainPin, sitePin, limits;

function newId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40; b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

// ---------- start ----------

// Shown before the wording arrives from the server, so it lives here.
// TO CHECK: the two Welsh lines were drafted by Claude (an AI assistant) and need a Welsh speaker to check them.
const BOOT_TEXT = {
  en: { loading: "Loading…", no_signal: "This page needs a signal to load the first time. Please try again when you have signal." },
  cy: { loading: "Yn llwytho…", no_signal: "Mae angen signal ar y dudalen hon i lwytho'r tro cyntaf. Rhowch gynnig arall arni pan fydd gennych signal." },
};

async function start() {
  const boot = BOOT_TEXT[getLang()] || BOOT_TEXT.en;
  $("boot").textContent = boot.loading;
  $("boot-error").textContent = boot.no_signal;
  try {
    await loadConfig();
  } catch {
    $("boot").hidden = true;
    $("boot-error").hidden = false;
    return;
  }
  const cfg = getConfig();
  limits = cfg.limits;
  document.title = `${t("text.site_title")} · ${t("text.org_name")}`;
  renderSigns(cfg.signs);
  applyText();
  setupNrw(cfg.nrw);
  setupPrivacy(cfg.privacy_url);
  setupTemplate();
  setupLangSwitch();
  $("photo-hint").textContent = t("text.photos_hint", { max: limits.max_photos });
  $("comments").maxLength = limits.comments_max_chars;

  $("boot").hidden = true;
  $("form-view").hidden = false;
  $("nrw-box").hidden = false;
  $("footer-links").hidden = false;

  setupMap();
  setupWhen();
  setupPhotos();
  setupComments();
  $("report-form").addEventListener("change", scheduleSave);
  $("report-form").addEventListener("input", scheduleSave);
  $("report-form").addEventListener("submit", onSubmit);
  $("send-another").addEventListener("click", resetForm);
  $("draft-clear").addEventListener("click", resetForm);

  const restored = await restoreDraft();
  if (!restored) locate();
}

function renderSigns(signs) {
  for (const track of ["A", "B"]) {
    const box = document.querySelector(`.checks[data-track="${track}"]`);
    box.replaceChildren(...signs[track].map((s) => {
      const label = document.createElement("label");
      label.className = "check";
      const input = document.createElement("input");
      input.type = "checkbox";
      input.name = "signs";
      input.value = s.code;
      const span = document.createElement("span");
      span.textContent = s.label;
      label.append(input, span);
      return label;
    }));
  }
}

// Cymraeg / English. Keeps what has been filled in, then reloads in the other language.
function setupLangSwitch() {
  const btn = $("lang-switch");
  btn.lang = otherLang();
  btn.hidden = false;
  btn.addEventListener("click", async () => {
    clearTimeout(saveTimer);
    if (!$("form-view").hidden && !state.sending) await saveDraft(collectDraft());
    setLang(otherLang());
    location.reload();
  });
}

function setupNrw(nrw) {
  const tel = $("nrw-tel");
  tel.textContent = nrw.hotline;
  tel.href = "tel:" + nrw.hotline.replace(/\s+/g, "");
  $("nrw-link").href = nrw.url;
}

function setupPrivacy(url) {
  const box = $("privacy");
  if (url) {
    const a = document.createElement("a");
    a.href = url;
    a.textContent = t("text.privacy_link");
    box.replaceChildren(a);
  } else {
    box.textContent = t("text.privacy_coming_soon");
  }
}

// ---------- location ----------

function setupMap() {
  map = createMap($("map"));
  map.on("click", (e) => setLocation({ lat: e.latlng.lat, lng: e.latlng.lng, source: "pin" }, false));
  $("use-gps").addEventListener("click", locate);
  $("toggle-site").addEventListener("click", toggleSite);
  // Keyboard and no-drag alternatives (WCAG 2.1.1 and 2.5.7): place a pin where the crosshair is.
  $("pin-centre").addEventListener("click", () => {
    const c = map.getCenter();
    setLocation({ lat: c.lat, lng: c.lng, source: "pin" }, false);
  });
  $("site-centre").addEventListener("click", () => {
    if (!sitePin) return;
    sitePin.setLatLng(map.getCenter());
    sitePin.fire("dragend");
    $("loc-status").textContent = t("text.location_pin_set");
  });
}

function locate() {
  const status = $("loc-status");
  if (!("geolocation" in navigator) || !window.isSecureContext) {
    status.textContent = t("text.location_denied");
    return;
  }
  status.textContent = t("text.location_waiting");
  navigator.geolocation.getCurrentPosition(
    (pos) => setLocation({ lat: pos.coords.latitude, lng: pos.coords.longitude, source: "gps",
                           accuracy_m: Math.round(pos.coords.accuracy) }, true),
    () => { if (!state.location) status.textContent = t("text.location_denied"); },
    { enableHighAccuracy: true, timeout: 20000, maximumAge: 60000 },
  );
}

function setLocation(loc, recentre) {
  state.location = loc;
  const ll = [loc.lat, loc.lng];
  if (!mainPin) {
    mainPin = addPin(map, ll, "main", { title: t("text.location_title") });
    mainPin.on("dragend", () => {
      const p = mainPin.getLatLng();
      setLocation({ lat: p.lat, lng: p.lng, source: "pin" }, false);
    });
  } else {
    mainPin.setLatLng(ll);
  }
  if (recentre) map.setView(ll, 16);
  $("loc-status").textContent = loc.source === "gps"
    ? t("text.location_using_gps", { accuracy: loc.accuracy_m ?? "?" })
    : t("text.location_pin_set");
  clearFieldError();
  scheduleSave();
}

function toggleSite() {
  const btn = $("toggle-site");
  if (sitePin) {
    map.removeLayer(sitePin);
    sitePin = null;
    state.site = null;
    btn.textContent = t("text.location_site_add");
    btn.setAttribute("aria-pressed", "false");
    $("site-centre").hidden = true;
  } else {
    const c = state.location ? [state.location.lat + 0.001, state.location.lng + 0.001] : map.getCenter();
    placeSite(c);
    $("loc-status").textContent = t("text.location_site_hint");
  }
  scheduleSave();
}

function placeSite(ll) {
  sitePin = addPin(map, ll, "site", { title: t("text.location_site_add") });
  const update = () => { const p = sitePin.getLatLng(); state.site = { lat: p.lat, lng: p.lng }; scheduleSave(); };
  sitePin.on("dragend", update);
  update();
  const btn = $("toggle-site");
  btn.textContent = t("text.location_site_remove");
  btn.setAttribute("aria-pressed", "true");
  $("site-centre").hidden = false;
}

// ---------- when ----------

function setupWhen() {
  const picker = $("when-picker");
  const input = $("observed-at");
  document.querySelectorAll('input[name="when"]').forEach((r) => r.addEventListener("change", () => {
    const earlier = document.querySelector('input[name="when"]:checked').value === "earlier";
    picker.hidden = !earlier;
    if (earlier) {
      input.max = localInputValue(new Date());
      if (!input.value) input.value = localInputValue(new Date(Date.now() - 3600 * 1000));
      input.focus();
    }
  }));
}

function localInputValue(d) {
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

// ---------- photos ----------

function setupPhotos() {
  $("photo-input").addEventListener("change", async (e) => {
    const files = [...e.target.files];
    e.target.value = "";
    const status = $("photo-status");
    for (const file of files) {
      if (state.photos.length >= limits.max_photos) {
        status.textContent = t("text.photos_limit", { max: limits.max_photos });
        break;
      }
      status.textContent = t("text.photos_processing");
      const blob = await shrinkPhoto(file, limits.photo_max_edge_px);
      state.photos.push({ blob, url: URL.createObjectURL(blob) });
    }
    if (status.textContent === t("text.photos_processing")) status.textContent = "";
    renderThumbs();
    scheduleSave();
  });
}

function renderThumbs() {
  $("thumbs").replaceChildren(...state.photos.map((p, i) => {
    const li = document.createElement("li");
    const img = document.createElement("img");
    img.src = p.url;
    img.alt = `${t("text.photos_title")} ${i + 1}`;
    const rm = document.createElement("button");
    rm.type = "button";
    rm.className = "thumb-remove";
    rm.textContent = "×";
    rm.setAttribute("aria-label", `${t("text.photo_remove")} ${i + 1}`);
    rm.addEventListener("click", () => {
      URL.revokeObjectURL(p.url);
      state.photos.splice(i, 1);
      renderThumbs();
      scheduleSave();
      $("photo-input").focus();
    });
    li.append(img, rm);
    return li;
  }));
  $("photo-label").hidden = state.photos.length >= limits.max_photos;
}

// ---------- comments ----------

function setupComments() {
  const ta = $("comments");
  const update = () => { $("comments-count").textContent = t("text.comments_count", { n: ta.value.length, max: limits.comments_max_chars }); };
  ta.addEventListener("input", update);
  update();
}

// ---------- draft (kept on the phone) ----------

let saveTimer;
function scheduleSave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => saveDraft(collectDraft()), 400);
}

function collectDraft() {
  return {
    submissionId: state.submissionId,
    location: state.location,
    site: state.site,
    when: document.querySelector('input[name="when"]:checked').value,
    observedAt: $("observed-at").value,
    signs: [...document.querySelectorAll('input[name="signs"]:checked')].map((c) => c.value),
    still: document.querySelector('input[name="still"]:checked')?.value || null,
    comments: $("comments").value,
    photos: state.photos.map((p) => p.blob),
    savedAt: Date.now(),
  };
}

function isEmptyDraft(d) {
  return !d || (!d.signs.length && !d.still && !d.comments && !d.photos.length && !d.site && d.when === "now");
}

async function restoreDraft() {
  const d = await loadDraft();
  if (isEmptyDraft(d)) return false;
  state.submissionId = d.submissionId || newId();
  if (d.location) setLocation(d.location, true);
  if (d.site) placeSite([d.site.lat, d.site.lng]);
  const when = document.querySelector(`input[name="when"][value="${d.when}"]`);
  if (when) { when.checked = true; $("when-picker").hidden = d.when !== "earlier"; }
  $("observed-at").value = d.observedAt || "";
  document.querySelectorAll('input[name="signs"]').forEach((c) => { c.checked = d.signs.includes(c.value); });
  if (d.still) document.querySelector(`input[name="still"][value="${d.still}"]`).checked = true;
  $("comments").value = d.comments || "";
  $("comments").dispatchEvent(new Event("input"));
  state.photos = (d.photos || []).map((blob) => ({ blob, url: URL.createObjectURL(blob) }));
  renderThumbs();
  $("draft-notice").hidden = false;
  return true;
}

// ---------- send ----------

function buildReport() {
  const report = {
    client_submission_id: state.submissionId,
    location: state.location,
    device_time: new Date().toISOString(),
    signs: [...document.querySelectorAll('input[name="signs"]:checked')].map((c) => c.value),
  };
  if (state.site) report.site_location = state.site;
  const still = document.querySelector('input[name="still"]:checked');
  if (still) report.still_happening = still.value;
  const comments = $("comments").value.trim();
  if (comments) report.comments = comments;
  if (document.querySelector('input[name="when"]:checked').value === "earlier" && $("observed-at").value) {
    report.observed_at = new Date($("observed-at").value).toISOString();
  }
  return report;
}

function showError(message, field) {
  const box = $("form-error");
  box.textContent = message;
  box.hidden = false;
  box.focus();
  if (field === "location") $("loc-h").scrollIntoView({ block: "start" });
}

function clearFieldError() { $("form-error").hidden = true; }

function setSending(on) {
  state.sending = on;
  const btn = $("send");
  btn.disabled = on;
  btn.textContent = on ? t("text.sending") : t("text.send");
}

async function onSubmit(e) {
  e.preventDefault();
  if (state.sending) return;
  clearFieldError();
  $("send-status").hidden = true;
  if (!state.location) {
    showError(t("errors.LOCATION_REQUIRED"), "location");
    return;
  }
  setSending(true);  // straight away, so a quick second tap is ignored
  await saveDraft(collectDraft());  // make sure it is on the phone before trying
  const form = new FormData();
  form.append("report", JSON.stringify(buildReport()));
  state.photos.forEach((p, i) => form.append("photos", p.blob, `photo-${i + 1}.jpg`));

  try {
    const res = await api(`/api/reports?lang=${getLang()}`, { method: "POST", form, timeoutMs: 120000 });
    await clearDraft();
    showDone(res);
  } catch (err) {
    if (err instanceof ApiError && err.status !== 429) {
      showError(err.message || t("errors.VALIDATION_ERROR"), err.field);
    } else if (err instanceof ApiError) {
      showError(err.message);
    } else {
      const s = $("send-status");
      s.className = "notice error";
      s.textContent = t("text.send_failed");
      s.hidden = false;
      $("send").textContent = t("text.try_again");
      state.sending = false;
      $("send").disabled = false;
      s.scrollIntoView({ block: "center" });
      return;
    }
  }
  setSending(false);
}

function showDone(res) {
  $("form-view").hidden = true;
  $("done-ref").textContent = res.reference;
  $("done-view").hidden = false;
  $("done-view").focus();
  window.scrollTo(0, 0);
}

async function resetForm() {
  await clearDraft();
  state.photos.forEach((p) => URL.revokeObjectURL(p.url));
  Object.assign(state, { submissionId: newId(), location: null, site: null, photos: [], sending: false });
  $("report-form").reset();
  $("when-picker").hidden = true;
  if (mainPin) { map.removeLayer(mainPin); mainPin = null; }
  if (sitePin) { map.removeLayer(sitePin); sitePin = null; }
  $("toggle-site").textContent = t("text.location_site_add");
  $("toggle-site").setAttribute("aria-pressed", "false");
  $("site-centre").hidden = true;
  renderThumbs();
  $("comments").dispatchEvent(new Event("input"));
  $("draft-notice").hidden = true;
  $("send-status").hidden = true;
  clearFieldError();
  setSending(false);
  $("done-view").hidden = true;
  $("form-view").hidden = false;
  map.invalidateSize();
  locate();
  window.scrollTo(0, 0);
}

// ---------- offline template ----------

function setupTemplate() {
  const dlg = $("template-dialog");
  $("template-text").textContent = t("text.offline_template");
  $("open-template").addEventListener("click", () => { $("template-status").textContent = ""; dlg.showModal(); });
  $("template-close").addEventListener("click", () => dlg.close());
  $("template-copy").addEventListener("click", async () => {
    const text = t("text.offline_template");
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const range = document.createRange();
      range.selectNodeContents($("template-text"));
      const sel = getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      document.execCommand && document.execCommand("copy");
    }
    $("template-status").textContent = t("text.copied");
  });
}

start();
