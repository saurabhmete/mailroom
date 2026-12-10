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

Create the first administrator on the server (it asks for the password; the first account also takes ownership of any letters uploaded before accounts existed):

```bash
docker compose exec api python -m mailroom create-admin <username>
# forgotten password: docker compose exec api python -m mailroom reset-password <username>
```

Everything except `/health` and `/ready` needs a login. With curl, keep the session cookie in a file:

```bash
curl -c jar -H 'content-type: application/json' -d '{"username":"you","password":"..."}' localhost:8200/auth/login
curl -b jar localhost:8200/documents          # use -b jar on every call below
```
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

## Develop

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pre-commit install
docker compose up -d db          # tests need Postgres (host port 5433); they create a throwaway `mailroom_test` database
pytest                           # ~90 tests; DB tests skip if Postgres is unreachable
ruff check .
```

Layout: `src/mailroom/` (API, models, pipeline, worker tasks, extraction), `migrations/` (Alembic, includes the queue schema), `tests/`, `spike/` (the M0 experiment: synthetic letters, generator, scorer), `docs/`.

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
- **Login is basic.** Accounts and per-user isolation exist, but there is no brute-force throttling yet, no CSRF `Origin` check, and no HTTPS (set `MAILROOM_COOKIE_SECURE=true` once you serve over TLS). Do not expose it to the internet as it is.
- **Images only** (JPEG and PNG, up to 10 pages, 15 MB each). No PDF support yet.
- **One provider** (Gemini). Others are designed for, not built.
- **Files are stored unencrypted** on the host's disk. Encryption at rest and backups are planned for a later milestone.
- A worker that crashes mid-job leaves its document in `processing`; recovery is planned (M5).
- Letters are sent to a third-party LLM API. Read your provider's data-use terms before uploading anything real.

## Roadmap

Before real use: hardening (login throttling, HTTPS, stalled-job recovery, backups) · M4 more document types, cost history · M5 hardening, deployment on the Pi, backups · M6 evaluation harness, model comparison, write-up. Details: [`docs/idea.md`](docs/idea.md) section 13.
