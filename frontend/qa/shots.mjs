// Visual QA harness — screenshots every phase at desktop + mobile widths.
// The /api/v1/rulings route is MOCKED here only as a Playwright test fixture,
// so we can render the reviewing/result screens without a live backend.
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const BASE = process.env.QA_BASE_URL ?? "http://localhost:3000";
const AUTH_ONLY = process.env.QA_AUTH_ONLY === "true";
const OUT = "qa-shots";
mkdirSync(OUT, { recursive: true });

const ILLEGAL = {
  ruling: "Illegal",
  call: "Traveling violation",
  explanation:
    "Once a player gathers the ball they get two steps. A third step before releasing the ball is a travel.",
  review_reason: null,
  rule_number: "Rule 10",
  section: "Section XIII — Traveling",
  penalty: "Loss of possession; ball awarded to the opposing team.",
  assumptions: ["The player had already gathered the ball before the first step"],
  missing_information: [],
  citations: [
    { title: "NBA Rule 10 — Traveling", source_url: "https://official.nba.com/rulebook/" },
  ],
};

const INSUFFICIENT = {
  ruling: "Insufficient information",
  call: null,
  explanation:
    "Whether this is a charge or block depends on the defender's position and timing.",
  review_reason: "deterministic_fallback_no_match",
  rule_number: null,
  section: null,
  penalty: null,
  assumptions: [],
  missing_information: [
    "Was the defender's torso set before contact?",
    "Was the defender inside the restricted area?",
  ],
  citations: [],
};

const VIEWPORTS = [
  { name: "desktop", width: 1280, height: 900 },
  { name: "mobile", width: 390, height: 844 },
];

async function shoot(page, label) {
  await page.waitForTimeout(400); // let fonts/anim settle
  await page.screenshot({ path: `${OUT}/${label}.png`, fullPage: true });
  console.log("shot:", label);
}

const browser = await chromium.launch();

for (const vp of VIEWPORTS) {
  const ctx = await browser.newContext({ viewport: { width: vp.width, height: vp.height } });
  const page = await ctx.newPage();

  // Authentication screen
  await page.goto(`${BASE}/sign-in`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Sign in" }).waitFor();
  const authOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  );
  if (authOverflow) throw new Error(`${vp.name} auth page has horizontal overflow`);
  await shoot(page, `${vp.name}-0-sign-in`);

  if (AUTH_ONLY) {
    await ctx.close();
    continue;
  }

  // 1. Input screen
  await page.goto(BASE, { waitUntil: "networkidle" });
  await shoot(page, `${vp.name}-1-input`);

  // 2. Result — Illegal
  await page.route("**/api/v1/rulings", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(ILLEGAL) });
  });
  await page.fill("#play", "A player gathers, takes three steps, then shoots.");
  await page.click("text=Official Review");
  await page.waitForSelector("text=Call on the floor");
  await shoot(page, `${vp.name}-2-result-illegal`);

  // 3. Result — Insufficient information
  await page.click("text=Review another play");
  await page.unroute("**/api/v1/rulings");
  await page.route("**/api/v1/rulings", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(INSUFFICIENT) });
  });
  await page.fill("#play", "A defender and shooter collide near the rim.");
  await page.click("text=Official Review");
  await page.waitForSelector("text=Need more to make the call");
  await shoot(page, `${vp.name}-3-result-insufficient`);

  // 4. Error screen
  await page.click("text=Review another play");
  await page.unroute("**/api/v1/rulings");
  await page.route("**/api/v1/rulings", (route) => route.abort());
  await page.fill("#play", "Some play that will fail.");
  await page.click("text=Official Review");
  await page.waitForSelector("text=Review unavailable");
  await shoot(page, `${vp.name}-4-error`);

  await ctx.close();
}

await browser.close();
console.log("done");
