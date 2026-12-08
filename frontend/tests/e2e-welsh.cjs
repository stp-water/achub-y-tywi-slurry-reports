// Welsh language browser tests (Chromium, Playwright). These check the switch and its
// plumbing, not the quality of the Welsh (drafted by Claude, to be checked by a Welsh speaker).
//
// Usage: node tests/e2e-welsh.cjs <axe.min.js> <out-dir>
// Needs the API on :8000 (test settings, local mail catcher, admin "demo-admin") and the
// frontend on :8080. Outside addresses go to a proxy that does not exist, so nothing
// leaves this computer (map tiles included).
const { chromium, devices } = require("playwright");
const fs = require("fs");
const path = require("path");

const WEB = "http://localhost:8080";
const API = "http://localhost:8000";
const LLANDEILO = { latitude: 51.8817, longitude: -3.9934, accuracy: 12 };
let passed = 0, failed = 0;
const results = [];
async function test(name, fn) {
  try { await fn(); passed++; results.push(`PASS  ${name}`); }
  catch (e) { failed++; results.push(`FAIL  ${name}\n      ${String(e.message).split("\n")[0]}`); }
}
function assert(cond, msg) { if (!cond) throw new Error(msg); }
const phone = (browser, locale, extra = {}) => browser.newContext({ ...devices["Pixel 7"], locale, timezoneId: "Europe/London",
  geolocation: LLANDEILO, permissions: ["geolocation"], ...extra });
const ready = (page) => page.locator("#send").waitFor({ state: "visible", timeout: 30000 });

async function main(browser, [AXE, OUT]) {
  fs.mkdirSync(OUT, { recursive: true });

  await test("English phone: English form with a 'Cymraeg' button", async () => {
    const ctx = await phone(browser, "en-GB");
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    await ready(page);
    assert(await page.getAttribute("html", "lang") === "en", "html lang is not en");
    const btn = page.locator("#lang-switch");
    assert(await btn.textContent() === "Cymraeg", "switch does not say Cymraeg");
    assert(await btn.getAttribute("lang") === "cy", "switch is not marked as Welsh for screen readers");
    assert(!(await page.textContent("body")).includes("[CY]"), "Welsh placeholders shown in English");
    await page.screenshot({ path: path.join(OUT, "welsh-1-english.png") });
    await ctx.close();
  });

  await test("Switch to Welsh keeps what was filled in, sends in Welsh, and is remembered", async () => {
    const ctx = await phone(browser, "en-GB");
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    await ready(page);
    await page.locator('input[name="signs"][value="A2"]').check();
    await page.fill("#comments", "TEST DATA welsh switch");
    await page.locator("#lang-switch").click();
    await page.waitForFunction(() => document.documentElement.lang === "cy" && !document.querySelector("#form-view").hidden);
    assert(await page.textContent(".topbar .title") === "Rhoi gwybod am lygredd slyri", "title not Welsh");
    assert(await page.textContent("#lang-switch") === "English", "switch does not say English");
    assert(await page.locator('input[name="signs"][value="A2"]').isChecked(), "ticked sign lost on switching");
    assert(await page.inputValue("#comments") === "TEST DATA welsh switch", "comment lost on switching");
    assert((await page.getAttribute("#nrw-link", "href")).endsWith("?lang=cy"), "NRW link not the Welsh page");
    assert(await page.textContent(".topbar .org") === "Achub y Tywi", "organisation name changed");
    await page.screenshot({ path: path.join(OUT, "welsh-2-welsh.png"), fullPage: true });

    const [resp] = await Promise.all([
      page.waitForResponse((r) => new URL(r.url()).pathname === "/api/reports"),
      page.locator("#send").click(),
    ]);
    assert(new URL(resp.url()).searchParams.get("lang") === "cy", "report not sent with lang=cy");
    assert(resp.status() === 201, "report not accepted: " + resp.status());
    await page.locator("#done-view").waitFor({ state: "visible" });
    assert((await page.textContent("#done-view")).includes("Diolch."), "confirmation not Welsh");

    await page.goto(WEB + "/?again");
    await ready(page);
    assert(await page.getAttribute("html", "lang") === "cy", "Welsh choice not remembered");
    await page.locator("#lang-switch").click();
    await page.waitForFunction(() => document.documentElement.lang === "en" && !document.querySelector("#form-view").hidden);
    assert(!(await page.textContent("body")).includes("[CY]"), "back to English still shows Welsh placeholders");
    await ctx.close();
  });

  await test("Welsh phone still opens in English; after choosing Welsh, error messages are Welsh", async () => {
    const ctx = await phone(browser, "cy-GB", { permissions: [] });  // location refused
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    await ready(page);
    assert(await page.getAttribute("html", "lang") === "en", "did not open in English");
    await page.locator("#lang-switch").click();
    await page.waitForFunction(() => document.documentElement.lang === "cy" && !document.querySelector("#form-view").hidden);
    await page.locator("#send").click();
    const msg = await page.locator("#form-error").textContent();
    assert(msg.startsWith("Ychwanegwch leoliad"), "error not Welsh: " + msg);
    await ctx.close();
  });

  await test("Welsh form: no accessibility violations (axe, WCAG 2.2 AA)", async () => {
    const ctx = await phone(browser, "en-GB", { bypassCSP: true });
    await ctx.addInitScript(() => localStorage.setItem("ayt-lang", "cy"));
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    await ready(page);
    assert(await page.getAttribute("html", "lang") === "cy", "not in Welsh");
    await page.addScriptTag({ path: AXE });
    const res = await page.evaluate(() => axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] }));
    assert(res.violations.length === 0, "violations: " + res.violations.map((v) => v.id).join(", "));
    await ctx.close();
  });

  await test("Admin area stays in English after choosing Welsh on the form", async () => {
    const ctx = await phone(browser, "en-GB");
    await ctx.addInitScript(() => localStorage.setItem("ayt-lang", "cy"));
    const page = await ctx.newPage();
    await page.goto(WEB + "/");
    await ready(page);
    await page.goto(WEB + "/admin/");
    await page.getByLabel("Username").fill("demo-admin");
    await page.getByLabel("Password").fill("demo password 123");
    await page.getByRole("button", { name: "Log in" }).click();
    await page.getByRole("link", { name: "Reports" }).first().waitFor();
    assert(await page.getAttribute("html", "lang") === "en", "admin not English");
    assert(!(await page.textContent("body")).includes("[CY]"), "admin shows Welsh placeholders");
    assert(!(await page.textContent("body")).includes("Mewngofnodwch"), "admin shows Welsh");
    await ctx.close();
  });
}

(async () => {
  const browser = await chromium.launch({ proxy: { server: "http://127.0.0.1:9", bypass: "localhost,127.0.0.1" } });
  try { await main(browser, process.argv.slice(2)); } finally { await browser.close(); }
  console.log(results.join("\n"));
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
