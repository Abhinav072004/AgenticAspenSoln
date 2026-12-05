// Sketch-to-simulation browser checks: upload images/cs1.png, real vision + text models, review tables,
// switch simulator (deterministic regenerate), edit JSON, download, mobile layout.
// Usage: BASE=http://localhost:3000 node sketch_check.mjs <outdir>   (needs SKETCH_VISION_MODEL on the server)
import { chromium } from "playwright-core";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.BASE || "http://localhost:3000";
const OUT = process.argv[2] || ".";
const CHROME = process.env.CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const IMAGE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../images/cs1.png");
const results = [];
const check = (name, ok, extra = "") => {
  results.push(ok);
  console.log(`${ok ? "PASS" : "FAIL"} ${name} ${extra}`);
};

const browser = await chromium.launch({ executablePath: CHROME });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
try {
  await page.goto(`${BASE}/register`);
  await page.fill("input[type=email]", `sketchui${Date.now()}@example.com`);
  await page.fill("input[type=password]", "Test-pass-12345");
  const name = page.locator("input[name=full_name], input[autocomplete=name]");
  if (await name.count()) await name.first().fill("Sketch Test");
  await page.click("button[type=submit]");
  await page.waitForURL(`${BASE}/app`, { timeout: 30000 });

  await page.goto(`${BASE}/app/simulation`);
  await page.getByRole("link", { name: "Sketch to simulation" }).click();
  await page.waitForURL(`${BASE}/app/simulation/sketch`);
  check("1 tab navigates to the sketch page", true);

  await page.setInputFiles("input[aria-label='Flowsheet image']", IMAGE);
  await page.getByRole("button", { name: "Generate flowsheet" }).click();
  const script = page.locator("pre[aria-label='Generated script']");
  await script.waitFor({ timeout: 180000 });
  const body = await page.innerText("main");
  const text = await script.innerText();
  check("2 vision + extraction produced units", /pump/.test(body) && /separator/.test(body), "");
  check("3 HYSYS script uses the helper API", /HYSYS\.Application/.test(text) && /add_unit\(/.test(text) && /connect_outlet\(/.test(text));
  check("4 components resolved from catalog", /H2O/.test(text) || /n-Heptane/.test(text));
  await page.screenshot({ path: `${OUT}/sk-01-result.png`, fullPage: true });

  await page.selectOption("select[aria-label='Script simulator']", "aspenplus");
  await page.waitForFunction(() => /Apwn\.Document/.test(document.querySelector("pre[aria-label='Generated script']")?.textContent || ""), null, { timeout: 30000 });
  check("5 switch to Aspen Plus regenerates without AI", /_aspenplus\.py/.test(await page.innerText("main")));

  const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download .py" }).click()]);
  check("6 download .py", dl.suggestedFilename().endsWith("_aspenplus.py"), dl.suggestedFilename());

  await page.getByRole("button", { name: "Edit flowsheet" }).click();
  const ta = page.locator("textarea[aria-label='Flowsheet JSON']");
  const fs = JSON.parse(await ta.inputValue());
  fs.units.push({ id: "X-9", name: "Mystery", kind: "warp_core" });
  await ta.fill(JSON.stringify(fs));
  await page.getByRole("button", { name: "Regenerate script" }).click();
  const flagged = await page
    .waitForFunction(() => /unsupported kind for 'X-9'/.test(document.querySelector("pre[aria-label='Generated script']")?.textContent || ""), null, { timeout: 30000 })
    .then(() => true, () => false);
  check("7 edited flowsheet regenerates and flags unsupported kind", flagged && /warp_core/.test(await page.innerText("main")));

  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(500);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  check("8 mobile: no horizontal page overflow", !overflow);
  await page.screenshot({ path: `${OUT}/sk-02-mobile.png`, fullPage: true });
} catch (e) {
  check("UNCAUGHT", false, String(e).slice(0, 300));
  await page.screenshot({ path: `${OUT}/sk-error.png` });
}
check("no client-side JS errors", errors.length === 0, errors.join(" | ").slice(0, 300));
await browser.close();
console.log(`\n${results.filter(Boolean).length}/${results.length} checks passed`);
process.exit(results.every(Boolean) ? 0 : 1);
