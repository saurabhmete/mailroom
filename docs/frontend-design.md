# Frontend design note

Status: **draft for discussion** (2026-12-10). Nothing here is built. Items marked **DECIDE** have a recommended default.

## 1. What it has to do

The people using it are family members on **phones first**. The jobs, in order of how often they happen:

1. **Photograph a letter** (one or several pages) and send it. This is the main reason to open the app.
2. **Check what the model read**: see the page next to the extracted facts, fix mistakes, confirm.
3. **See what is due**: open deadlines, soonest first; mark done or dismiss.
4. **See notifications** (reminders are delivered in the app; there is no push channel, decision 012).
5. Housekeeping: change password; for admins, manage people and look at the audit log.

Later (M4): cost history charts.

## 2. Stack **DECIDE**

| | A. React + TypeScript + Vite (single-page app) | B. Server-rendered Jinja + HTMX/Alpine (like Hisab) |
|---|---|---|
| How it works | The browser loads a static JS app that talks to the API we already built | The server returns finished HTML pages; small scripts add interactivity |
| Fit with what exists | Uses the API as it is; the OpenAPI schema generates a typed client | Needs HTML routes next to the JSON API (a second set of endpoints), or the page code calls the same service layer |
| Review screen (page image beside an editable form, jump to a page from a quote) | Natural: client-side state | Doable, more round trips and fiddly partial updates |
| Phone camera + client-side image shrinking before upload | Easy (Canvas) | Easy too (a small script) |
| Installable app, share-sheet "send to Mailroom" (PWA) | Yes | Yes |
| Tooling | Node build (in Docker, not on the Pi), npm dependencies, CI step | None: Python only |
| Testing | Vitest + Testing Library; optional Playwright | pytest only |
| Who can maintain it | Needs JS/TS knowledge | You already know this pattern from Hisab |
| Portfolio value | A real API-first product with a typed client | Less to show |

**Recommendation: A**, because the API-first design is already paid for, the review screen is the heart of the product and benefits from client state, and it keeps the backend a clean, testable service. The cost is a JS toolchain. If you would rather keep everything in Python and maintain it like Hisab, B is a legitimate choice and I would build it with the same service layer.

Within A: **React 18 + TypeScript + Vite**, TanStack Query for server state (caching, polling), React Router, Tailwind CSS for styling, a generated API client (`openapi-typescript` plus `openapi-fetch`) so a backend change that breaks the UI fails the TypeScript build.

## 3. How it is served

The built files are static. FastAPI serves them from the **same origin** as the API (one container, one Funnel URL). That keeps cookies simple, needs no CORS, and the `Origin` check already passes.

Route collision: the API lives at `/documents/...`, which a browser address bar would also hit. Rather than rewrite ~350 test URLs by moving the API under `/api`, the app is served under **`/app/`** (`https://host:10000/app/documents/<id>`) and `/` redirects there. (Moving the API to `/api` later is a mechanical change if you prefer it.)

- `/app/assets/*`: hashed filenames, `Cache-Control: public, max-age=31536000, immutable`.
- `/app/index.html` and the fallback for any other `/app/...` path: `no-cache`, so a new version is picked up at once.
- **Content-Security-Policy** on the app pages: `default-src 'self'; script-src 'self'; img-src 'self' blob: data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`. Because we ship all the code ourselves, scripts can be restricted to our own origin, which closes a whole class of injection bugs. `/docs` (Swagger loads from a CDN) is exempt, and should be switched off in the public deployment once the app exists.
- A multi-stage Dockerfile: a `node:22-alpine` stage builds the app, the Python image copies only the finished files. Node never runs on the Pi at runtime.

## 4. Screens and flows

Phone: bottom navigation (Inbox, Add, Due, Alerts). Desktop: a sidebar.

- **Login**, and a forced **change password** screen when `must_change_password` is set (the API already answers 403 `password_change_required`).
- **Inbox**: letters newest first, filter chips by status (needs review, processing, failed, confirmed). Each row: thumbnail, sender, type, date, status. A badge on "needs review".
- **Add letter**: take or choose photos (`<input type="file" accept="image/*" capture="environment" multiple>`), reorder and delete pages, shrink each photo in the browser to about 2400 px (phone photos are 4-12 MB), a "this is test data" switch (the safety rule from decision 010), upload with a progress bar, then a status view that polls while the letter is `uploaded` or `processing`.
- **Review** (the core screen): page viewer (zoom, switch pages) beside the extracted facts. Every value shows its **quote** and page; tapping a quote jumps to that page. Editable fields grouped by document type; deadlines listed with the engine's warnings spelled out ("looks like a direct debit, no reminders armed") and an "arm reminders anyway" action. Buttons: Save, Confirm, Reopen, Retry (failed), Delete.
- **Due**: open deadlines soonest first, with the days left, kind, source letter, done / dismiss / reopen.
- **Alerts**: notifications, unread first, mark read; a bell badge refreshed every minute and when the tab regains focus.
- **Settings**: change password, sign out.
- **Admin** (admins only): people (create with a temporary password shown once, role, deactivate, reset password, delete with typed confirmation), audit log, system status.

## 5. API changes this needs

1. **Thumbnails**: `GET /documents/{id}/pages/{n}/thumbnail` (small cached JPEG), so the inbox does not download full photos.
2. **Serving the app** with the cache headers and CSP above, including the `/app/` fallback.
3. **Typed review form**: the schema for `Extraction` is already in OpenAPI through `PUT /review`; the stored `extraction`/`reviewed` stay loose JSON so old documents never fail to load.
4. **List filters** the inbox wants: `doc_type`, and a text search over sender (small, added when needed).
5. **Own profile**: `PATCH /auth/me` for display name; a language preference arrives with M4's translated summaries.

Everything else the screens need already exists.

## 6. Build order (each step small, tested, committed)

1. **F1 skeleton**: Vite/React/TS project, Docker multi-stage build, serving under `/app/`, headers and CSP, generated API client, login and change-password screens, a minimal shell with navigation. Tests: Vitest for the login logic; Python tests for serving and headers.
2. **F2 inbox and upload**: thumbnails endpoint, inbox list, add-letter flow with client-side shrinking, status polling.
3. **F3 review**: viewer, quotes, editable form, deadlines with warnings, confirm/reopen/retry/delete. This is the biggest step.
4. **F4 due and alerts**: deadlines list and actions, notifications and the badge.
5. **F5 settings and admin**.
6. **F6 installable app (PWA)**: manifest, icons, offline app shell; on Android, a share target so a photo can be shared straight into "Add letter".

## 7. Not in scope for now

Push notifications (no channel by design), offline writes, a German UI (English first, strings kept in one place so a translation can be added), a native app, end-to-end browser tests on the Pi (they can run in CI).

## 8. Risks

- **The review screen is where mistakes are caught.** If it is awkward, people confirm without looking, and the whole "human confirms" principle fails. It gets the most design attention.
- **A second language and toolchain** to maintain (A only). Mitigated by the generated client, strict TypeScript and CI.
- **Phone photos are large.** Client-side shrinking is part of F2, not an afterthought.
- **Public deployment**: the CSP and switching `/docs` off only help if they are actually enabled; the settings table in the README will say so.
