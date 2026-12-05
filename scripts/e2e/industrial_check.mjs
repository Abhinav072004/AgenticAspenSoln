// Phase 4 browser checks: multivariate monitoring, predictive maintenance, troubleshooting tree, mobile.
// Usage: BASE=http://localhost:3000 node industrial_check.mjs <outdir>
import { chromium } from "playwright-core";

const BASE = process.env.BASE || "http://localhost:3000";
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
  await page.goto(`${BASE}/register`);
  await page.fill("input[type=email]", `ind${Date.now()}@example.com`);
  await page.fill("input[type=password]", "Test-pass-12345");
  const name = page.locator("input[name=full_name], input[autocomplete=name]");
  if (await name.count()) await name.first().fill("Industrial Test");
  await page.click("button[type=submit]");
  await page.waitForURL(`${BASE}/app`, { timeout: 30000 });

  await page.goto(`${BASE}/app/industrial/monitoring`);
  await page.getByRole("button", { name: "Try demo data" }).click();
  await page.getByText("Contributing variables").waitFor({ timeout: 90000 });
  const body = await page.innerText("main");
  const events = Number(body.match(/Events \((\d+)\)/)?.[1] ?? 0);
  check("1 monitoring: demo data analyzed, events found", events >= 3, `events=${events}`);
  check("2 monitoring: T² and SPE charts with limits", (await page.locator(".recharts-reference-line").count()) >= 4);
  const evList = await page.locator("ul li button").allInnerTexts();
  check("3 monitoring: fault events point to fault sensors", evList.some((t) => /t_hot_out_c|pump_power_kw/.test(t)), evList.slice(0, 3).join(" | ").slice(0, 160));
  await page.screenshot({ path: `${OUT}/p4-01-monitoring.png`, fullPage: true });

  await page.goto(`${BASE}/app/industrial/maintenance`);
  await page.getByRole("button", { name: "Demo" }).click();
  await page.locator("#thr").waitFor();
  await page.waitForFunction(() => document.querySelector("#thr")?.value === "7.1");
  await page.getByRole("button", { name: "Estimate time to threshold" }).click();
  await page.getByText("Time to threshold", { exact: true }).waitFor({ timeout: 60000 });
  const m = await page.innerText("main");
  check("4 maintenance: time-to-threshold estimated with range", /days|h\b/.test(m) && /Range/.test(m), (m.match(/Time to threshold\s+([^\n]+)/)?.[1] ?? "").slice(0, 40));
  check("5 maintenance: labeled experimental, level shift found", /Experimental/.test(m) && /at 2026-04-05/.test(m));
  await page.screenshot({ path: `${OUT}/p4-02-maintenance.png`, fullPage: true });

  await page.goto(`${BASE}/app/industrial/troubleshooting?equipment=centrifugal_pump`);
  await page.getByRole("button", { name: /Centrifugal pump: low flow or head/ }).click();
  await page.getByRole("button", { name: "Yes" }).first().click();
  await page.getByRole("button", { name: "Yes" }).first().click();
  await page.getByText(/Likely: Cavitation/).waitFor({ timeout: 15000 });
  check("6 troubleshooting tree reaches a conclusion with calculator link", (await page.locator("a[href='/app/calculators/npsh_available']").count()) >= 1);
  await page.screenshot({ path: `${OUT}/p4-03-troubleshooting.png`, fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  for (const p of ["monitoring", "maintenance", "troubleshooting?equipment=distillation_column"]) {
    await page.goto(`${BASE}/app/industrial/${p}`);
    await page.waitForTimeout(1500);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    check(`7 mobile no overflow: ${p.split("?")[0]}`, !overflow);
  }
  await page.screenshot({ path: `${OUT}/p4-04-mobile.png`, fullPage: true });
} catch (e) {
  check("UNCAUGHT", false, String(e).slice(0, 300));
  await page.screenshot({ path: `${OUT}/p4-error.png` });
}
check("no client-side JS errors", errors.length === 0, errors.join(" | ").slice(0, 300));
await browser.close();
console.log(`\n${results.filter(Boolean).length}/${results.length} checks passed`);
process.exit(results.every(Boolean) ? 0 : 1);
