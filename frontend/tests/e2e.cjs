// Browser tests for the report form and admin pages (Playwright, Chromium).
// Needs the API on :8000 (test settings, local mail catcher) and the frontend on :8080.
// Usage: node tests/e2e.cjs <photo.jpg> <axe.min.js> <screenshot-dir>
// OSM tiles are replaced with a blank image so tests put no load on OpenStreetMap.
const { chromium, devices } = require("playwright");
const fs = require("fs");
const path = require("path");

const [PHOTO, AXE, SHOTS] = process.argv.slice(2);
const WEB = "http://localhost:8080";
const API = "http://localhost:8000";
// The form adds ?lang=en or ?lang=cy when sending, so match the address with or without it.
const REPORTS_URL = /\/api\/reports(\?.*)?$/;
const LLANDEILO = { latitude: 51.8817, longitude: -3.9934, accuracy: 12 };
const BLANK_PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII=", "base64");
fs.mkdirSync(SHOTS, { recursive: true });

let passed = 0, failed = 0;
const results = [];
async function test(name, fn) {
  try { await fn(); passed++; results.push(`PASS  ${name}`); }
  catch (e) { failed++; results.push(`FAIL  ${name}\n      ${String(e.message).split("\n")[0]}`); }
}
function assert(cond, msg) { if (!cond) throw new Error(msg); }

async function newContext(browser, device, extra = {}) {
  const ctx = await browser.newContext({ ...devices[device], locale: "en-GB", timezoneId: "Europe/London", ...extra });
  await ctx.route("https://tile.openstreetmap.org/**", (r) => r.fulfill({ body: BLANK_PNG, contentType: "image/png" }));
  return ctx;
}

function trackErrors(page) {
  const errors = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  page.on("pageerror", (e) => errors.push(e.message));
  return errors;
}

async function adminApi(request) {
  const login = await request.post(`${API}/api/admin/login`, { data: { username: "demo-admin", password: "demo password 123" } });
  const { csrf_token } = await login.json();
  return csrf_token;
}

async function runAxe(page, label) {
  await page.addScriptTag({ path: AXE });
  const r = await page.evaluate(async () => await window.axe.run(document, {
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] },
  }));
  const v = r.violations.map((x) => `${x.id} (${x.impact}): ${x.nodes.length} element(s): ${x.help}`);
  assert(v.length === 0, `${label} accessibility issues: ${v.join(" | ")}`);
}

