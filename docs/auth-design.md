# Accounts, login and data isolation: design note

Status: **draft for discussion** (2026-12-10). Nothing here is built. Modelled on how Hisab does it (`~/hisaab/docs/ARCHITECTURE.md`), adapted to Mailroom's single Postgres database. Items marked **DECIDE** have a recommended default.

## 1. What we want

- Several people on one Mailroom instance (a household).
- An **admin** creates accounts and assigns the first password, resets passwords, deactivates accounts, and can make other admins. Anyone can be an admin; there can be several.
- Everyone logs in. Nobody sees anyone else's letters, **admins included** (same rule as Hisab: an admin manages accounts, not other people's data).
- No email, no self-registration, no social login. Forgotten password = an admin resets it (or the server owner does it from a terminal).

## 2. Data model

`users`: `id` (uuid), `username` (unique, case-insensitive), `display_name`, `password_hash`, `role` (`admin` | `user`), `is_active`, `must_change_password`, `failed_logins`, `locked_until`, `created_at`, `last_login_at`.

`sessions`: `id` = SHA-256 of a random 32-byte token (the token itself lives only in the cookie, so a database leak does not leak live sessions), `user_id` (cascade), `created_at`, `last_seen_at`, `expires_at`.

`audit_log`: `id`, `at`, `actor_user_id`, `action`, `target`, `detail` (login ok/failed, user created, role changed, password reset, user deactivated). Never contains passwords or letter content.

Ownership: `documents.user_id` (NOT NULL, FK) and `notifications.user_id`. Deadlines and reminders belong to a user through their document. Deleting a user deletes their documents, files and notifications.

## 3. Passwords and sessions

- **Hashing: argon2id** (`argon2-cffi`, OWASP parameters, a few tens of MB per hash, fine on a Pi), with automatic rehash when parameters change. Hisab uses PBKDF2-SHA256 from the standard library; that is acceptable too and has no dependency. **DECIDE**: recommended argon2id.
- **Admin-assigned passwords are temporary:** the account gets `must_change_password = true`. Until the user sets their own, the only endpoints that work are `/auth/me`, `/auth/change-password`, `/auth/logout`.
- **Minimum length 12**, no composition rules, a short list of the most common passwords refused.
- **Sessions are server-side** (database rows), not JWTs, so they can be revoked: deactivating a user, resetting a password or changing it deletes that user's sessions immediately.
- **Cookie:** random token, `HttpOnly`, `SameSite=Lax`, `Secure` when `MAILROOM_COOKIE_SECURE=true` (set when served over HTTPS). Lifetime 30 days, extended on use (Hisab: 90). **DECIDE**: 30 days.
- **CSRF:** `SameSite=Lax` plus rejecting state-changing requests (POST/PUT/DELETE) whose `Origin` header is not the portal's own origin.
- **Login throttling** (Hisab-style, but per account and per address): 5 failures within 15 minutes lock that username+address for the rest of the window (HTTP 429). The same error text and a dummy hash check for unknown usernames, so response and timing do not reveal which usernames exist.

## 4. First admin

Nobody can register, so the first admin is created on the server: `docker compose exec api python -m mailroom create-admin <username>`; it prompts for the password (never as an argument, never in the log). It also **adopts the existing synthetic dev documents** (they have no owner yet). Later, when the portal exists, a Hisab-style first-run `/setup` page guarded by a one-time token printed in the API log can do the same in the browser. **DECIDE**: CLI now, setup page with the frontend.

## 5. Endpoints

| Endpoint | Who |
|---|---|
| `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/change-password` | everyone (login: anonymous) |
| `GET /admin/users`, `POST /admin/users` (username, role, initial password) | admin |
| `PATCH /admin/users/{id}` (display name, role, active) | admin |
| `POST /admin/users/{id}/reset-password` (new temporary password) | admin |
| `DELETE /admin/users/{id}` (deletes the account **and all their data**) | admin |

Invariants, each with a test: **the last active admin cannot be demoted, deactivated or deleted**; an admin cannot lock themselves out by accident; usernames are unique ignoring case.

`/health` and `/ready` stay open (the container healthcheck needs them). **Everything else requires a session**, enforced by one dependency (`current_user`) so a new endpoint cannot forget it: the router-level default is "authenticated", and open endpoints are the explicit exception.

## 6. Isolation (the part most likely to go wrong)

One rule, applied in one place: **every query for documents, pages, deadlines, reminders and notifications is filtered by the current user's id.** Concretely, a helper such as `get_owned_document(session, user, id)` that other code must use, and deadline/reminder queries that join through `documents.user_id`. Someone else's object answers **404, not 403**, so existence is not revealed.

This is the classic insecure-direct-object-reference risk, so the test plan is systematic: for **every** endpoint that takes an id or lists data, a test logs in as user A, creates data, logs in as user B and asserts 404 / an empty list / no leakage. Adding an endpoint without such a test should fail review. The worker has no user context (it processes by document id), and copies `user_id` from the document when it creates notifications.

## 7. Build order

1. **Accounts core:** tables, hashing, sessions, `create-admin` CLI, `/auth/*`, the `current_user` dependency and `must_change_password`.
2. **Ownership:** `user_id` on documents and notifications (existing dev rows adopted by the first admin; NOT NULL afterwards), filter every endpoint, the isolation test matrix.
3. **Admin API:** user management, last-admin invariants, session revocation, audit log.
4. **Hardening:** login throttling, Origin check, cookie flags, the hash cost tuned on the Pi, README/decisions.

## 8. Not covered, on purpose

Two-factor authentication, password reset by email, OAuth/SSO, API tokens for scripts (a personal access token can come later for automation). The server owner (whoever controls the Pi) can always read the data: this protects users from each other, not from the host. Putting the login page on the open internet (Tailscale Funnel) relies on strong passwords more than on throttling.
