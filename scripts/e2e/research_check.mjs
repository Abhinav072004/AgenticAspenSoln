// Visual + functional check of Phase 2 pages: comparison table, evidence highlight, review mode.
// Usage: BASE=http://localhost:3010 EMAIL=... PASSWORD=... node research_check.mjs <outdir>
import { chromium } from "playwright-core";

const BASE = process.env.BASE || "http://localhost:3010";
const OUT = process.argv[2] || ".";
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
  await page.goto(`${BASE}/login`);
  await page.fill("input[type=email]", process.env.EMAIL);
  await page.fill("input[type=password]", process.env.PASSWORD);
  await page.click("button[type=submit]");
  await page.waitForURL(`${BASE}/app`, { timeout: 30000 });

  await page.goto(`${BASE}/app/research`);
  await page.getByText(/Library \(\d+\)/).waitFor({ timeout: 30000 });
  const boxes = page.locator("main input[type=checkbox]");
  const n = Math.min(await boxes.count(), 10);
  for (let i = 0; i < n; i++) await boxes.nth(i).check();
  await page.getByRole("link", { name: /Compare \d+ papers/ }).click();
  await page.waitForURL(/\/app\/research\/compare\?/);
  const compareUrl = page.url();
  await page.locator("tbody tr").nth(n - 1).waitFor({ timeout: 30000 });
  await page.locator("tbody").getByText(/\d+\/\d+ verified/).first().waitFor({ timeout: 30000 });
  const rows = await page.locator("tbody tr").count();
  check("1 comparison table renders all papers", rows === n, `rows=${rows}`);
  const headers = await page.locator("thead th").allInnerTexts();
  check("2 parameter columns with canonical units", headers.some((h) => /Temperature/i.test(h) && h.includes("°C")) && headers.some((h) => /Tar/i.test(h)), headers.length);
  const pageLinks = await page.locator("tbody a[href*='hl=']").count();
  check("3 every value links to its page", pageLinks > n * 10, `links=${pageLinks}`);
  await page.screenshot({ path: `${OUT}/p2-01-compare.png` });

  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "CSV" }).click()]);
  check("4 CSV export downloads", (await dl.suggestedFilename()).endsWith(".csv"));

  const first = page.locator("tbody a[href*='hl=']").first();
  const href = await first.getAttribute("href");
  await first.click();
  await page.waitForURL(/\/app\/research\/[0-9a-f-]+\?page=/);
  await page.locator("mark").first().waitFor({ timeout: 20000 });
  check("5 evidence quote highlighted on the cited page", (await page.locator("mark").count()) > 0, href.slice(0, 60));
  await page.screenshot({ path: `${OUT}/p2-02-evidence.png` });

  await page.goBack();
  await page.waitForURL(/\/app\/research\/compare\?/);
  await page.getByRole("link", { name: /Draft literature review/ }).click();
  await page.waitForURL(/\/app\/copilot/);
  await page.getByText("Sources", { exact: true }).waitFor({ timeout: 240000 });
  const body = await page.innerText("main");
  const chips = await page.locator("main button.align-super").count();
  check("6 literature review drafts with citations", chips >= 3 && /gap/i.test(body), `chips=${chips}`);
  await page.screenshot({ path: `${OUT}/p2-03-review.png`, fullPage: false });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(compareUrl);
  await page.locator("tbody tr").first().waitFor({ timeout: 30000 });
  await page.screenshot({ path: `${OUT}/p2-04-mobile.png` });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  check("7 mobile: no page-level horizontal overflow", !overflow);
} catch (e) {
  check("UNCAUGHT", false, String(e).slice(0, 300));
  await page.screenshot({ path: `${OUT}/p2-error.png` });
}
check("no client-side JS errors", errors.length === 0, errors.join(" | ").slice(0, 300));
await browser.close();
console.log(`\n${results.filter(Boolean).length}/${results.length} checks passed`);
process.exit(results.every(Boolean) ? 0 : 1);
