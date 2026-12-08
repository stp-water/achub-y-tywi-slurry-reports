// Milestone 5 browser tests: weak signal, large and unusual photos, server errors,
// keyboard-only use, small screens, script injection, and an audit of every
// address the browser contacts. Chromium only (Playwright).
//
// Usage:
//   node tests/e2e-m5.cjs main <photo-12mp.jpg> <photo.heic> <not-a-photo.pdf> <axe.min.js> <out-dir>
//   node tests/e2e-m5.cjs spam <out-dir>     (API must run with the real default limit REPORT_RATE_LIMIT=5/600)
//
// Needs the API on :8000 (test settings, local mail catcher) and the frontend on :8080.
// The browser is given a proxy that does not exist for every address except this computer,
// so map tiles (and anything else outside) cannot be fetched and OpenStreetMap is never
// contacted. (Intercepting requests with Playwright instead would switch off the browser
// cache and make the repeat-visit timing wrong. An earlier version pointed the tile address
// at this computer, but a network proxy on the test machine bypassed that.)
// Serve the frontend with GitHub-Pages-like caching and compression for realistic timings.
const { chromium, devices } = require("playwright");
const fs = require("fs");
const path = require("path");

const MODE = process.argv[2];
const WEB = "http://localhost:8080";
const API = "http://localhost:8000";
// The form adds ?lang=en or ?lang=cy when sending, so match the address with or without it.
const REPORTS_URL = /\/api\/reports(\?.*)?$/;
const LLANDEILO = { latitude: 51.8817, longitude: -3.9934, accuracy: 12 };
// Chrome DevTools "Slow 3G" preset (devtools-frontend, front_end/core/sdk/NetworkManager.ts)
const SLOW_3G = { offline: false, downloadThroughput: 500 * 1000 / 8 * 0.8, uploadThroughput: 500 * 1000 / 8 * 0.8, latency: 400 * 5 };

let passed = 0, failed = 0;
const results = [], measurements = [];
const hostsSeen = new Map(); // host -> "contacted" | "intercepted (never left this computer)"
async function test(name, fn) {
  try { await fn(); passed++; results.push(`PASS  ${name}`); }
  catch (e) { failed++; results.push(`FAIL  ${name}\n      ${String(e.message).split("\n")[0]}`); }
}
function assert(cond, msg) { if (!cond) throw new Error(msg); }

async function newContext(browser, device, extra = {}) {
  const ctx = await browser.newContext({ ...devices[device], locale: "en-GB", timezoneId: "Europe/London", ...extra });
  // A host counts as "contacted" only if a request to it actually completed.
  ctx.on("requestfinished", (req) => { const host = new URL(req.url()).host; if (host) hostsSeen.set(host, "contacted"); });
  ctx.on("requestfailed", (req) => {
    const host = new URL(req.url()).host;
    if (host && hostsSeen.get(host) !== "contacted") hostsSeen.set(host, "blocked (never left this computer)");
  });
  return ctx;
}

async function adminLogin(request) {
  const r = await request.post(`${API}/api/admin/login`, { data: { username: "demo-admin", password: "demo password 123" } });
  assert(r.ok(), "admin login failed");
  return (await r.json()).csrf_token;
}

async function sendAndWait(page) {
  const t0 = Date.now();
  const [resp] = await Promise.all([
    page.waitForResponse((r) => new URL(r.url()).pathname === "/api/reports", { timeout: 180000 }),
    page.getByRole("button", { name: "Send report" }).click(),
  ]);
  return { resp, ms: Date.now() - t0 };
}

