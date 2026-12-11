// Logs in to a running Mailroom and saves screenshots of the main screens, plus a report of anything the browser
// complained about (console errors, failed requests, Content-Security-Policy violations).
//   env: BASE, USER_OK, PASS_OK (a normal account), USER_TEMP, PASS_TEMP (an account that must change its password)
import { chromium } from "playwright-core";

const { BASE, USER_OK, PASS_OK, USER_TEMP, PASS_TEMP, FIXTURES, ONLY } = process.env; // ONLY=desktop-review runs just that part
const OUT = "/out";
const problems = [];
let quiet = false; // true while a scenario deliberately breaks the network
// Service workers need a secure page; this lets the plain-http test address count as one (a normal browser would not).
const browser = await chromium.launch({
  executablePath: "/usr/bin/chromium-browser",
  args: ["--no-sandbox", `--unsafely-treat-insecure-origin-as-secure=${BASE}`],
});

async function newPage(label, options) {
  const context = await browser.newContext(options);
  const page = await context.newPage();
  page.on("console", (m) => !quiet && ["error", "warning"].includes(m.type()) && !m.text().includes("401 (Unauthorized)") && problems.push(`[${label}] console ${m.type()}: ${m.text()}`));
  page.on("pageerror", (e) => !quiet && problems.push(`[${label}] page error: ${e.message}`));
  page.on("requestfailed", (r) => !quiet && problems.push(`[${label}] request failed: ${r.url()} ${r.failure()?.errorText}`));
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


// 5. the letters: inbox, a letter, the add-letter flow end to end (needs FIXTURES = folder of sample letters)
if (FIXTURES && !ONLY) {
  page = await newPage("phone-letters", phone);
  await login(page, USER_OK, PASS_OK);
  await page.getByRole("heading", { name: "Inbox" }).waitFor();
  await page.waitForLoadState("networkidle");
  await shot(page, "11-inbox-letters-phone");
  await page.getByRole("tab", { name: /Needs review/ }).click();
  await page.waitForLoadState("networkidle");
  await shot(page, "12-inbox-needs-review-phone");
  await page.getByRole("tab", { name: "All" }).click();
  await page.locator("ul a").first().click();
  await page.getByRole("heading", { level: 1 }).waitFor();
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: `${OUT}/13-letter-detail-phone.png`, fullPage: true });

  await page.getByRole("link", { name: "Add", exact: true }).click();
  await page.getByRole("heading", { name: "Add a letter" }).waitFor();
  await shot(page, "14-add-empty-phone");
  await page.getByTestId("gallery-input").setInputFiles([
    `${FIXTURES}/clean/L11_nebenkosten_2seiten_p1.png`, // a PNG: goes through the in-browser canvas shrink
    `${FIXTURES}/L11_nebenkosten_2seiten_p2.jpg`,
  ]);
  await page.getByAltText("Page 2").waitFor();
  await page.screenshot({ path: `${OUT}/15-add-two-pages-phone.png`, fullPage: true });
  await page.getByRole("checkbox", { name: /test data/ }).check();
  await page.getByRole("button", { name: /Send letter/ }).click();
  await page.getByRole("link", { name: /Inbox/ }).waitFor({ timeout: 60000 }); // we are on the letter screen
  await shot(page, "16-letter-reading-phone");
  await page.getByText("Summary", { exact: true }).waitFor({ timeout: 150000 });
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: `${OUT}/17-letter-read-phone.png`, fullPage: true });

  // a letter NOT marked as test data: this server must refuse to send it to the model, and say so
  await page.goto(`${BASE}/app/add`);
  await page.getByTestId("gallery-input").setInputFiles([`${FIXTURES}/L08_bank_info_keine_frist.jpg`]);
  await page.getByAltText("Page 1").waitFor();
  await shot(page, "18-add-real-letter-warning-phone");
  await page.getByRole("button", { name: /Send letter/ }).click();
  await page.getByText(/could not be read/).waitFor({ timeout: 90000 });
  await page.waitForLoadState("networkidle");
  await shot(page, "19-letter-failed-phone");
  await page.context().close();

  page = await newPage("desktop-letters", { viewport: { width: 1280, height: 900 } });
  await login(page, USER_OK, PASS_OK);
  await page.getByRole("heading", { name: "Inbox" }).waitFor();
  await page.waitForLoadState("networkidle");
  await shot(page, "20-inbox-letters-desktop");
  await page.context().close();
}

