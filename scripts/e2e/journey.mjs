// End-to-end verification of the ASPEN.AI first user journey in a real browser.
// Usage: node e2e.mjs <fixtures/screenshot dir>   (BASE env var = frontend URL)
import { chromium } from "playwright-core";

const BASE = process.env.BASE || "http://localhost:3000";
const OUT = process.argv[2];
const CHROME = process.env.CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const results = [];
const check = (name, ok, extra = "") => {
  results.push({ name, ok });
  console.log(`${ok ? "PASS" : "FAIL"} ${name} ${extra}`);
};

const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const ctx = await browser.newContext({ viewport: { width: 1366, height: 860 } });
const page = await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
const email = `e2e${Date.now()}@example.com`;
const password = "Chem-Eng-2026";

try {
  await page.goto(BASE);
  check("1 landing opens", (await page.title()).includes("ASPEN.AI"));
  await page.screenshot({ path: `${OUT}/01-landing.png` });

  await page.goto(`${BASE}/register`);
  await page.fill("#full_name", "Abhi Test");
  await page.fill("#email", email);
  await page.fill("#password", password);
  await page.selectOption("#user_type", "researcher");
  await page.click("button[type=submit]");
  await page.waitForURL(`${BASE}/app`, { timeout: 15000 });
  await page.getByText("Welcome back, Abhi").waitFor();
  check("2 register + dashboard loads", true);
  await page.screenshot({ path: `${OUT}/02-dashboard.png` });

  await page.goto(`${BASE}/app/calculators/lmtd`);
  await page.getByText("Step-by-step solution").waitFor({ timeout: 15000 });
  const main = await page.innerText("main");
  check("3 LMTD calculator returns 69.521 K", main.includes("69.521"));
  await page.fill("input[aria-label='Calculation title']", "E-101 crude preheat");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await page.getByText("Saved to your calculations.").waitFor();
  check("4 calculation saved", true);
  await page.screenshot({ path: `${OUT}/03-calculator.png`, fullPage: true });

  await page.goto(`${BASE}/app/research`);
  await page.setInputFiles("input[type=file]", `${OUT}/paper.pdf`);
  await page.getByText("uploaded").waitFor({ timeout: 20000 });
  await page.waitForFunction(() => !document.querySelector("main").innerText.includes("processing"), null, { timeout: 30000 });
  const lib = await page.innerText("main");
  check("5 PDF uploaded and processed", lib.includes("Steam Gasification of Pine Sawdust") && !lib.includes("failed"));
  await page.fill("input[aria-label='Search documents']", "steam-to-biomass ratio");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await page.getByText(/· p\. 2/).first().waitFor({ timeout: 10000 });
  check("6 hybrid search finds page 2", true);
  await page.screenshot({ path: `${OUT}/04-research.png` });

  await page.getByRole("link", { name: /Steam Gasification of Pine Sawdust/ }).first().click();
  await page.getByText("Ask about this paper").click();
  await page.waitForURL(/copilot/);
  await page.fill("textarea[aria-label=Message]", "Answer in at most 4 short bullet points with citations: how do temperature and steam-to-biomass ratio affect hydrogen in this paper?");
  await page.keyboard.press("Enter");
  await page.getByText("Sources", { exact: true }).waitFor({ timeout: 295000 });
  const answer = await page.innerText("main");
  const chips = await page.locator("button", { hasText: /^S\d+$/ }).count();
  check("7 AI answer streamed with citations", chips > 0 && /p\. \d/.test(answer), `chips=${chips}`);
  await page.screenshot({ path: `${OUT}/05-grounded-answer.png`, fullPage: true });
  const convUrl = page.url();

  await page.getByRole("button", { name: "Log out" }).click();
  await page.waitForURL(/login/);
  await page.fill("#email", email);
  await page.fill("#password", password);
  await page.click("button[type=submit]");
  await page.waitForURL(`${BASE}/app`);
  await page.goto(`${BASE}/app/history`);
  await page.getByText("E-101 crude preheat").waitFor();
  const hist = await page.innerText("main");
  check("8 history persists after re-login", hist.includes("Research") && hist.includes("E-101"));
  await page.goto(convUrl);
  await page.getByText("Sources", { exact: true }).waitFor({ timeout: 15000 });
  check("9 conversation + citations reload", true);

  const docs = await page.evaluate(() => fetch("/api/documents").then((r) => r.json()));
  const ctx2 = await browser.newContext();
  const p2 = await ctx2.newPage();
  await p2.goto(BASE);
  const iso = await p2.evaluate(
    async ({ id, convUrl }) => {
      const h = { "Content-Type": "application/json", "X-Requested-With": "aspen" };
      await fetch("/api/auth/register", { method: "POST", headers: h, body: JSON.stringify({ email: `m${Date.now()}@example.com`, password: "Mallory-12345" }) });
      const cid = new URL(convUrl).searchParams.get("c");
      return [(await fetch(`/api/documents/${id}`)).status, (await fetch(`/api/conversations/${cid}`)).status, (await (await fetch("/api/documents")).json()).length];
    },
    { id: docs[0].id, convUrl },
  );
  check("10 data isolation (404/404/0)", iso[0] === 404 && iso[1] === 404 && iso[2] === 0, JSON.stringify(iso));

  const m = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, storageState: await ctx.storageState() });
  const mp = await m.newPage();
  await mp.goto(`${BASE}/app`);
  await mp.getByText("Welcome back").waitFor();
  const overflow = await mp.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  await mp.getByRole("button", { name: "Open menu" }).click();
  await mp.getByRole("link", { name: "Engineering Calculators" }).waitFor();
  await mp.screenshot({ path: `${OUT}/06-mobile-nav.png` });
  await mp.goto(`${BASE}/app/calculators/pipe_pressure_drop`);
  await mp.getByText("Step-by-step solution").waitFor();
  const overflow2 = await mp.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  await mp.screenshot({ path: `${OUT}/07-mobile-calc.png`, fullPage: true });
  check("11 mobile layout without horizontal overflow", !overflow && !overflow2, JSON.stringify([overflow, overflow2]));

  await page.goto(`${BASE}/app/calculators/reynolds`);
  await page.getByText("Step-by-step solution").waitFor();
  await page.fill("#rho", "-5");
  await page.getByRole("button", { name: "Calculate" }).click();
  await page.getByText(/Density ρ must be >/).waitFor();
  check("12 invalid input handled gracefully", true);

  await page.evaluate(() => localStorage.setItem("aspen-theme", "dark"));
  await page.goto(`${BASE}/app/industrial`);
  await page.setInputFiles("input[type=file]", `${OUT}/plant.csv`);
  await page.getByText("Descriptive statistics").waitFor({ timeout: 15000 });
  await page.screenshot({ path: `${OUT}/08-industrial-dark.png`, fullPage: true });
  check("13 process-data analytics renders (dark)", (await page.innerText("main")).includes("Flagged points"));
} catch (e) {
  check("UNCAUGHT", false, e.message.split("\n")[0]);
  await page.screenshot({ path: `${OUT}/error.png`, fullPage: true }).catch(() => {});
}
check("no client-side JS errors", errors.length === 0, errors.slice(0, 3).join(" | "));
await browser.close();
const failed = results.filter((r) => !r.ok).length;
console.log(`\n${results.length - failed}/${results.length} checks passed`);
process.exit(failed ? 1 : 0);