async function main(browser, [PHOTO12, HEIC, PDF, AXE, OUT]) {
  fs.mkdirSync(OUT, { recursive: true });

  await test("[Pixel 7, Slow 3G] first visit, repeat visit and sending a report with a 12 MP photo", async () => {
    const ctx = await newContext(browser, "Pixel 7", { geolocation: LLANDEILO, permissions: ["geolocation"] });
    const page = await ctx.newPage();
    const cdp = await ctx.newCDPSession(page);
    await cdp.send("Network.enable");
    await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
    await cdp.send("Network.emulateNetworkConditions", SLOW_3G);
    let t0 = Date.now();
    await page.goto(WEB + "/", { timeout: 120000, waitUntil: "commit" });
    await page.getByRole("button", { name: "Send report" }).waitFor({ timeout: 120000 });
    measurements.push(["Slow 3G: first visit, form ready to use (no cache)", Date.now() - t0]);
    await cdp.send("Network.setCacheDisabled", { cacheDisabled: false });
    t0 = Date.now();
    await page.goto(WEB + "/?again", { timeout: 120000, waitUntil: "commit" });
    await page.getByRole("button", { name: "Send report" }).waitFor({ timeout: 120000 });
    measurements.push(["Slow 3G: repeat visit, form ready to use (saved copy on the phone)", Date.now() - t0]);
    await page.getByText("about 12 m accurate").waitFor();
    await page.getByText("Slurry smell").click();
    t0 = Date.now();
    await page.locator("#photo-input").setInputFiles(PHOTO12);
    await page.locator(".thumbs img").waitFor();
    measurements.push(["Shrinking a 2.6 MB, 12 MP photo on the phone", Date.now() - t0]);
    await page.locator("#comments").fill("TEST DATA slow 3G");
    let uploadBytes = 0; // read the upload on its way out (added after the timings above, which need the cache)
    await page.route(REPORTS_URL, (r) => { uploadBytes = (r.request().postDataBuffer() || Buffer.alloc(0)).length; r.continue(); });
    const { resp, ms } = await sendAndWait(page);
    assert(resp.status() === 201, "status " + resp.status());
    await page.getByText("Thank you. Your report has been received.").waitFor();
    measurements.push(["Slow 3G: sending the report with one photo", ms]);
    measurements.push([`Upload size after shrinking (original 2.6 MB): ${(uploadBytes / 1024).toFixed(0)} KB`, null]);
    assert(uploadBytes > 0 && uploadBytes < 1024 * 1024, "upload not shrunk: " + uploadBytes);
    await page.screenshot({ path: path.join(OUT, "m5-slow3g-confirmation.png") });
    await ctx.close();
  });

  await test("[Pixel 7] 12 MP photo: location metadata removed before it leaves the phone", async () => {
    const ctx = await newContext(browser, "Pixel 7", { geolocation: LLANDEILO, permissions: ["geolocation"] });
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    await page.getByText("about 12 m accurate").waitFor();
    await page.locator("#photo-input").setInputFiles(PHOTO12);
    await page.locator(".thumbs img").waitFor();
    let body = Buffer.alloc(0);
    await page.route(REPORTS_URL, (r) => { body = r.request().postDataBuffer() || body; r.continue(); });
    const { resp } = await sendAndWait(page);
    assert(resp.status() === 201, "status " + resp.status());
    assert(body.length > 0, "upload body not captured");
    assert(!body.includes(Buffer.from("TestCam")) && !body.includes(Buffer.from("Exif")), "photo metadata was sent from the phone");
    await ctx.close();
  });

  await test("[Pixel 7] iPhone HEIC photo the browser cannot shrink is still sent and stored as JPEG", async () => {
    const ctx = await newContext(browser, "Pixel 7", { geolocation: LLANDEILO, permissions: ["geolocation"] });
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(WEB + "/");
    await page.getByText("about 12 m accurate").waitFor();
    await page.locator("#photo-input").setInputFiles(HEIC);
    await page.locator(".thumbs li").waitFor();
    const { resp } = await sendAndWait(page);
    assert(resp.status() === 201, "status " + resp.status() + " " + (await resp.text()));
    const id = (await resp.json()).id;
    await adminLogin(ctx.request);
    const d = await (await ctx.request.get(`${API}/api/admin/reports/${id}`)).json();
    assert(d.photos.length === 1 && Math.max(d.photos[0].width, d.photos[0].height) === 1600, "photo " + JSON.stringify(d.photos));
    assert(errors.length === 0, "page errors: " + errors.join(" | "));
    await ctx.close();
  });

  await test("[Pixel 7] a file that is not a photo gives a clear message and the report can still be fixed and sent", async () => {
    const ctx = await newContext(browser, "Pixel 7", { geolocation: LLANDEILO, permissions: ["geolocation"] });
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    await page.getByText("about 12 m accurate").waitFor();
    await page.locator("#photo-input").setInputFiles(PDF);
    await page.locator(".thumbs li").waitFor();
    const first = await sendAndWait(page);
    assert(first.resp.status() === 400, "expected 400, got " + first.resp.status());
    await page.getByRole("alert").getByText("not a photo we can accept").waitFor();
    await page.getByRole("button", { name: /Remove photo 1/ }).click();
    const second = await sendAndWait(page);
    assert(second.resp.status() === 201, "fixed report not accepted: " + second.resp.status());
    await ctx.close();
  });

  await test("[iPhone 13] server error (503) keeps the report on the phone and Try again works", async () => {
    const ctx = await newContext(browser, "iPhone 13", { geolocation: LLANDEILO, permissions: ["geolocation"] });
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    await page.getByText("about 12 m accurate").waitFor();
    await page.getByText("Water browner than normal").click();
    await page.locator("#comments").fill("TEST DATA 503");
    await ctx.route(REPORTS_URL, (r) => r.fulfill({ status: 503, body: "Service Unavailable" }), { times: 1 });
    await page.getByRole("button", { name: "Send report" }).click();
    await page.getByText("Not sent: weak or no signal.").waitFor();
    await page.screenshot({ path: path.join(OUT, "m5-server-error.png") });
    const [resp] = await Promise.all([
      page.waitForResponse((r) => new URL(r.url()).pathname === "/api/reports"),
      page.getByRole("button", { name: "Try again" }).click(),
    ]);
    assert(resp.status() === 201, "retry status " + resp.status());
    await page.getByText("Thank you. Your report has been received.").waitFor();
    await ctx.close();
  });

  await test("[iPhone 13] tapping Send twice quickly creates only one report", async () => {
    const ctx = await newContext(browser, "iPhone 13", { geolocation: LLANDEILO, permissions: ["geolocation"] });
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    await page.getByText("about 12 m accurate").waitFor();
    await page.locator("#comments").fill("TEST DATA double tap");
    let posts = 0;
    page.on("request", (r) => { if (new URL(r.url()).pathname === "/api/reports" && r.method() === "POST") posts++; });
    await page.getByRole("button", { name: "Send report" }).dblclick();
    await page.getByText("Thank you. Your report has been received.").waitFor();
    await page.waitForTimeout(500);
    assert(posts === 1, `${posts} reports sent`);
    await ctx.close();
  });

  await test("[Desktop, keyboard only, location refused] report can be completed without a mouse", async () => {
    const ctx = await newContext(browser, "Desktop Chrome");
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    await page.getByText("Drop a pin on the map to show where.").first().waitFor();
    // Tab to the map, move it with arrow keys, then use the centre button
    let guard = 0;
    while (!(await page.evaluate(() => document.activeElement && document.activeElement.id === "map")) && guard++ < 40) await page.keyboard.press("Tab");
    assert(guard < 40, "map cannot be reached with Tab");
    const before = await page.evaluate(() => window.scrollY);
    await page.keyboard.press("ArrowUp");
    await page.keyboard.press("ArrowLeft");
    void before;
    guard = 0;
    while (!(await page.evaluate(() => document.activeElement && document.activeElement.id === "pin-centre")) && guard++ < 10) await page.keyboard.press("Tab");
    assert(guard < 10, "'Put pin at map centre' cannot be reached with Tab");
    await page.keyboard.press("Enter");
    await page.getByText("Pin placed on the map.").waitFor();
    // add the orange spreading-site pin and place it with the keyboard too
    await page.keyboard.press("Tab"); // toggle-site
    await page.keyboard.press("Enter");
    await page.keyboard.press("Tab"); // site-centre
    assert(await page.evaluate(() => document.activeElement.id) === "site-centre", "orange pin button not reachable");
    await page.keyboard.press("Enter");
    // tick a sign with the keyboard
    const sign = page.locator('input[name="signs"][value="A3"]');
    await sign.focus();
    await page.keyboard.press("Space");
    assert(await sign.isChecked(), "sign not ticked with Space");
    // focus must always be visible
    const outline = await page.evaluate(() => { const s = getComputedStyle(document.activeElement); return s.outlineStyle !== "none" || s.boxShadow !== "none"; });
    assert(outline, "no visible focus indicator on a sign box");
    await page.locator("#send").focus();
    const [resp] = await Promise.all([
      page.waitForResponse((r) => new URL(r.url()).pathname === "/api/reports"),
      page.keyboard.press("Enter"),
    ]);
    assert(resp.status() === 201, "status " + resp.status());
    const id = (await resp.json()).id;
    await adminLogin(ctx.request);
    const d = await (await ctx.request.get(`${API}/api/admin/reports/${id}`)).json();
    assert(d.location.source === "pin" && d.site_location, "location " + JSON.stringify([d.location, d.site_location]));
    assert(d.signs.some((s) => s.code === "A3"), "sign missing");
    await ctx.close();
  });

  await test("[320 px wide, WCAG 1.4.10 Reflow] form, error and confirmation fit without sideways scrolling", async () => {
    const ctx = await newContext(browser, "Desktop Chrome", { viewport: { width: 320, height: 640 }, geolocation: LLANDEILO, permissions: ["geolocation"] });
    const page = await ctx.newPage();
    const overflow = () => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    await page.goto(WEB + "/");
    await page.getByText("about 12 m accurate").waitFor();
    await page.getByRole("button", { name: "Also mark where spreading is" }).click();
    assert(await overflow() <= 0, "form scrolls sideways by " + (await overflow()) + " px");
    await page.screenshot({ path: path.join(OUT, "m5-320px-form.png"), fullPage: true });
    await page.getByRole("button", { name: "No signal? Copy the offline template" }).click();
    assert(await overflow() <= 0, "template scrolls sideways");
    await page.getByRole("button", { name: "Close" }).click();
    await sendAndWait(page);
    await page.getByText("Thank you. Your report has been received.").waitFor();
    assert(await overflow() <= 0, "confirmation scrolls sideways");
    await ctx.close();
  });

  await test("[Accessibility] axe WCAG 2.2 AA on the form with the new map buttons and orange pin", async () => {
    const ctx = await newContext(browser, "Pixel 7", { bypassCSP: true }); // lets the axe checker script run
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    await page.getByRole("button", { name: "Put pin at map centre" }).click();
    await page.getByRole("button", { name: "Also mark where spreading is" }).click();
    await page.addScriptTag({ path: AXE });
    const r = await page.evaluate(async () => await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] } }));
    const v = r.violations.map((x) => `${x.id}: ${x.help}`);
    assert(v.length === 0, v.join(" | "));
    await ctx.close();
  });

  await test("[Desktop admin] script and HTML in a report are shown as plain text and never run", async () => {
    const ctx = await newContext(browser, "Desktop Chrome", { geolocation: LLANDEILO, permissions: ["geolocation"] });
    const evil = `TEST DATA <script>window.__xss=1</script><img src=x onerror="window.__xss=2"> =HYPERLINK("http://x")`;
    const form = { report: JSON.stringify({ client_submission_id: crypto.randomUUID(), comments: evil,
      location: { lat: 51.8817, lng: -3.9934, source: "pin" } }) };
    const created = await ctx.request.post(`${API}/api/reports`, { multipart: form });
    assert(created.status() === 201, "report not created " + created.status());
    const id = (await created.json()).id;
    const page = await ctx.newPage();
    let dialogs = 0;
    page.on("dialog", (d) => { dialogs++; d.dismiss(); });
    await page.goto(WEB + "/admin/");
    await page.getByLabel("Username").fill("demo-admin");
    await page.getByLabel("Password").fill("demo password 123");
    await page.getByRole("button", { name: "Log in" }).click();
    await page.locator("table").first().waitFor();
    await page.goto(`${WEB}/admin/#report/${id}`);
    await page.getByText("<script>window.__xss=1</script>", { exact: false }).first().waitFor();
    assert(await page.evaluate(() => window.__xss) === undefined, "injected script ran");
    assert(await page.locator("img[src='x']").count() === 0, "injected HTML became a real element");
    assert(dialogs === 0, "a dialog opened");
    await page.screenshot({ path: path.join(OUT, "m5-admin-injection-as-text.png") });
    await ctx.close();
  });

  await test("[Audit] the only addresses the browser contacted were this computer's test servers", async () => {
    const contacted = [...hostsSeen].filter(([, how]) => how === "contacted").map(([h]) => h);
    const allowed = ["localhost:8080", "localhost:8000"];
    const others = contacted.filter((h) => !allowed.includes(h));
    assert(others.length === 0, "contacted outside hosts: " + others.join(", "));
  });
}

