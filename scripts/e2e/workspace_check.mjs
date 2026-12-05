// Phase 3 browser checks: calculator charts, sensitivity sweep, print report, unit converter, mobile.
// Usage: BASE=http://localhost:3000 node workspace_check.mjs <outdir>
import { writeFileSync } from "node:fs";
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
  const email = `ws${Date.now()}@example.com`;
  await page.goto(`${BASE}/register`);
  await page.fill("input[type=email]", email);
  await page.fill("input[type=password]", "Test-pass-12345");
  const name = page.locator("input[name=full_name], input[autocomplete=name]");
  if (await name.count()) await name.first().fill("Workspace Test");
  await page.click("button[type=submit]");
  await page.waitForURL(`${BASE}/app`, { timeout: 30000 });

  await page.goto(`${BASE}/app/calculators`);
  await page.getByText(/\d+ calculators/).waitFor({ timeout: 30000 });
  const count = Number((await page.getByText(/\d+ calculators/).innerText()).match(/\d+/)[0]);
  check("1 calculator directory lists the expanded library", count >= 30, `count=${count}`);

  await page.goto(`${BASE}/app/calculators/mccabe_thiele`);
  await page.getByText("McCabe–Thiele diagram").waitFor({ timeout: 30000 });
  const lines = await page.locator(".recharts-line").count();
  check("2 McCabe–Thiele diagram renders all series", lines >= 6, `lines=${lines}`);
  const stages = await page.locator("text=Theoretical stages (incl. reboiler)").first().locator("xpath=..").innerText();
  check("3 stage count shown", /13\.2/.test(stages), stages.replace(/\s+/g, " ").slice(0, 80));
  await page.screenshot({ path: `${OUT}/p3-01-mccabe.png`, fullPage: true });

  await page.getByRole("button", { name: "Show data" }).first().click();
  check("4 chart data table view", (await page.locator("figure table").count()) >= 5);
  await page.getByRole("button", { name: "Show chart" }).first().click();

  await page.selectOption("#sweep-vary", "r_factor");
  await page.fill("#sweep-from", "1.1");
  await page.fill("#sweep-to", "3");
  await page.getByRole("button", { name: "Run sensitivity" }).click();
  await page.locator("#sweep-out").waitFor({ timeout: 30000 });
  const sweepLines = await page.locator("figure").filter({ hasText: "vs R / R_min" }).locator(".recharts-line-curve").count();
  check("5 sensitivity sweep plots stages vs R/Rmin", sweepLines === 1);
  await page.locator("figure").filter({ hasText: "vs R / R_min" }).scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${OUT}/p3-02-sweep.png` });

  await page.emulateMedia({ media: "print" });
  const navHidden = await page.evaluate(() => {
    const aside = document.querySelector("aside");
    return !aside || getComputedStyle(aside).display === "none";
  });
  check("6 print layout hides navigation", navHidden);
  await page.pdf?.({ path: `${OUT}/p3-report.pdf` }).catch(() => {});
  await page.emulateMedia({ media: "screen" });

  await page.goto(`${BASE}/app/calculators/peng_robinson`);
  await page.getByText("Compressibility factor Z").first().waitFor({ timeout: 30000 });
  await page.selectOption("#component", "n_butane");
  await page.fill("#t", "76.85");
  await page.fill("#p", "20");
  await page.getByRole("button", { name: "Calculate" }).click();
  await page.getByText("liquid-like").first().waitFor({ timeout: 15000 });
  check("7 Peng–Robinson: n-butane at 350 K, 20 bar is liquid", true);

  await page.goto(`${BASE}/app/calculators/units`);
  await page.locator("#cat").waitFor({ timeout: 30000 });
  await page.selectOption("#cat", "Temperature");
  await page.fill("#val", "100");
  await page.selectOption("#from", "degC");
  await page.selectOption("#to", "degF");
  await page.getByText(/^212\s*°F$/).first().waitFor({ timeout: 15000 }).catch(() => {});
  const big = await page.locator(".bg-accent-soft p").first().innerText();
  check("8 unit converter: 100 °C = 212 °F", /212/.test(big), big);
  await page.screenshot({ path: `${OUT}/p3-03-units.png` });

  const rep = [
    " BLOCK:  B1       MODEL: MIXER",
    " BLOCK:  B2       MODEL: FLASH2",
    "  ** WARNING",
    "     FLASH CALCULATIONS ARE NEAR THE CRITICAL POINT",
    "",
    " STREAM ID                  1          2          3          4          5",
    " FROM :                     ----       ----       B1         B2         B2",
    " TO   :                     B1         B1         B2         ----       ----",
    " TOTAL FLOW:",
    "   KG/HR                    1221.2     540.46     1761.6     372.39     1300.0",
    " STATE VARIABLES:",
    "   TEMP   C                 25.0000    60.0000    35.0000    80.0000    80.0000",
    "   PRES   BAR               1.01325    1.01325    1.01325    1.00000    1.00000",
    "   VFRAC                    0.0        0.0        0.0        1.00000    0.0",
    "",
  ].join("\n");
  writeFileSync(`${OUT}/case.rep`, rep);
  await page.goto(`${BASE}/app/simulation/results`);
  await page.setInputFiles("input[type=file]", `${OUT}/case.rep`);
  await page.getByText("Mass balance by block (kg/h)").waitFor({ timeout: 30000 });
  const body = await page.innerText("main");
  check("10 simulation report: blocks, warning and B2 imbalance flagged", /FLASH2/.test(body) && /CRITICAL POINT/.test(body) && /B2: Mass balance around the block/.test(body));
  await page.screenshot({ path: `${OUT}/p3-05-simresults.png`, fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${BASE}/app/calculators/mccabe_thiele`);
  await page.getByText("McCabe–Thiele diagram").waitFor({ timeout: 30000 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  check("9 mobile: no horizontal overflow on calculator with chart", !overflow);
  await page.screenshot({ path: `${OUT}/p3-04-mobile.png`, fullPage: true });
} catch (e) {
  check("UNCAUGHT", false, String(e).slice(0, 300));
  await page.screenshot({ path: `${OUT}/p3-error.png` });
}
check("no client-side JS errors", errors.length === 0, errors.join(" | ").slice(0, 300));
await browser.close();
console.log(`\n${results.filter(Boolean).length}/${results.length} checks passed`);
process.exit(results.every(Boolean) ? 0 : 1);