(async () => {
  const browser = await chromium.launch();

  for (const device of ["Pixel 7", "iPhone 13"]) {
    const tag = device.replace(" ", "-").toLowerCase();

    await test(`[${device}] form loads with all text from the translation file, GPS pin placed`, async () => {
      const ctx = await newContext(browser, device, { geolocation: LLANDEILO, permissions: ["geolocation"] });
      const page = await ctx.newPage();
      const errors = trackErrors(page);
      await page.goto(WEB + "/");
      await page.getByRole("button", { name: "Send report" }).waitFor();
      await page.getByText("about 12 m accurate").waitFor();
      assert(await page.locator(".pin-main").count() === 1, "no GPS pin");
      assert(await page.getByText("Your safety comes first").isVisible(), "safety text missing");
      assert(await page.locator('input[name="signs"]').count() === 12, "expected 12 sign boxes");
      assert(await page.getByRole("link", { name: "0300 065 3000" }).getAttribute("href") === "tel:03000653000", "hotline link");
      assert(await page.getByText("Privacy notice (coming soon)").isVisible(), "privacy placeholder");
      assert(await page.getByText("Map data © OpenStreetMap contributors").count() >= 1 || await page.locator(".leaflet-control-attribution").isVisible(), "OSM attribution");
      // nothing hard-coded: no untranslated keys visible
      assert(!(await page.locator("body").innerText()).includes("text."), "untranslated key visible");
      await page.screenshot({ path: path.join(SHOTS, `${tag}-1-form-top.png`) });
      assert(errors.length === 0, "console errors: " + errors.join(" | "));
      await ctx.close();
    });

    await test(`[${device}] full report with photo, earlier time and spreading-site pin is received`, async () => {
      const ctx = await newContext(browser, device, { geolocation: LLANDEILO, permissions: ["geolocation"] });
      const page = await ctx.newPage();
      const errors = trackErrors(page);
      await page.goto(WEB + "/");
      await page.getByText("about 12 m accurate").waitFor();
      await page.getByRole("button", { name: "Also mark where spreading is" }).click();
      assert(await page.locator(".pin-site").count() === 1, "site pin not added");
      await page.getByText("Earlier: pick time").click();
      const earlier = new Date(Date.now() - 2 * 3600e3);
      const p = (n) => String(n).padStart(2, "0");
      await page.locator("#observed-at").fill(`${earlier.getFullYear()}-${p(earlier.getMonth() + 1)}-${p(earlier.getDate())}T${p(earlier.getHours())}:${p(earlier.getMinutes())}`);
      await page.getByText("Foam on the water").click();
      await page.getByText("Slurry smell").click();
      await page.getByText("Spreading on waterlogged").click();
      await page.locator('label:has(input[name="still"][value="yes"])').click();
      await page.locator("#photo-input").setInputFiles(PHOTO);
      await page.locator(".thumbs img").waitFor();
      await page.locator("#comments").fill(`TEST DATA from ${device}`);
      await page.screenshot({ path: path.join(SHOTS, `${tag}-2-form-filled.png`), fullPage: true });
      const [resp] = await Promise.all([
        page.waitForResponse((r) => new URL(r.url()).pathname === "/api/reports"),
        page.getByRole("button", { name: "Send report" }).click(),
      ]);
      assert(resp.status() === 201, "status " + resp.status());
      const { id } = await resp.json();
      await page.getByText("Thank you. Your report has been received.").waitFor();
      const ref = await page.locator("#done-ref").innerText();
      assert(/^AYT-[A-Z0-9]{5}$/.test(ref), "reference " + ref);
      await page.screenshot({ path: path.join(SHOTS, `${tag}-3-confirmation.png`) });
      // check what the server stored
      const csrf = await adminApi(ctx.request);
      const d = await (await ctx.request.get(`${API}/api/admin/reports/${id}`)).json();
      assert(d.signs.map((s) => s.code).join() === "A2,A3,B3", "signs " + JSON.stringify(d.signs));
      assert(d.still_happening === "yes" && d.comments === `TEST DATA from ${device}`, "fields");
      assert(d.location.source === "gps" && d.location.accuracy_m === 12, "location");
      assert(d.site_location && Math.abs(d.site_location.lat - 51.8827) < 0.001, "site pin " + JSON.stringify(d.site_location));
      assert(d.observed_at && Math.abs(new Date(d.observed_at) - earlier) < 120e3, "observed_at " + d.observed_at);
      assert(d.photos.length === 1 && Math.max(d.photos[0].width, d.photos[0].height) === 1600, "photo size " + JSON.stringify(d.photos));
      const img = await ctx.request.get(API + d.photos[0].url);
      const bytes = await img.body();
      assert(!bytes.includes(Buffer.from("TestCam")) && !bytes.includes(Buffer.from("Exif")), "photo metadata not removed");
      assert(d.place.catchment.operational_catchment === "Tywi", "catchment " + JSON.stringify(d.place));
      assert(errors.length === 0, "console errors: " + errors.join(" | "));
      void csrf;
      await ctx.close();
    });

    await test(`[${device}] location refused: must drop a pin; then sends with source "pin"`, async () => {
      const ctx = await newContext(browser, device); // no geolocation permission
      const page = await ctx.newPage();
      await page.goto(WEB + "/");
      await page.getByText("Drop a pin on the map to show where.").first().waitFor();
      await page.getByRole("button", { name: "Send report" }).click();
      const alert = page.getByRole("alert");
      await alert.getByText("Please add a location").waitFor();
      assert(await page.evaluate(() => document.activeElement.id) === "form-error", "error not focused");
      await page.locator("#map").click({ position: { x: 120, y: 100 } });
      assert(await page.locator(".pin-main").count() === 1, "pin not placed by tap");
      const [resp] = await Promise.all([
        page.waitForResponse((r) => new URL(r.url()).pathname === "/api/reports"),
        page.getByRole("button", { name: "Send report" }).click(),
      ]);
      assert(resp.status() === 201, "status " + resp.status());
      await adminApi(ctx.request);
      const d = await (await ctx.request.get(`${API}/api/admin/reports/${(await resp.json()).id}`)).json();
      assert(d.location.source === "pin", "source " + d.location.source);
      await ctx.close();
    });

    await test(`[${device}] no signal: report kept on the phone, restored after reload, sent once on retry`, async () => {
      const ctx = await newContext(browser, device, { geolocation: LLANDEILO, permissions: ["geolocation"] });
      const page = await ctx.newPage();
      await page.goto(WEB + "/");
      await page.getByText("about 12 m accurate").waitFor();
      await page.getByText("Water browner than normal").click();
      await page.locator("#photo-input").setInputFiles(PHOTO);
      await page.locator(".thumbs img").waitFor();
      await page.locator("#comments").fill("TEST DATA offline");
      await ctx.route(REPORTS_URL, (r) => r.abort("internetdisconnected"));
      await page.getByRole("button", { name: "Send report" }).click();
      await page.getByText("Not sent: weak or no signal.").waitFor();
      assert(await page.getByRole("button", { name: "Try again" }).isVisible(), "no Try again button");
      await page.screenshot({ path: path.join(SHOTS, `${tag}-4-no-signal.png`) });
      // close and reopen the page: everything should come back
      await page.reload();
      await page.getByText("We found an unsent report").waitFor();
      assert(await page.locator('input[value="A1"]').isChecked(), "sign not restored");
      assert(await page.locator("#comments").inputValue() === "TEST DATA offline", "comments not restored");
      assert(await page.locator(".thumbs img").count() === 1, "photo not restored");
      // first retry reaches the server but the answer is lost, second retry must not duplicate
      await ctx.unroute(REPORTS_URL);
      let firstId;
      await ctx.route(REPORTS_URL, async (r) => {
        const res = await r.fetch();
        firstId = (await res.json()).id;
        await r.abort("connectionreset");
      }, { times: 1 });
      await page.getByRole("button", { name: "Send report" }).click();
      await page.getByText("Not sent: weak or no signal.").waitFor();
      const [resp] = await Promise.all([
        page.waitForResponse((r) => new URL(r.url()).pathname === "/api/reports"),
        page.getByRole("button", { name: "Try again" }).click(),
      ]);
      assert(resp.status() === 200, "expected 200 (already received), got " + resp.status());
      assert((await resp.json()).id === firstId, "a duplicate report was created");
      await page.getByText("Thank you. Your report has been received.").waitFor();
      await page.reload();
      await page.getByRole("button", { name: "Send report" }).waitFor();
      assert(!(await page.getByText("We found an unsent report").isVisible()), "draft not cleared after success");
      await ctx.close();
    });

    await test(`[${device}] offline template opens and copies`, async () => {
      const ctx = await newContext(browser, device, { permissions: ["clipboard-read", "clipboard-write"] });
      const page = await ctx.newPage();
      await page.goto(WEB + "/");
      await page.getByRole("button", { name: "No signal? Copy the offline template" }).click();
      const dlg = page.getByRole("dialog");
      await dlg.getByText("SLURRY REPORT (Achub y Tywi)").waitFor();
      await dlg.getByRole("button", { name: "Copy text" }).click();
      await dlg.getByText("Copied").waitFor();
      await page.screenshot({ path: path.join(SHOTS, `${tag}-5-offline-template.png`) });
      await dlg.getByRole("button", { name: "Close" }).click();
      await ctx.close();
    });
  }

  await test("[Desktop] admin: log in, list, open report with photo, change status, summary, settings, export", async () => {
    const ctx = await newContext(browser, "Desktop Chrome", { viewport: { width: 1280, height: 900 } });
    const page = await ctx.newPage();
    const errors = trackErrors(page);
    await page.goto(WEB + "/admin/");
    await page.getByLabel("Username").fill("demo-admin");
    await page.getByLabel("Password").fill("wrong password");
    await page.getByRole("button", { name: "Log in" }).click();
    await page.getByText("Username or password not recognised.").waitFor();
    await page.getByLabel("Password").fill("demo password 123");
    await page.getByRole("button", { name: "Log in" }).click();
    await page.getByRole("heading", { name: "Reports" }).waitFor();
    const rows = await page.locator("tbody tr").count();
    assert(rows >= 6, "expected reports in list, got " + rows);
    await page.screenshot({ path: path.join(SHOTS, "admin-1-list.png") });
    // filter by sign
    await page.getByLabel("Sign").selectOption("B3");
    await page.getByRole("button", { name: "Apply" }).click();
    await page.waitForFunction(() => {
      const rows = [...document.querySelectorAll("tbody tr")];
      return rows.length >= 2 && rows.every((r) => r.cells[2].textContent.includes("B3"));
    });
    // export
    const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Export CSV" }).click()]);
    const csv = fs.readFileSync(await download.path(), "utf8");
    assert(csv.split("\n")[0].startsWith("id,reference,") && csv.includes("Contains OS data"), "csv content");
    assert(download.suggestedFilename().startsWith("slurry-reports-"), "file name " + download.suggestedFilename());
    // open a report
    await page.locator("tbody tr").first().click();
    await page.getByText("Afon Tywi").waitFor();
    await page.locator(".photos img").first().waitFor();
    await page.waitForFunction(() => { const i = document.querySelector(".photos img"); return i && i.complete && i.naturalWidth > 0; });
    await page.getByText("May be in a closed period").waitFor().catch(() => {});
    await page.getByLabel("Status").selectOption("reviewed");
    await page.getByText("Saved.").waitFor();
    await page.screenshot({ path: path.join(SHOTS, "admin-2-report.png"), fullPage: true });
    // summary
    await page.getByRole("link", { name: "Summary" }).click();
    await page.getByRole("heading", { name: "By sign" }).waitFor();
    await page.screenshot({ path: path.join(SHOTS, "admin-3-summary.png"), fullPage: true });
    // settings: closed periods are there, save works
    await page.getByRole("link", { name: "Settings" }).click();
    await page.getByRole("heading", { name: "Closed periods (reg. 18)" }).waitFor();
    assert(await page.locator('input[value="10-15"]').count() === 1, "closed period row missing");
    await page.getByRole("button", { name: "Save", exact: true }).first().click();
    await page.getByText("Saved.").waitFor();
    // add an admin
    const newName = `volunteer${Date.now() % 100000}`;
    await page.locator("#nu").fill(newName);
    await page.locator("#np").fill("a long enough password");
    await page.getByRole("button", { name: "Add admin" }).click();
    await page.getByRole("cell", { name: newName }).waitFor();
    await page.screenshot({ path: path.join(SHOTS, "admin-4-settings.png"), fullPage: true });
    // log out
    await page.getByRole("button", { name: "Log out" }).click();
    await page.getByRole("heading", { name: "Log in" }).waitFor();
    const real = errors.filter((e) => !e.includes("401"));  // the expected failed-login 401 is logged by the browser
    assert(real.length === 0, "console errors: " + real.join(" | "));
    await ctx.close();
  });

  await test("[Accessibility] axe WCAG 2.2 AA checks: form, error state, confirmation, template, admin pages", async () => {
    const ctx = await newContext(browser, "Pixel 7", { bypassCSP: true, geolocation: LLANDEILO, permissions: ["geolocation"] });
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    await page.getByText("about 12 m accurate").waitFor();
    await runAxe(page, "form");
    await page.getByRole("button", { name: "No signal? Copy the offline template" }).click();
    await runAxe(page, "template dialog");
    await page.getByRole("button", { name: "Close" }).click();
    await page.getByText("Slurry smell").click();
    await page.getByRole("button", { name: "Send report" }).click();
    await page.getByText("Thank you. Your report has been received.").waitFor();
    await runAxe(page, "confirmation");
    const admin = await ctx.newPage();
    await admin.setViewportSize({ width: 1280, height: 900 });
    await admin.goto(WEB + "/admin/");
    await admin.getByRole("heading", { name: "Log in" }).waitFor();
    await runAxe(admin, "admin login");
    await admin.getByLabel("Username").fill("demo-admin");
    await admin.getByLabel("Password").fill("demo password 123");
    await admin.getByRole("button", { name: "Log in" }).click();
    await admin.locator("tbody tr").first().waitFor();
    await runAxe(admin, "admin list");
    await admin.locator("tbody tr").first().click();
    await admin.getByText("Watercourse").waitFor();
    await runAxe(admin, "admin report");
    await admin.goto(WEB + "/admin/#summary");
    await admin.getByRole("heading", { name: "By sign" }).waitFor();
    await runAxe(admin, "admin summary");
    await admin.goto(WEB + "/admin/#settings");
    await admin.getByRole("heading", { name: "Admin accounts" }).waitFor();
    await runAxe(admin, "admin settings");
    await ctx.close();
  });

  await test("[Security] page security policy blocks injected scripts", async () => {
    const ctx = await newContext(browser, "Pixel 7");
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    const blocked = await page.evaluate(() => new Promise((resolve) => {
      document.addEventListener("securitypolicyviolation", () => resolve(true), { once: true });
      const s = document.createElement("script"); s.textContent = "window.__x = 1"; document.body.append(s);
      setTimeout(() => resolve(window.__x !== 1), 500);
    }));
    assert(blocked, "inline script was not blocked");
    await ctx.close();
  });

  await browser.close();
  console.log(results.join("\n"));
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
