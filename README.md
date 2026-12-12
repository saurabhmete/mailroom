# Mailroom

**Photograph a German letter. Get its deadline, the amount, a plain-English summary and a reminder before it is too late.**

Mailroom is a self-hosted service that turns photos of letters (utility statements, tax notices, health-insurance changes, fees from offices) into structured records, and keeps track of what they ask of you and what they cost over the years. A vision model reads the pages; a person confirms what it read; plain, tested code then decides what it means.

<table>
  <tr>
    <td><img src="docs/img/ui-inbox-phone.png" alt="The inbox on a phone: letters with sender, type, date and status" width="240"></td>
    <td><img src="docs/img/ui-due-phone.png" alt="The Due screen: days left, what to do, and which letter it came from" width="240"></td>
    <td><img src="docs/img/ui-costs-phone.png" alt="The cost history: yearly bars per category" width="240"></td>
  </tr>
</table>

*Screens run on invented demo letters (see [Try it with demo data](#try-it-with-demo-data)).*

It is a learning project in backend engineering (Python, FastAPI, Postgres, background jobs, security) and a portfolio piece. It is not a product or a service, and it is honest about what it cannot do yet: read [Limitations](#limitations) before you trust it with anything that matters.

## What it does

- **Reads** one or several photographed pages with a vision model and returns the letter type, sender, date, the key facts, and a 2-3 sentence English summary (translatable into German, Hindi or Marathi).
- **Shows its work.** Every extracted value comes with a verbatim quote and the page it came from. The review screen puts the page beside the values, so checking takes seconds.
- **Remembers deadlines.** Only dates printed in a letter you confirmed become deadlines, and reminders are scheduled before them. A date that is only a direct-debit notice is flagged, not reminded.
- **Keeps the history.** Utility statements, tax notices and health-insurance changes feed a cost history (per year or month, per category) and, for utilities, a usage history (kWh, m³), each figure linked back to its letter.
- **Runs at home.** One Raspberry Pi, Docker Compose, your own accounts, your own data.

## Architecture

![System overview: a phone or browser reaches the API through Tailscale; the API and the worker share Postgres, which also holds the job queue; page images are encrypted on disk; only the worker talks to the vision model.](docs/img/architecture.svg)

| Part | What it is | Why it is shaped this way |
|---|---|---|
| **Web app** | React 19, TypeScript, Vite, Tailwind 4, TanStack Query. An installable PWA, served by the API itself under `/app/`. | Same origin as the API: no CORS, simple cookies, one URL. The typed client is generated from the API's OpenAPI schema, so an API change that breaks the UI fails the build. |
| **API** | FastAPI. Sessions, upload validation, review and confirm, the deadline and cost engines, the read endpoints. | It does the fast, deterministic work. It never holds the model key and never calls the model. |
| **Worker** | A [Procrastinate](https://procrastinate.readthedocs.io/) worker. Reads pages, asks the model, validates the answer, translates summaries, delivers reminders, recovers lost jobs. | The only process with the provider key (least privilege), and the only one that talks to a third party. |
| **PostgreSQL** | All data, and the job queue. | The API writes the letter and its job in **one transaction**, so there is never a job without a letter or a letter whose job was lost on a failed commit. A separate broker could not give that. |
| **Page storage** | Encrypted files on a volume (AES-256-GCM per file). | Large binaries do not belong in rows; the key is not in the database. |
| **Backups** | Cron: nightly encrypted dump plus page files with checksums; weekly restore into a throwaway database. | A backup nobody has restored is a hope. The restore test is part of the system. |

### The path of one letter

![From photo to reminder in five steps: upload, read by the model, review by a person, confirm (deterministic engines derive deadlines, costs and usage), remind. Below, the statuses a letter moves through.](docs/img/letter-path.svg)

The rule behind the diagram is **the model extracts facts; code decides.** The model reports what is printed, with a quote and a page, and nothing else: it never computes a date or a sign. A credit balance comes back as an unsigned amount plus a direction, and code applies the sign (decision 006); "within one month" is never turned into a date. Everything that follows from a confirmed letter (deadlines, reminders, cost and usage records) is derived by pure functions with no model, no database and no clock inside, which is why they can be tested exhaustively.

### Who can see what

- **Per-user isolation lives in one module** (`ownership.py`). Other people's objects answer 404, not 403, so their existence is not revealed. A test walks the OpenAPI schema and fails when an endpoint has no isolation case, so a new endpoint cannot slip in unguarded.
- **Real letters are opt-in to leave the machine.** Every upload counts as real unless marked synthetic, and real letters are only sent to a provider that is explicitly configured as cleared for them (decision 010). The default setting refuses them.
- **Hardened web surface:** brute-force lockout, an `Origin` check, request size limits, a strict Content-Security-Policy (no inline scripts or styles), an audit log of logins and account changes.
- **Encryption at rest** covers the page files and the backups, not the database. See [Limitations](#limitations).

## Design decisions and trade-offs

Every non-trivial decision has an entry in [`docs/decisions.md`](docs/decisions.md) (context, options, choice, consequences). The ones that shape the system most:

| Decision | Why | What it costs |
|---|---|---|
| **Postgres as the job queue** (Procrastinate) instead of Redis and Celery ([008](docs/decisions.md)) | Transactional enqueue, one service fewer on a small machine, and the queue is inspectable with SQL. | Not built for thousands of jobs per second. A household does not need that. |
| **A vision model reads the images, no OCR** ([001](docs/decisions.md), [005](docs/decisions.md)) | Fewer moving parts, layout survives, and all pages of a letter go in **one** call so a total on page 2 is seen with the table on page 1. | Depends on a third-party API, and letters leave the machine. Hence the safety gate above. |
| **The model never decides; code does** ([006](docs/decisions.md), [021](docs/decisions.md)) | A first test run dropped the minus sign on credits. The fix was a schema change (unsigned amount plus direction), not a cleverer prompt. | More code and a stricter schema. |
| **A person confirms; the approved version is stored separately** ([009](docs/decisions.md), [011](docs/decisions.md)) | Nothing wrong becomes a deadline unseen, and the model's answer is kept untouched as evaluation data. | A confirm step for every letter. |
| **Ownership in one place, enforced by a test that reads the API schema** ([013](docs/decisions.md)) | "Forgot the filter" has one home to look in, and cannot be forgotten silently. | A little ceremony per new endpoint. |
| **The web app is served by the API, under `/app/`, with a strict CSP** ([014](docs/decisions.md)) | Same origin means no CORS and cookie-only auth; no inline code closes a class of injection bugs. | Charts are hand-drawn SVG; there is no chart library to lean on. |
| **Lost jobs are recovered, not assumed away** ([017](docs/decisions.md)) | A worker can die mid-job. A periodic task re-queues stalled letters and, after three tries, marks them failed with a reason. | A stuck letter can wait about 25 minutes before it is noticed. |
| **Backups with a tested restore** ([018](docs/decisions.md)) | The weekly restore test finds an unreadable backup before it matters. | Backups live on the same disk unless you copy them elsewhere. |
| **Encryption scoped honestly** ([020](docs/decisions.md)) | Pages and dumps are encrypted; the facts must stay queryable, so the database is not. | The key sits on the same machine, so it protects a copied backup, not a live intruder. |
| **Money and usage in separate tables** ([021](docs/decisions.md), [023](docs/decisions.md)) | A quantity must never be summed with euros, nor kWh with m³. Charts group by unit. | Two small APIs instead of one column. |
| **Translations happen in the worker, from the English summary** ([022](docs/decisions.md)) | The key stays in one process, the model sees a short summary instead of the letter, and results are cached. | Machine translation of a machine summary: labelled as such. |
| **Notifications live only in the app** ([012](docs/decisions.md)) | No push or e-mail channel means nothing to leak and nothing to configure. | A reminder is only seen when someone opens the app. |

## The screens

The app is built phone-first (the camera is the main input) and widens into a sidebar layout on a desktop. Light and dark follow the system setting.

<table>
  <tr>
    <td><img src="docs/img/ui-review-desktop.png" alt="Review on a desktop: the letter on the left, the extracted values with their quotes on the right" width="640"></td>
    <td><img src="docs/img/ui-costs-desktop.png" alt="Cost history on a desktop: category picker, yearly bar chart and a table of the same numbers" width="640"></td>
  </tr>
  <tr>
    <td align="center"><sub>Review: the page beside what was read; each value shows its quote.</sub></td>
    <td align="center"><sub>Costs: the chart, and a table of the same numbers.</sub></td>
  </tr>
</table>

The design is deliberately quiet: warm paper and ink instead of a default blue-grey palette, Newsreader (a serif) for page titles and Atkinson Hyperlegible Next, a typeface designed for legibility, for everything else, both self-hosted; no system-font stack and none of the usual interface defaults, hairlines instead of shadows, one accent colour for links and selection, and red, amber and green only where they mean something (overdue, needs review, done). Figures use tabular numerals so amounts line up.

## Try it with demo data

Invented letters (a driving-licence fee, three years of utility statements, a health-insurance change, a tax notice, one unreadable photo) fill a demo account through the app's own code paths, so what you see is what the engines really produce:

```bash
python tools/demo/make_letters.py        # draws tools/demo/out/*.jpg (needs Pillow and the DejaVu fonts)
DEMO_PASSWORD='choose-a-long-passphrase' docker compose run --rm -e DEMO_PASSWORD -v "$PWD/tools/demo:/demo" \
  api python /demo/seed_demo.py demo
```

Sign in as `demo`. Delete the account afterwards from the Admin screen. A headless-browser script that takes the screenshots above is in `tools/screenshots/` (see its README).

## Run it

Requirements: Docker with Compose. Developed and run on a Raspberry Pi (arm64).

```bash
# 1. Database password (stays out of git). Optional: MAILROOM_STORAGE_KEY encrypts page files, see below
printf 'MAILROOM_DB_PASSWORD=%s\n' "$(python3 -c 'import secrets;print(secrets.token_urlsafe(24))')" > .env
chmod 600 .env
# 2. LLM key, outside the repo; only the worker container receives it
mkdir -p ~/.config/mailroom && chmod 700 ~/.config/mailroom
echo 'GEMINI_API_KEY=your-key' > ~/.config/mailroom/env && chmod 600 ~/.config/mailroom/env
# 3. Start db, migrations, api and worker
docker compose up -d --build
curl localhost:8200/ready        # {"status":"ready"}
# 4. The first administrator (asks for a password, or use --temporary for a generated one-time password)
docker compose exec api python -m mailroom create-admin <username>
```

The API listens on `127.0.0.1:8200` only; open `http://127.0.0.1:8200/app/`. Everything except `/health` and `/ready` needs a login.

<details>
<summary><strong>Reach it from your devices (Tailscale, HTTPS)</strong></summary>

Let Tailscale terminate HTTPS and forward to the local port. Tailscale allows HTTPS on ports 443, 8443 and 10000, so pick one that is free (`tailscale serve status` and `tailscale funnel status` list the used ones).

```bash
# Only devices signed into your tailnet (nothing public; needs the Tailscale app on each device):
sudo tailscale serve --bg --https=10000 http://127.0.0.1:8200
# Or reachable from any browser (the login page is PUBLIC):
sudo tailscale funnel --bg --https=10000 http://127.0.0.1:8200
```

Then in `.env` set `MAILROOM_COOKIE_SECURE=true`, `MAILROOM_TRUSTED_PROXY_HOPS=1` and `MAILROOM_ALLOWED_ORIGINS='["https://<pi-name>.<tailnet>.ts.net:10000"]'`, and run `docker compose up -d`. After the first login check `GET /admin/audit`: the `ip=` of your login should be your real address, not the Docker gateway. Turn it off with `sudo tailscale funnel --https=10000 off` (or `serve`).

With Funnel the password is the only protection against the whole internet, so use a long passphrase. Two-factor sign-in is not built (yet). Installing the app on a phone needs an `https` address.
</details>

<details>
<summary><strong>Accounts and the API from the command line</strong></summary>

Admins create accounts with a one-time temporary password that must be changed at first login; everyone sees only their own letters. A forgotten password: `docker compose exec api python -m mailroom reset-password <username>`. The Admin screen (or `POST /admin/users`, `PATCH /admin/users/<id>`, `DELETE /admin/users/<id>?confirm=<username>`) manages people, and `GET /admin/audit` lists logins and account changes.

```bash
curl -c jar -H 'content-type: application/json' -d '{"username":"you","password":"..."}' localhost:8200/auth/login
curl -b jar -F synthetic=true -F files=@page1.jpg -F files=@page2.jpg localhost:8200/documents   # pages in order
curl -b jar "localhost:8200/documents?status=needs_review"                  # the inbox
curl -b jar localhost:8200/documents/<id>                                    # extraction, status, error
curl -b jar -X PUT -H 'content-type: application/json' --data @corrected.json localhost:8200/documents/<id>/review
curl -b jar -X POST localhost:8200/documents/<id>/confirm                    # creates deadlines, costs, usage
curl -b jar localhost:8200/deadlines                                         # open deadlines, soonest first
curl -b jar 'localhost:8200/costs/summary?group=year'                        # chart data; also /consumption/summary
```

Interactive docs are at `/docs` while `MAILROOM_DOCS_ENABLED` is `true` (switch off for a public deployment).

**Free-tier keys and real letters.** A free-tier Gemini key may use your inputs for training, so `MAILROOM_PROVIDER_ALLOWS_REAL_LETTERS=false` (the default) makes the worker refuse any upload not marked `synthetic=true`. Set it to `true` only with a key whose terms exclude training on your data.
</details>

<details>
<summary><strong>Encryption at rest</strong></summary>

Set `MAILROOM_STORAGE_KEY` (generate one with `docker compose exec api python -m mailroom generate-storage-key`) and uploaded pages and their thumbnails are stored encrypted (AES-256-GCM). `python -m mailroom encrypt-storage` converts files stored earlier. The key lives in the server's `.env`, so this protects a copied backup or disk image, not someone logged in to the running machine. The database (extracted facts, summaries, names) is **not** encrypted by the app; only full-disk encryption does that. **Keep a copy of the key somewhere else: without it the pages cannot be read.**
</details>

<details>
<summary><strong>Backups</strong></summary>

```bash
scripts/backup.sh          # encrypted database dump + page files + checksums -> ~/mailroom-backups/<timestamp>/
scripts/restore_test.sh    # restores the newest backup into a throwaway database and verifies it
```

Both are safe to run while the stack is up; the restore test never touches live data. `MAILROOM_BACKUP_DIR` and `MAILROOM_BACKUP_KEEP` (default 14) change location and retention. Schedule them with cron (nightly backup, weekly restore test; decision 018). To restore for real, stop the stack, `pg_restore` the dump into a fresh database and unpack `storage.tar.gz` into the storage volume. Backups sit on the same disk as the data: copy them to another device if you need protection against losing the Pi.
</details>

<details>
<summary><strong>Security settings (environment variables)</strong></summary>

| Variable | Default | Meaning |
|---|---|---|
| `MAILROOM_COOKIE_SECURE` | `false` | Set `true` when served over HTTPS: the session cookie is then only sent over TLS, and HSTS is sent. |
| `MAILROOM_TRUSTED_PROXY_HOPS` | `0` | Number of reverse proxies in front. `0` ignores `X-Forwarded-For`; `1` uses the address your proxy appended. |
| `MAILROOM_ALLOWED_ORIGINS` | `[]` | JSON list of extra browser origins allowed to call the API, e.g. `["http://localhost:5173"]` for a dev frontend. |
| `MAILROOM_LOGIN_MAX_FAILURES` | `5` | Wrong passwords per address and username within the window before a lock. |
| `MAILROOM_LOGIN_WINDOW_MINUTES` | `15` | Length of that window. |
| `MAILROOM_SESSION_DAYS` | `30` | Session lifetime, renewed while in use. |
| `MAILROOM_MAX_BODY_BYTES` | `1048576` | Largest request body except an upload; larger gets 413. |
| `MAILROOM_DOCS_ENABLED` | `true` | Serve `/docs` and `/openapi.json`. |
| `MAILROOM_STORAGE_KEY` | empty | Key for encrypting page files (see above). |
| `MAILROOM_PROVIDER_ALLOWS_REAL_LETTERS` | `false` | Whether the configured provider may receive real letters. |
</details>

## Develop

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pre-commit install
docker compose up -d db          # tests need Postgres (host port 5433); they create a throwaway `mailroom_test` database
pytest                           # ~500 tests; DB tests skip if Postgres is unreachable
ruff check .
cd frontend && npm install && npm test        # ~210 tests (Vitest); on a Pi run npm through Docker
```

Layout: `frontend/` (the React app), `src/mailroom/` (API, models, pipeline, engines, worker tasks, extraction), `migrations/` (Alembic, includes the queue schema), `tests/`, `scripts/` (backups, OpenAPI export, icons), `tools/` (demo data, screenshot tool), `docs/` (design notes, the decision log, the diagram generator in `docs/diagrams/`), `spike/` (the M0 experiment).

After any API change: `python scripts/export_openapi.py && (cd frontend && npm run gen:api)`. A test fails if the committed schema is stale.

## How accurate is it?

Not measured on real letters yet. The M0 feasibility test used **synthetic** German letters rendered as fake phone photos, `gemini-3.5-flash-lite` (the cheapest Gemini), temperature 0, forced JSON schema.

| Set | Letters | Doc type | Fields | Expected deadlines found | Wrong or invented deadlines |
|---|---|---|---|---|---|
| Development (schema tuned on these) | 12 | 12/12 | 67/67 | 13 of 13 | 0 |
| Hold-out (written after freezing schema and prompt) | 11 | 11/11 | 52/52 | 10 of 10 | **1** |

- The one error: a letter saying the balance "wird am 05.06.2025 abgebucht" (will be debited) came back as a payment deadline, though nothing is required of the reader on that date. A keyword rule now flags such dates (decision 007), which can itself be wrong.
- **These numbers are an optimistic upper bound.** The same people wrote the letters and the schema, the letters are clean, and there are 23 of them. Do not read this as an accuracy figure. A proper evaluation on redacted real letters is the last milestone.

## Limitations

- **Not safe to rely on for deadlines yet.** Extraction can be wrong; a person must check each letter against its quotes before confirming. Reminders have only been tested with synthetic letters.
- **Notifications exist only inside the app.** No push, e-mail or phone notification (decision 012), so a reminder is only seen when someone opens the app. `/ready` reports reminders that are due but undelivered (for example because the worker is down).
- **Not hardened for the open internet.** Login has brute-force throttling, an `Origin` check and security headers, and HTTPS comes from a proxy such as Tailscale, but there is no two-factor sign-in.
- **Encryption at rest covers the page files and database dumps, not the database** (extracted facts, summaries, names), and the key sits on the same machine. Backups are on the same disk unless you copy them elsewhere. A failing backup job is only visible in its log; there is no alert yet. No key rotation.
- **Images only** (JPEG and PNG, up to 10 pages, 15 MB each). No PDF support.
- **One provider** (Gemini). Others are designed for, not built.
- **Duplicate detection** only catches the same files sent twice, not a new photo of the same paper.
- **Cost categories** come from a small German keyword table; unfamiliar lines land in "Other costs". Usage figures exist only for letters read since that feature was added. Translated summaries are machine translations of a machine summary and can contain mistakes.
- A worker that dies mid-job leaves its letter waiting for up to about 25 minutes; then it is queued again, and after three lost jobs it is marked failed (decision 017).
- Letters are sent to a third-party LLM API. Read your provider's data-use terms before uploading anything real.

## Roadmap

Done: the extraction pipeline, review and confirm, the deadline engine and reminders, accounts with per-user isolation, the web app (installable PWA), stalled-job recovery, backups with a tested restore, encrypted page files, duplicate detection, cost and usage history, translated summaries, and the redesign.

Next: two-factor sign-in, an off-device encrypted backup copy and a failure alert, a provider cleared for real letters, then an evaluation harness and model comparison on redacted real letters with an honest write-up. Details: [`docs/idea.md`](docs/idea.md) section 13.
