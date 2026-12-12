# Mailroom

A self-hosted backend that turns **photos of letters** into structured records: document type, key facts, a plain-language summary, deadlines, and (later) cost history. German letters first (utility statements, health-insurance notices, tax notices).

It is a learning project in backend engineering (Python, FastAPI, Postgres, background jobs) and a portfolio piece, not a product or a service.

> **Status: early, API only.** Done: M0 (feasibility), M1 (skeleton), M2 (upload, extraction, read API), M3 (review and confirm, deadline engine, reminders), accounts with admin-managed users and per-user data isolation. There is no web portal yet: reminders are delivered as in-app notifications through the API, which a portal will display. See [Limitations](#limitations-read-this-first).

## How it works

```
photo(s) ──POST /documents──▶ API ──┬─▶ files on disk (validated JPEG/PNG)
                                    └─▶ Postgres: document + pages + job   (one transaction)
                                                      │
                          worker ◀── job queue (Procrastinate, in Postgres)
                             │
                             ├─ all pages of the letter in ONE call to a vision LLM (Gemini adapter)
                             ├─ answer validated against a strict schema
                             └─▶ document status: needs_review, extraction stored as JSON

human: PUT /review (optional corrections) → POST /confirm
          └─▶ deadline engine (code) → deadlines (+ warnings) → reminders
worker, every 5 min: turn due reminders into in-app notifications (GET /notifications)
```

Principles (details in [`docs/idea.md`](docs/idea.md) and [`docs/decisions.md`](docs/decisions.md)):

- **The LLM extracts facts, code decides.** The model only reports what is printed, each value with a verbatim quote and page number. It never computes dates or signs. Rules about deadlines and amounts live in code.
- **Vision first, no OCR.** Pages go to a vision model directly; OCR is only a fallback if accuracy demands it.
- **Humans confirm.** A document stays `needs_review` until a person confirms it. The model's answer is never edited; the human-approved version is stored separately. Deadlines and reminders are derived only from the confirmed version.
- **Real letters are opt-in.** Every upload is treated as real unless sent with `synthetic=true`, and real letters are only sent to a provider explicitly configured as cleared for them (decision 010).
- **Accounts, isolation.** Admins create accounts and temporary passwords; everyone has their own letters, and not even admins can read each other's (decision 013).
- **Providers are pluggable.** One small interface; only a Gemini adapter exists so far.

## Run it

Requirements: Docker with Compose. Developed and run on a Raspberry Pi (arm64).

```bash
# 1. Database password (stays out of git)
printf 'MAILROOM_DB_PASSWORD=%s\n' "$(python3 -c 'import secrets;print(secrets.token_urlsafe(24))')" > .env
chmod 600 .env

# 2. LLM key, outside the repo; only the worker container receives it
mkdir -p ~/.config/mailroom && chmod 700 ~/.config/mailroom
echo 'GEMINI_API_KEY=your-key' > ~/.config/mailroom/env && chmod 600 ~/.config/mailroom/env

# 3. Start db, migrations, api and worker
docker compose up -d --build
curl localhost:8200/ready        # {"status":"ready"}
```

The API listens on `127.0.0.1:8200` only. Interactive docs: `http://127.0.0.1:8200/docs`.

Create the first administrator on the server (it asks for the password, or use `--temporary` to get a generated one-time password that must be changed at first login; the first account also takes ownership of any letters uploaded before accounts existed):

```bash
docker compose exec api python -m mailroom create-admin <username>
# forgotten password: docker compose exec api python -m mailroom reset-password <username>
```

Everything except `/health` and `/ready` needs a login. With curl, keep the session cookie in a file:

```bash
curl -c jar -H 'content-type: application/json' -d '{"username":"you","password":"..."}' localhost:8200/auth/login
curl -b jar localhost:8200/documents          # use -b jar on every call below
```
### Reach it from your devices (Tailscale, HTTPS)

The API only listens on `127.0.0.1:8200`. Let Tailscale terminate HTTPS and forward to it. Tailscale allows HTTPS on ports 443, 8443 and 10000, so pick one that is free (`tailscale serve status` / `tailscale funnel status` lists the used ones).

```bash
# Reachable from any browser, no Tailscale app needed on the device (the login page is PUBLIC):
sudo tailscale funnel --bg --https=10000 http://127.0.0.1:8200
# Or reachable only from devices signed into your tailnet (nothing public, needs the Tailscale app on each device):
sudo tailscale serve --bg --https=10000 http://127.0.0.1:8200
```
Then in `.env` set `MAILROOM_COOKIE_SECURE=true`, `MAILROOM_TRUSTED_PROXY_HOPS=1` and `MAILROOM_ALLOWED_ORIGINS='["https://<pi-name>.<tailnet>.ts.net:10000"]'`, and run `docker compose up -d`. Open `https://<pi-name>.<tailnet>.ts.net:10000/docs`. After the first login, check `GET /admin/audit`: the `ip=` of your login should be your real address, not the Docker gateway. Turn it off with `sudo tailscale funnel --https=10000 off` (or `serve`).

With Funnel the password is the only protection against the whole internet: use a long passphrase. Brute-force lockout, an `Origin` check, request size limits and security headers are built in; two-factor login is not (yet).

An admin adds people with `POST /admin/users` (returns a one-time temporary password; the person must choose their own at first login), and manages them with `PATCH /admin/users/<id>`, `POST /admin/users/<id>/reset-password` and `DELETE /admin/users/<id>?confirm=<username>` (deletes the account and all its data). `GET /admin/audit` lists logins and account changes. A letter owner can remove a letter completely with `DELETE /documents/<id>`.

```bash
# upload a letter (pages in order); say synthetic=true for test data
curl -F synthetic=true -F files=@page1.jpg -F files=@page2.jpg localhost:8200/documents
curl "localhost:8200/documents?status=needs_review"      # the inbox
curl localhost:8200/documents/<id>                       # extraction, status, error
curl localhost:8200/documents/<id>/pages/1 -o page1.jpg  # the stored image
curl -X POST localhost:8200/documents/<id>/retry         # re-queue a failed document

# review: optionally correct (PUT the whole object), then confirm; confirming creates the deadlines
curl -X PUT -H 'content-type: application/json' --data @corrected.json localhost:8200/documents/<id>/review
curl -X POST localhost:8200/documents/<id>/confirm
curl localhost:8200/deadlines                            # open deadlines, soonest first
curl -X POST localhost:8200/deadlines/<id>/done          # or /dismiss, /reopen, /arm-reminders
curl 'localhost:8200/reminders?state=pending'
curl 'localhost:8200/notifications?unread=true'          # what the portal shows; POST /notifications/<id>/read
```

**Free-tier keys and real letters.** A free-tier Gemini key may use your inputs for training. The default setting `MAILROOM_PROVIDER_ALLOWS_REAL_LETTERS=false` therefore makes the worker refuse any upload not marked `synthetic=true`. Set it to `true` only with a key whose terms exclude training on your data.

## The web app

A React + TypeScript app in `frontend/`, built in Docker and served by the API itself at `/app/` (open `https://<your-address>/app/`). Screens: sign-in and forced password change; the inbox; adding a letter from the phone camera (or sharing photos into the app); the review screen (check what was read against the letter, see the deadline engine's verdict, confirm or reopen); what is due; alerts with an unread badge; a cost history (yearly or monthly bars per category, from confirmed utility statements, tax notices and health-insurance changes, each figure linked to its letter); settings (including the language summaries are translated into: English, German, Hindi or Marathi); and, for administrators, people, activity and system status. It is an installable app (PWA): on an https address, use the browser menu's "Add to Home screen" (or Settings > Install), and on Android you can share photos from the gallery straight to Mailroom. Letters are never stored on the device: offline, the app opens and says it cannot reach the server.

```bash
cd frontend
npm install            # needs Node 22; on the Pi, run npm through Docker: docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD":/app -w /app node:22-alpine npm ...
npm test               # Vitest
npm run typecheck
python ../scripts/export_openapi.py && npm run gen:api     # after any API change, to refresh the typed client
python ../scripts/make_icons.py                           # redraws the app icons
```

## Encryption at rest

Set `MAILROOM_STORAGE_KEY` (generate one with `docker compose exec api python -m mailroom generate-storage-key`) and uploaded
pages and their thumbnails are stored encrypted (AES-256-GCM). `python -m mailroom encrypt-storage` converts files stored
earlier. The key lives in the server's `.env`, so this protects a copied backup or disk image, not someone logged in to the
running machine; the database (extracted facts, summaries) is **not** encrypted by the app, only full-disk encryption does
that. **Keep a copy of the key somewhere else: without it the pages cannot be read.**

## Backups

```bash
scripts/backup.sh          # encrypted database dump + page files + checksums -> ~/mailroom-backups/<timestamp>/
scripts/restore_test.sh    # restores the newest backup into a throwaway database and verifies it
```

Both are safe to run while the stack is up; the restore test never touches live data. Set `MAILROOM_BACKUP_DIR` /
`MAILROOM_BACKUP_KEEP` (default 14) to change location and retention. Schedule them with cron (nightly backup, weekly
restore test; see decision 018). To restore for real, stop the stack, `pg_restore` the dump into a fresh database and
unpack `storage.tar.gz` into the storage volume. Backups hold letters in plain text and live on the same disk as the
data: copy them to another device if you need protection against losing the Pi.

## Develop

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pre-commit install
docker compose up -d db          # tests need Postgres (host port 5433); they create a throwaway `mailroom_test` database
pytest                           # ~90 tests; DB tests skip if Postgres is unreachable
ruff check .
```

Layout: `frontend/` (the React web app), `src/mailroom/` (API, models, pipeline, worker tasks, extraction), `migrations/` (Alembic, includes the queue schema), `tests/`, `spike/` (the M0 experiment: synthetic letters, generator, scorer), `docs/`.

## Security settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `MAILROOM_COOKIE_SECURE` | `false` | Set `true` when served over HTTPS: the session cookie is then only sent over TLS, and HSTS is sent. |
| `MAILROOM_TRUSTED_PROXY_HOPS` | `0` | Number of reverse proxies in front. `0` ignores `X-Forwarded-For`; `1` uses the address your proxy appended. |
| `MAILROOM_ALLOWED_ORIGINS` | `[]` | JSON list of extra browser origins allowed to call the API, e.g. `["http://localhost:5173"]` for a dev frontend. |
| `MAILROOM_LOGIN_MAX_FAILURES` | `5` | Wrong passwords per address and username within the window before a lock. |
| `MAILROOM_LOGIN_WINDOW_MINUTES` | `15` | Length of that window. |
| `MAILROOM_SESSION_DAYS` | `30` | Session lifetime, renewed while in use. |
| `MAILROOM_MAX_BODY_BYTES` | `1048576` | Largest request body except an upload; larger gets 413. |
| `MAILROOM_DOCS_ENABLED` | `true` | Serve `/docs` and `/openapi.json`; set `false` for a public deployment once a frontend exists. |

## What the M0 experiment showed (and does not show)

Feasibility test with **synthetic** German letters rendered as fake phone photos, model `gemini-3.5-flash-lite` (the cheapest Gemini), temperature 0, forced JSON schema.

| Set | Letters | Doc type | Fields | Expected deadlines found | Wrong or invented deadlines |
|---|---|---|---|---|---|
| Development (schema tuned on these) | 12 | 12/12 | 67/67 | 13 of 13 | 0 |
| Hold-out (written after freezing schema and prompt) | 11 | 11/11 | 52/52 | 10 of 10 | **1** |

- The one error: a letter saying the balance "wird am 05.06.2025 abgebucht" (will be debited) was returned as a payment deadline. Nothing is required of the reader on that date. Logged in decision 007; to be handled in code and a later prompt version.
- An earlier run exposed a systematic mistake with credit balances (the model dropped the minus sign). The fix was a schema change, not a prompt tweak: unsigned amount plus a direction field, with code deriving the sign (decision 006).
- **These numbers are an optimistic upper bound.** The letters were written by the same people who wrote the schema, are clean, and number 23. Real letters will be harder, and no real letter has been evaluated yet. Do not read this as an accuracy figure.

## Limitations (read this first)

- **Not safe to rely on for deadlines yet.** Extraction can be wrong; a human must check each letter against its quotes before confirming. The one known model error (a direct-debit date reported as a deadline) is caught by a keyword rule that can itself be wrong, which is why such deadlines are flagged and can be armed manually. Reminders have only been tested with synthetic letters and a log-only notifier.
- **Notifications exist only inside the portal.** There is no push, email or phone notification (decision 012), so a reminder is only seen when someone opens the portal. `/ready` reports reminders that are due but undelivered (for example because the worker is down).
- **Not ready for the open internet.** Login has brute-force throttling, an `Origin` check and security headers, but there is no HTTPS built in: put a TLS-terminating proxy in front (for example Tailscale or Caddy), then set `MAILROOM_COOKIE_SECURE=true` and `MAILROOM_TRUSTED_PROXY_HOPS=1`. Without a declared proxy, clients reaching the published Docker port all appear as the Docker gateway address, so the per-address limit is coarse. No two-factor authentication.
- **Installing and offline start-up need https** (or localhost). Over a plain-http address the app works but cannot be installed.
- **Images only** (JPEG and PNG, up to 10 pages, 15 MB each). No PDF support yet.
- **One provider** (Gemini). Others are designed for, not built.
- **Encryption at rest covers the page files and database dumps, not the database itself** (extracted facts, summaries, names): see "Encryption at rest". The key sits on the same machine. Backups are on the same disk unless you copy them elsewhere.
- A worker that dies mid-job leaves its letter waiting for up to ~25 minutes; then it is queued again, and after three lost jobs it is marked failed (decision 017).
- **Duplicate detection** only catches the same files sent twice, not a new photo of the same paper.
- **Cost categories** come from a small German keyword table; unfamiliar cost lines land in "Other costs". Usage (kWh, m³) is read from utility statements and charted per unit, never mixed with money; letters confirmed before it existed have none until they are read again. Translated summaries are machine translations of the English summary and can contain mistakes.
- Letters are sent to a third-party LLM API. Read your provider's data-use terms before uploading anything real.

## Roadmap

Done: M0-M3, the web app, accounts and isolation, stalled-job recovery, backups with a tested restore, encryption of page files, duplicate detection, M4 (cost history, translated summaries). Before real use, still open: HTTPS (needs shell access on the Pi), a provider cleared for real letters, optional two-factor sign-in, an off-device encrypted backup copy · M5 deployment polish · M6 evaluation harness, model comparison, write-up. Details: [`docs/idea.md`](docs/idea.md) section 13.
