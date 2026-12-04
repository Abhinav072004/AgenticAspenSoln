// Phase 5 browser checks: agent run with tool timeline, grounded answer, persistence, history routing, mobile.
// Usage: BASE=http://localhost:3000 node agents_check.mjs <outdir>   (needs a configured LLM on the server)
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
  await page.fill("input[type=email]", `agentui${Date.now()}@example.com`);
  await page.fill("input[type=password]", "Test-pass-12345");
  const name = page.locator("input[name=full_name], input[autocomplete=name]");
  if (await name.count()) await name.first().fill("Agent Test");
  await page.click("button[type=submit]");
  await page.waitForURL(`${BASE}/app`, { timeout: 30000 });

  await page.goto(`${BASE}/app/agents`);
  await page.fill("textarea[aria-label='Agent task']", "Counter-current heat exchanger: hot side cools from 150 to 90 °C, cold side heats from 30 to 70 °C. What is the LMTD?");
  await page.getByRole("button", { name: "Run" }).click();
  await page.getByText(/traces back to your question or a tool result|were not produced by a tool/).waitFor({ timeout: 240000 });
  const body = await page.innerText("main");
  check("1 agent ran the LMTD calculator (timeline)", /run_calculator/.test(body) && /lmtd/.test(body));
  check("2 answer contains the deterministic LMTD (69.5 K)", /69\.5/.test(body));
  check("3 numbers grounded in tool results", /traces back to your question or a tool result/.test(body));
  await page.waitForURL(/\/app\/agents\?c=/, { timeout: 15000 });
  await page.screenshot({ path: `${OUT}/p5-01-agent.png`, fullPage: true });

  const url = page.url();
  await page.reload();
  await page.getByText(/69\.5/).first().waitFor({ timeout: 20000 });
  check("4 run persisted and reloads with trace", (await page.locator("ol li").count()) >= 1);

  await page.goto(`${BASE}/app/history`);
  const link = page.locator(`a[href^='/app/agents?c=']`).first();
  await link.waitFor({ timeout: 20000 });
  check("5 history links agent runs to the Agents page", (await link.getAttribute("href")).startsWith("/app/agents?c="));

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(url);
  await page.getByText(/69\.5/).first().waitFor({ timeout: 20000 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  check("6 mobile: no horizontal overflow", !overflow);
  await page.screenshot({ path: `${OUT}/p5-02-mobile.png`, fullPage: true });
} catch (e) {
  check("UNCAUGHT", false, String(e).slice(0, 300));
  await page.screenshot({ path: `${OUT}/p5-error.png` });
}
check("no client-side JS errors", errors.length === 0, errors.join(" | ").slice(0, 300));
await browser.close();
console.log(`\n${results.filter(Boolean).length}/${results.length} checks passed`);
process.exit(results.every(Boolean) ? 0 : 1);