// 6. the review screen, end to end with the real model: upload, check, see the engine's verdict, confirm
if (FIXTURES && !ONLY) {
  const phoneReview = await newPage("phone-review", phone);
  await login(phoneReview, USER_OK, PASS_OK);
  await phoneReview.getByRole("heading", { name: "Inbox" }).waitFor();
  await phoneReview.goto(`${BASE}/app/add`);
  await phoneReview.getByTestId("gallery-input").setInputFiles([`${FIXTURES}/H02_abrechnung_lastschrift.jpg`]);
  await phoneReview.getByAltText("Page 1").waitFor();
  await phoneReview.getByRole("checkbox", { name: /test data/ }).check();
  await phoneReview.getByRole("button", { name: /Send letter/ }).click();
  await phoneReview.getByText(/Check each value against the letter/).waitFor({ timeout: 180000 });
  await phoneReview.waitForLoadState("networkidle");
  await shot(phoneReview, "21-review-top-phone");
  await phoneReview.getByText("Deadlines", { exact: true }).scrollIntoViewIfNeeded();
  await phoneReview.getByText(/automatic debit/).waitFor({ timeout: 15000 });
  await phoneReview.screenshot({ path: `${OUT}/22-review-deadline-warning-phone.png`, fullPage: true });
  await phoneReview.getByRole("button", { name: /Show on page 1/ }).first().click();
  await phoneReview.getByRole("dialog").waitFor();
  await shot(phoneReview, "23-review-page-sheet-phone");
  await phoneReview.getByRole("button", { name: "Close" }).click();
  await phoneReview.getByLabel("Summary").fill("Edited by a person during the check.");
  await shot(phoneReview, "24-review-edited-phone");
  await phoneReview.getByRole("button", { name: "Save and confirm" }).click();
  await phoneReview.getByRole("button", { name: "Reopen to edit" }).waitFor({ timeout: 30000 });
  await phoneReview.waitForLoadState("networkidle");
  await phoneReview.screenshot({ path: `${OUT}/25-confirmed-phone.png`, fullPage: true });
  const arm = phoneReview.getByRole("button", { name: "Remind me anyway" }).first();
  if (await arm.count()) {
    await arm.click();
    await phoneReview.getByText("Reminders are on.").waitFor();
    await phoneReview.screenshot({ path: `${OUT}/26-confirmed-armed-phone.png`, fullPage: true });
  }
  await phoneReview.context().close();

  await runDesktopReview();
}
if (FIXTURES && ONLY === "desktop-review") await runDesktopReview();

async function runDesktopReview() {
  const deskReview = await newPage("desktop-review", { viewport: { width: 1280, height: 900 } });
  await login(deskReview, USER_OK, PASS_OK);
  await deskReview.getByRole("heading", { name: "Inbox" }).waitFor(); // sign-in must finish before navigating away
  await deskReview.goto(`${BASE}/app/add`);
  await deskReview.getByTestId("gallery-input").setInputFiles([
    `${FIXTURES}/L11_nebenkosten_2seiten_p1.jpg`,
    `${FIXTURES}/L11_nebenkosten_2seiten_p2.jpg`,
  ]);
  await deskReview.getByAltText("Page 2").waitFor();
  await deskReview.getByRole("checkbox", { name: /test data/ }).check();
  await deskReview.getByRole("button", { name: /Send letter/ }).click();
  await deskReview.getByText(/Check each value against the letter/).waitFor({ timeout: 180000 });
  await deskReview.waitForLoadState("networkidle");
  await shot(deskReview, "27-review-desktop");
  await deskReview.getByRole("button", { name: "Show on page 2" }).first().click();
  await deskReview.waitForTimeout(500);
  await shot(deskReview, "28-review-desktop-page2");
  await deskReview.context().close();
}

