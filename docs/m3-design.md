# M3 design note: review, deadlines, reminders

Status: **draft for discussion** (2026-12-10). Nothing here is built. Items marked **DECIDE** need an owner decision before coding; each has a recommended default.

## 1. Goal and non-goals

Goal: a human checks what the model extracted, and only then does code turn it into deadlines and reminders. This is design principles 1 and 2 of `docs/idea.md`: *the LLM extracts, code decides; nothing is armed without a human confirming it.*

Non-goals for M3: a UI (everything is API-first, curl/`/docs`), user accounts, cost records (M4), computing legal deadlines. The system quotes dates printed in the letter and never calculates "one month after delivery".

## 2. Where we start

A document ends M2 in `needs_review` with `documents.extraction` (JSONB, exactly what the model returned, including candidate `deadlines[]` with quote and page). Legal moves already exist in `TRANSITIONS`: `needs_review → confirmed`, `confirmed → needs_review` (reopen), `needs_review → processing` (reprocess).

## 3. Review: how corrections are stored

**Proposal: keep the model's output immutable and add a second JSONB column, `documents.reviewed`** (plus `reviewed_at`).

- `extraction` = what the model said. Never edited. This is the evaluation data for M6 ("how often did a human have to change it?").
- `reviewed` = what the human approved: starts as a copy of `extraction`, changed by the human, validated against the same `Extraction` schema. Everything downstream (deadlines, later cost records) reads `reviewed`, never `extraction`.
- The correction history is the diff between the two. No patch/audit table for a single-user system.

Endpoints:

| Endpoint | Behaviour |
|---|---|
| `PUT /documents/{id}/review` | Body is a full `Extraction`-shaped object. Allowed only in `needs_review`. Validated by the schema, saved to `reviewed`. |
| `POST /documents/{id}/confirm` | Allowed only in `needs_review`. If `reviewed` is empty it is set to a copy of `extraction` ("it was all correct"). Moves to `confirmed` and derives deadlines and reminders **in the same transaction** (section 4). |
| `POST /documents/{id}/reopen` | `confirmed → needs_review`. Open (not done) deadlines and their unsent reminders from this document are removed; `done`/`dismissed` history is kept. |

Why a whole-object `PUT` and not field patches: a review UI is a form over the whole object, validation stays one line (`Extraction.model_validate`), and there is no patch language to design.

Known debt, deliberately postponed: a reprocess currently overwrites `extraction`. Principle 5 wants history (`extractions` table with `is_current`). Do that when a `reprocess` endpoint is built, not before; there is nothing to migrate yet except dev data.

## 4. Deadline engine (the core logic)

A pure function, no database, no clock inside it (so it is trivially testable). Built in `src/mailroom/deadlines.py` (M3b); the timezone is not an argument because only reminder scheduling (M3d) needs it:

```
derive_deadlines(reviewed: Extraction, today: date) -> DeriveResult(deadlines: list[DeadlineDraft], dropped: list[DroppedDeadline])
DeadlineDraft = kind, due_date, description, quote, page, warnings: tuple[str, ...]; arm_reminders = (no warnings)
```

Rules, in order:

1. **Calendar validity.** The schema only checks the `YYYY-MM-DD` shape; `2025-02-30` passes it. Invalid dates are dropped and reported.
2. **Duplicates.** Same `(kind, due_date)` twice becomes one (keep the first quote).
3. **Already past.** `due_date < today`: stored, warning `already_past`, no reminders armed.
4. **Implausible.** More than 3 years ahead, or earlier than the letter date minus 1 day: warning `implausible_date`, no reminders armed, human sees it.
5. **Direct-debit wording.** `kind == payment_due` and the quote contains `Lastschrift`, `abgebucht`, `abbuchen`, `eingezogen`, `SEPA` (case-insensitive): warning `looks_like_direct_debit`, no reminders armed. This is the one real error of the hold-out set (decision 007); the rule makes it a visible hint instead of a wrong alarm. The `quote` field is what makes this checkable in code.
6. **Relative periods are never turned into dates.** "Innerhalb eines Monats" yields nothing. (Later, optional: a `relative_deadline_notes` field so the review screen can say "the letter mentions a period without a date".)

The M0 letters become the rule tests: L06 (no computed Einspruch date), L02/H02 (debit and prepayment dates), L09 (past date), L12 (two deadlines on page 3).

