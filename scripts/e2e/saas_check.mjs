// Phase 6 checks: plan & usage card, API key create -> use from a script -> revoke, admin page gating.
// Usage: BASE=<web url> API=<api url> node saas_check.mjs <outdir> [admin-email admin-password]
// The admin part runs only when an admin account is passed (make one with ADMIN_EMAILS or role='admin').
import { chromium } from "playwright-core";

const BASE = process.env.BASE || "http://localhost:3000";
const API = (process.env.API || "http://localhost:8000").replace(/\/$/, "");
const OUT = process.argv[2] || ".";
const [ADMIN_EMAIL, ADMIN_PASSWORD] = process.argv.slice(3);
const CHROME = process.env.CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const results = [];
const check = (name, ok, extra = "") => {
  results.push(ok);
  console.log(`${ok ? "PASS" : "FAIL"} ${name} ${extra}`);
};

const browser = await chromium.launch({ executablePath: CHROME });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
try {
  await page.goto(`${BASE}/register`);
  await page.fill("input[type=email]", `saasui${Date.now()}@example.com`);
  await page.fill("input[type=password]", "Test-pass-12345");
  const name = page.locator("input[name=full_name], input[autocomplete=name]");
  if (await name.count()) await name.first().fill("SaaS Test");
  await page.click("button[type=submit]");
  await page.waitForURL(`${BASE}/app`, { timeout: 30000 });
  check("1 regular user has no Admin link", (await page.getByRole("link", { name: "Admin" }).count()) === 0);

  await page.goto(`${BASE}/app/settings`);
  await page.getByText("Plan & usage").waitFor({ timeout: 20000 });
  const body = await page.innerText("main");
  check("2 plan card shows Free plan and limits", /Free/.test(body) && /AI requests/.test(body) && /\/ 50/.test(body));

  await page.fill("input[aria-label='API key name']", "e2e script");
  await page.getByRole("button", { name: "Create" }).click();
  const keyEl = page.locator("code[aria-label='New API key']");
  await keyEl.waitFor({ timeout: 20000 });
  const key = (await keyEl.innerText()).trim();
  check("3 key is shown once with ak_ prefix", key.startsWith("ak_"));

  const me = await fetch(`${API}/api/auth/me`, { headers: { Authorization: `Bearer ${key}` } });
  const meJson = me.ok ? await me.json() : {};
  check("4 key authenticates a script against the API", me.status === 200 && /^saasui/.test(meJson.email || ""), String(me.status));
  const proj = await fetch(`${API}/api/projects`, { method: "POST", headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" }, body: JSON.stringify({ name: "Created by API key" }) });
  check("5 key can write (POST without CSRF header)", proj.status === 201, String(proj.status));
  const esc = await fetch(`${API}/api/account/api-keys`, { method: "POST", headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" }, body: JSON.stringify({ name: "x" }) });
  check("6 key cannot mint keys", esc.status === 403, String(esc.status));
  const adm = await fetch(`${API}/api/admin/overview`, { headers: { Authorization: `Bearer ${key}` } });
  check("7 key cannot reach admin", adm.status === 403, String(adm.status));

  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Revoke e2e script" }).click();
  await page.getByText("No API keys.").waitFor({ timeout: 20000 });
  const after = await fetch(`${API}/api/auth/me`, { headers: { Authorization: `Bearer ${key}` } });
  check("8 revoked key stops working", after.status === 401, String(after.status));

  await page.goto(`${BASE}/app/admin`);
  await page.getByText("Admins only").waitFor({ timeout: 20000 });
  check("9 admin page refuses a regular user", true);
  await page.screenshot({ path: `${OUT}/saas-01-settings.png`, fullPage: true });

  if (ADMIN_EMAIL) {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const ap = await ctx.newPage();
    ap.on("pageerror", (e) => errors.push(String(e)));
    await ap.goto(`${BASE}/login`);
    await ap.fill("input[type=email]", ADMIN_EMAIL);
    await ap.fill("input[type=password]", ADMIN_PASSWORD);
    await ap.click("button[type=submit]");
    await ap.waitForURL(`${BASE}/app`, { timeout: 30000 });
    await ap.getByRole("link", { name: "Admin" }).click();
    await ap.getByText("Requests per day").waitFor({ timeout: 30000 });
    const ab = await ap.innerText("main");
    check("10 admin sees overview, models and users", /Users \(\d+\)/.test(ab) && /Models/.test(ab));
    await ap.fill("input[aria-label='Search users']", "saasui");
    await ap.press("input[aria-label='Search users']", "Enter");
    await ap.waitForFunction(() => /Users \(1\)/.test(document.querySelector("main")?.innerText || ""), null, { timeout: 20000 });
    const sel = ap.locator("select[aria-label^='Plan for saasui']");
    await sel.selectOption("pro");
    await ap.waitForTimeout(1500);
    // the regular user's own session (same-origin /api proxy) now reports the Pro plan
    const plan = await page.evaluate(async () => (await (await fetch("/api/account/plan")).json()).plan?.key).catch(() => null);
    check("11 admin plan change applies to the user", plan === "pro", String(plan));
    await ap.setViewportSize({ width: 390, height: 844 });
    await ap.waitForTimeout(400);
    check("12 admin page: no horizontal overflow on mobile", !(await ap.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)));
    await ap.screenshot({ path: `${OUT}/saas-02-admin.png`, fullPage: true });
  }
} catch (e) {
  check("UNCAUGHT", false, String(e).slice(0, 300));
  await page.screenshot({ path: `${OUT}/saas-error.png` });
}
check("no client-side JS errors", errors.length === 0, errors.join(" | ").slice(0, 300));
await browser.close();
console.log(`\n${results.filter(Boolean).length}/${results.length} checks passed`);
process.exit(results.every(Boolean) ? 0 : 1);
