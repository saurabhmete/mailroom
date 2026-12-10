// Logs in to a running Mailroom and saves screenshots of the main screens, plus a report of anything the browser
// complained about (console errors, failed requests, Content-Security-Policy violations).
//   env: BASE, USER_OK, PASS_OK (a normal account), USER_TEMP, PASS_TEMP (an account that must change its password)
import { chromium } from "playwright-core";

const { BASE, USER_OK, PASS_OK, USER_TEMP, PASS_TEMP } = process.env;
const OUT = "/out";
const problems = [];
const browser = await chromium.launch({ executablePath: "/usr/bin/chromium-browser", args: ["--no-sandbox"] });

async function newPage(label, options) {
  const context = await browser.newContext(options);
  const page = await context.newPage();
  page.on("console", (m) => ["error", "warning"].includes(m.type()) && !m.text().includes("401 (Unauthorized)") && problems.push(`[${label}] console ${m.type()}: ${m.text()}`));
  page.on("pageerror", (e) => problems.push(`[${label}] page error: ${e.message}`));
  page.on("requestfailed", (r) => problems.push(`[${label}] request failed: ${r.url()} ${r.failure()?.errorText}`));
  page.on("response", (r) => r.status() >= 400 && r.status() !== 401 && problems.push(`[${label}] HTTP ${r.status()} ${r.url()}`));
  await page.addInitScript(() =>
    document.addEventListener("securitypolicyviolation", (e) => console.error(`CSP violation: ${e.violatedDirective} blocked ${e.blockedURI}`)),
  );
  return page;
}
const shot = (page, name) => page.screenshot({ path: `${OUT}/${name}.png` });
async function login(page, user, pass) {
  await page.goto(`${BASE}/app/`);
  await page.getByLabel("Username").fill(user);
  await page.getByLabel("Password").fill(pass);
  await page.getByRole("button", { name: "Sign in" }).click();
}

const phone = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true };

// 1. phone, light: login, wrong password, signed-in screens
let page = await newPage("phone", phone);
await page.goto(`${BASE}/app/`);
await page.getByRole("button", { name: "Sign in" }).waitFor();
await shot(page, "01-login-phone");
await page.getByLabel("Username").fill(USER_OK);
await page.getByLabel("Password").fill("definitely not the password");
await page.getByRole("button", { name: "Sign in" }).click();
await page.getByRole("alert").waitFor();
await shot(page, "02-login-error-phone");
await login(page, USER_OK, PASS_OK);
await page.getByRole("heading", { name: "Inbox" }).waitFor();
await shot(page, "03-inbox-phone");
await page.getByRole("link", { name: "Settings" }).click();
await page.getByRole("heading", { name: "Settings" }).waitFor();
await shot(page, "04-settings-phone");
await page.getByRole("link", { name: "Admin" }).click();
await shot(page, "05-admin-phone");
await page.getByRole("link", { name: "Settings" }).click();
await page.getByRole("link", { name: "Change password" }).click();
await shot(page, "06-change-password-phone");
await page.context().close();

// 2. phone, forced password change for a temporary password
page = await newPage("phone-temp", phone);
await login(page, USER_TEMP, PASS_TEMP);
await page.getByRole("heading", { name: "Choose your own password" }).waitFor();
await shot(page, "07-forced-change-phone");
await page.context().close();

// 3. desktop, light
page = await newPage("desktop", { viewport: { width: 1280, height: 800 } });
await login(page, USER_OK, PASS_OK);
await page.getByRole("heading", { name: "Inbox" }).waitFor();
await shot(page, "08-inbox-desktop");
await page.context().close();

// 4. phone, dark
page = await newPage("phone-dark", { ...phone, colorScheme: "dark" });
await page.goto(`${BASE}/app/`);
await page.getByRole("button", { name: "Sign in" }).waitFor();
await shot(page, "09-login-phone-dark");
await login(page, USER_OK, PASS_OK);
await page.getByRole("heading", { name: "Inbox" }).waitFor();
await shot(page, "10-inbox-phone-dark");
await page.context().close();

await browser.close();
console.log(problems.length ? `PROBLEMS (${problems.length}):\n${[...new Set(problems)].join("\n")}` : "No console errors, failed requests or CSP violations.");