Output is stored in a **`deadlines`** table: `id`, `document_id` (FK, cascade), `kind`, `due_date` (date), `description`, `quote`, `page`, `warnings` (JSONB list), `status` (`open | done | dismissed`), timestamps, unique `(document_id, kind, due_date)`.

**DECIDE A: one confirmation or two?**
- *Recommended:* one. Confirming the document confirms its deadlines; the human edits or deletes bad candidates in `reviewed` first, and deadlines with warnings start as `open` but with `arm_reminders=false`. Fewer states, one decision for the user.
- Alternative: deadlines are created `proposed` and each needs its own confirm (idea.md's original sketch). Safer for the paranoid, more clicks, more states.

## 5. Reminders

Table **`reminders`**: `id`, `deadline_id` (FK, cascade), `remind_at` (timestamptz), `sent_at` (null until sent), `channel`.

- Created when a deadline is created with `arm_reminders=true`; removed with it on reopen; recreated if a date is edited.
- Offsets by kind, **DECIDE B** (recommended defaults, in settings, not hard-coded):
  - `objection`, `cancellation`: 14 days and 3 days before (missing these loses rights);
  - `payment_due`: 7 days and 2 days;
  - `response`, `submit_document`, `other`: 5 days and 1 day.
  - Time of day 09:00 in a configured timezone (`MAILROOM_TIMEZONE`, default `Europe/Berlin`). A due date means "until the end of that day"; reminders are never scheduled in the past (they fire at the next tick instead).
- Delivery: a Procrastinate **periodic task** every 5 minutes selects due, unsent reminders `FOR UPDATE SKIP LOCKED`, sends, marks `sent_at`. Delivery is *at-least-once* (a crash between sending and committing can send twice); for reminders a duplicate is harmless, a lost one is not.
- Reminders still unsent after downtime are sent late, not skipped, unless the deadline is `done` or `dismissed`. The message states the days left (zero or negative included).
- A `Notifier` interface, like `Provider`: `send(title, body, priority)`. First adapter: **ntfy**.

**DECIDE C: notification channel and privacy.**
- *Recommended:* ntfy, one HTTP POST per message, phone app, no account needed. The topic name acts as the secret, so use a long random one.
- The privacy problem: on the public `ntfy.sh` server the message text passes through a third party. Either self-host ntfy (one more small container) or keep the text generic ("Mailroom: a deadline in 3 days, open the app") with no sender, no amounts.
- Telegram is the alternative (bot token + chat id): richer but sends content to Telegram, and needs a token to protect.

## 6. API additions

`GET /deadlines?status=open&from=&to=` (sorted by due date) · `POST /deadlines/{id}/done` · `POST /deadlines/{id}/dismiss` · `POST /deadlines/{id}/reopen`. (Plus the review endpoints in section 3.)

## 7. Build order (each step small, tested, committed)

1. **M3a, review:** migration for `reviewed`/`reviewed_at`; `PUT /review`, `POST /confirm` (status change only), `POST /reopen`. Tests for the allowed states.
2. **M3b, engine:** `derive_deadlines` as a pure function with a test per rule and the M0 letters as fixtures. No database, no endpoints.
3. **M3c, deadlines:** `deadlines` table; confirm now derives and stores them in the same transaction (so confirm-with-a-failure leaves nothing half-done); `GET/POST /deadlines`.
4. **M3d, reminders:** `reminders` table and offsets; `Notifier` + ntfy adapter; periodic delivery task; tests with a fake notifier and a controllable clock.

## 8. Risks

- **Silent failure is the worst failure.** A reminder that never fires looks exactly like a system that works. M3d therefore needs a visible signal: failed sends are retried and counted, and `/ready` (later `/metrics`) should expose the age of the oldest overdue unsent reminder.
- **The model can still be wrong on a confirmed document.** The human check is the control; the UI (later) must show the quote and page next to every date.
- **Timezones and "end of day"** are easy to get subtly wrong; the engine takes `today` and `tz` as arguments so tests can pin them.
- **Single user.** No `user_id` columns yet (idea.md suggests adding them; recorded as a conscious deviation to be revisited before any multi-user use).

## 9. Open item found while building M3b

A deadline with a warning never arms reminders, and the direct-debit rule is keyword-based, so a real payment deadline can be wrongly switched off (for example "wenn Sie nicht per Lastschrift zahlen, überweisen Sie bis 01.03."). The failure is visible (the warning is shown at review), but a user must be able to say "arm it anyway". Plan for M3c: `POST /deadlines/{id}/arm-reminders`, with a test that an overridden warning arms reminders.