// 7. due, alerts, settings, admin, and the installable-app behaviour (ONLY=f456; data is seeded straight into the database)
if (ONLY === "f456") {
  const checks = [];
  const check = (name, ok, detail = "") => checks.push(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? "  (" + detail + ")" : ""}`);
  page = await newPage("f456", phone);
  await login(page, USER_OK, PASS_OK);
  await page.getByRole("heading", { name: "Inbox" }).waitFor();
  await page.getByRole("link", { name: "Due" }).click();
  await page.getByRole("heading", { name: "Due" }).waitFor();
  await page.getByText("Overdue", { exact: true }).waitFor();
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: `${OUT}/30-due-phone.png`, fullPage: true });
  await page.getByRole("link", { name: /Alerts/ }).click();
  await page.getByRole("heading", { name: "Alerts" }).waitFor();
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: `${OUT}/31-alerts-phone.png`, fullPage: true });
  await page.getByRole("button", { name: /Payment deadline/ }).first().click();
  await page.getByRole("button", { name: "Reopen to edit" }).waitFor();
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: `${OUT}/32-letter-confirmed-phone.png`, fullPage: true });
  await page.getByRole("link", { name: /Settings/ }).click();
  await page.getByRole("heading", { name: "Settings" }).waitFor();
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: `${OUT}/33-settings-phone.png`, fullPage: true });
  await page.getByRole("link", { name: "Admin" }).click();
  await page.getByRole("button", { name: "Add a person" }).waitFor();
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: `${OUT}/34-admin-people-phone.png`, fullPage: true });
  await page.getByRole("tab", { name: "Activity" }).click();
  await page.getByText("Signed in").first().waitFor();
  await page.screenshot({ path: `${OUT}/35-admin-activity-phone.png`, fullPage: true });

  // --- the installable app ---
  const swState = await page.evaluate(async () => {
    const reg = await navigator.serviceWorker.ready;
    return reg.active?.state;
  });
  check("service worker registered and active", swState === "activated", String(swState));
  const manifestName = await page.evaluate(() => fetch("/app/manifest.webmanifest").then((r) => r.json()).then((m) => m.name));
  check("manifest is reachable and valid JSON", manifestName === "Mailroom", manifestName);
  const cached = await page.evaluate(async () => {
    const urls = [];
    for (const name of await caches.keys()) for (const req of await (await caches.open(name)).keys()) urls.push(new URL(req.url).pathname);
    return urls;
  });
  check("the app shell and assets are cached", cached.some((u) => u === "/app/") && cached.some((u) => u.startsWith("/app/assets/")), `${cached.length} entries`);
  const leaked = cached.filter((u) => !u.startsWith("/app/") && !u.startsWith("/shared/"));
  check("NOTHING from the API is cached (private letters)", leaked.length === 0, leaked.join(", ") || "none");

  quiet = true; // the next part deliberately cuts the network
  await page.context().setOffline(true);
  await page.reload();
  const offlineScreen = await page.getByRole("heading", { name: /Can.t reach Mailroom/ }).waitFor({ timeout: 15000 }).then(() => true).catch(() => false);
  check("the app opens with no connection (shell from the cache) and says it cannot reach the server", offlineScreen);
  check("it does NOT send an offline person to the sign-in screen", (await page.getByRole("button", { name: "Sign in" }).count()) === 0);
  await page.screenshot({ path: `${OUT}/36-offline-phone.png` });
  await page.context().setOffline(false);
  quiet = false;
  await page.reload();
  await page.getByRole("navigation", { name: "Main" }).waitFor();

  const shareResult = await page.evaluate(async () => {
    const blob = await (await fetch("/app/icons/icon-192.png")).blob();
    const form = new FormData();
    form.append("photos", new File([blob], "shared.png", { type: "image/png" }));
    const response = await fetch("/app/share", { method: "POST", body: form });
    await response.text(); // read it to the end, so nothing is left in flight when we navigate away
    return new URL(response.url).pathname + new URL(response.url).search;
  });
  check("a shared photo is caught by the worker and redirected to Add", shareResult === "/app/add?shared=1", shareResult);
  await page.goto(`${BASE}/app/add?shared=1`);
  await page.getByAltText("Page 1").waitFor({ timeout: 15000 });
  check("the shared photo appears as page 1 on the Add screen", true);
  await page.screenshot({ path: `${OUT}/37-shared-into-add-phone.png` });
  const leftover = await page.evaluate(async () => (await (await caches.open("shared-photos")).keys()).length);
  check("the shared photo is removed from the cache once read", leftover === 0, `${leftover} left`);
  await page.context().close();

  page = await newPage("f456-desktop", { viewport: { width: 1280, height: 900 } });
  await login(page, USER_OK, PASS_OK);
  await page.getByRole("heading", { name: "Inbox" }).waitFor();
  await page.getByRole("link", { name: "Due" }).click();
  await page.getByText("Overdue", { exact: true }).waitFor();
  await page.waitForLoadState("networkidle");
  await shot(page, "38-due-desktop");
  await page.context().close();
  console.log("CHECKS\n" + checks.join("\n"));
}

// 8. cost history (ONLY=costs; USER_OK must already own confirmed utility statements)
if (ONLY === "costs") {
  page = await newPage("costs", phone);
  await login(page, USER_OK, PASS_OK);
  await page.getByRole("heading", { name: "Inbox" }).waitFor();
  await page.getByRole("link", { name: "Costs" }).click();
  await page.getByRole("heading", { name: "Costs", exact: true }).waitFor();
  await page.getByRole("img", { name: /per year/ }).waitFor();
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: `${OUT}/40-costs-phone.png`, fullPage: true });
  await page.getByRole("button", { name: "Heating", exact: true }).click();
  await page.getByRole("button", { name: "By month" }).click();
  await page.getByRole("img", { name: /Heating per month/ }).waitFor();
  await page.waitForLoadState("networkidle");
  await page.screenshot({ path: `${OUT}/41-costs-heating-monthly-phone.png`, fullPage: true });
  await page.context().close();
  const desk = await newPage("costs-desktop", { viewport: { width: 1280, height: 800 } });
  await login(desk, USER_OK, PASS_OK);
  await desk.getByRole("link", { name: "Costs" }).click();
  await desk.getByRole("img", { name: /per year/ }).waitFor();
  await desk.waitForLoadState("networkidle");
  await shot(desk, "42-costs-desktop");
  await desk.context().close();
}

await browser.close();
console.log(problems.length ? `PROBLEMS (${problems.length}):\n${[...new Set(problems)].join("\n")}` : "No console errors, failed requests or CSP violations.");
