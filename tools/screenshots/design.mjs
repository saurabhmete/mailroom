// Design review shots: the demo account (tools/demo) on a phone and a desktop, light and dark.
//   env: BASE, USER, PASS, OUT (default /out), SET=phone-light,phone-dark,desktop-light,desktop-dark (default all)
import { chromium } from "playwright-core";

const { BASE, USER, PASS, OUT = "/out" } = process.env;
const SETS = {
  "phone-light": { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, colorScheme: "light" },
  "phone-dark": { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, colorScheme: "dark" },
  "desktop-light": { viewport: { width: 1280, height: 860 }, deviceScaleFactor: 1.5, colorScheme: "light" },
  "desktop-dark": { viewport: { width: 1280, height: 860 }, deviceScaleFactor: 1.5, colorScheme: "dark" },
};
const wanted = (process.env.SET ?? Object.keys(SETS).join(",")).split(",");
const browser = await chromium.launch({ executablePath: "/usr/bin/chromium-browser", args: ["--no-sandbox", `--unsafely-treat-insecure-origin-as-secure=${BASE}`] });
const problems = [];

for (const name of wanted) {
  const context = await browser.newContext(SETS[name]);
  const page = await context.newPage();
  page.on("console", (m) => ["error", "warning"].includes(m.type()) && !m.text().includes("401") && problems.push(`[${name}] ${m.text()}`));
  page.on("pageerror", (e) => problems.push(`[${name}] page error: ${e.message}`));
  const shot = async (file, full = false) => {
    await page.waitForTimeout(350);
    await page.screenshot({ path: `${OUT}/${name}-${file}.png`, fullPage: full });
  };
  await page.goto(`${BASE}/app/`);
  await page.getByRole("button", { name: "Sign in" }).waitFor();
  await shot("00-login");
  await page.getByLabel("Username").fill(USER);
  await page.getByLabel("Password").fill(PASS);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("heading", { name: "Inbox" }).waitFor();
  await shot("01-inbox");
  await page.goto(`${BASE}/app/due`);
  await page.getByRole("heading", { name: "Due" }).waitFor();
  await shot("02-due");
  await page.goto(`${BASE}/app/costs`);
  await page.getByRole("img").first().waitFor();
  await shot("03-costs", true);
  await page.goto(`${BASE}/app/alerts`);
  await page.getByRole("heading", { name: "Alerts" }).waitFor();
  await shot("04-alerts");
  await page.goto(`${BASE}/app/add`);
  await page.getByRole("heading", { name: /Add/ }).first().waitFor();
  await shot("05-add");
  await page.goto(`${BASE}/app/`);
  await page.getByRole("link", { name: /Landratsamt Musterkreis/ }).click();
  await page.getByRole("heading").first().waitFor();
  await page.waitForTimeout(800);
  await shot("06-review", true);
  await page.goto(`${BASE}/app/`);
  await page.getByRole("link", { name: /Stadtwerke Musterstadt GmbH/ }).first().click();
  await page.getByRole("heading").first().waitFor();
  await page.waitForTimeout(800);
  await shot("07-letter", true);
  await page.goto(`${BASE}/app/settings`);
  await page.getByRole("heading", { name: "Settings" }).waitFor();
  await shot("08-settings");
  await context.close();
}
await browser.close();
console.log(problems.length ? problems.join("\n") : "No console errors.");