async function spam(browser, [OUT]) {
  fs.mkdirSync(OUT, { recursive: true });
  await test("[Pixel 7, real default limit 5 per 10 min] 6th report from one connection is refused with a readable message", async () => {
    const ctx = await newContext(browser, "Pixel 7", { geolocation: LLANDEILO, permissions: ["geolocation"] });
    const statuses = [];
    for (let i = 0; i < 5; i++) {
      const r = await ctx.request.post(`${API}/api/reports`, { multipart: { report: JSON.stringify({
        client_submission_id: crypto.randomUUID(), comments: "TEST DATA spam " + i, location: { lat: 51.8817, lng: -3.9934, source: "pin" } }) } });
      statuses.push(r.status());
    }
    assert(statuses.every((s) => s === 201), "first five: " + statuses.join());
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    await page.getByText("about 12 m accurate").waitFor();
    await page.locator("#comments").fill("TEST DATA spam 6");
    const { resp } = await sendAndWait(page);
    assert(resp.status() === 429, "6th: " + resp.status());
    const retry = Number(resp.headers()["retry-after"]);
    assert(retry > 0 && retry <= 600, "Retry-After " + retry);
    const alertText = await page.getByRole("alert").innerText();
    assert(/too many|try again later|wait/i.test(alertText), "message: " + alertText);
    measurements.push([`Message shown: "${alertText.trim()}" (Retry-After ${retry} s)`, null]);
    await page.screenshot({ path: path.join(OUT, "m5-rate-limit.png") });
    await ctx.close();
  });
}

(async () => {
  const browser = await chromium.launch({ proxy: { server: "http://127.0.0.1:9", bypass: "localhost,127.0.0.1" } });
  if (MODE === "main") await main(browser, process.argv.slice(3));
  else if (MODE === "spam") await spam(browser, process.argv.slice(3));
  else { console.error("mode must be 'main' or 'spam'"); process.exit(2); }
  await browser.close();
  console.log(results.join("\n"));
  if (measurements.length) {
    console.log("\nMeasurements:");
    for (const [label, ms] of measurements) console.log(`  ${label}${ms === null ? "" : `: ${(ms / 1000).toFixed(1)} s`}`);
  }
  if (hostsSeen.size) {
    console.log("\nAddresses the browser asked for:");
    for (const [h, how] of hostsSeen) console.log(`  ${h}: ${how}`);
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
