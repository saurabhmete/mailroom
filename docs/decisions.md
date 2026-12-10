# Decision log

## 001: Vision LLM first, OCR only as fallback (2026-11-15)
- **Context:** Letters arrive as phone photos. Two read paths exist: page images straight to a vision LLM, or local OCR then a text LLM.
- **Options:** (A) vision only, (B) OCR then text LLM, (C) hybrid.
- **Choice:** A by default. B is built only if the evals show A failing (bad photos, no-cloud setups). Research found no independent German phone-photo benchmark, so our own eval decides.
- **Consequences:** Fewer moving parts and no OCR container on the Pi. Page images leave the machine, so the README and UI must disclose which provider receives them. Misread digits are a known risk, mitigated by source quotes and user confirmation.

## 002: M0 spike uses synthetic letters (2026-11-15)
- **Context:** M0 needs German letters with known answers. Real letters are private.
- **Choice:** Generate synthetic letters with Pillow, degrade them to look like phone photos, keep hand-written expected JSON. Real letters are tested later, only on the author's go-ahead.
- **Consequences:** A pass proves little (synthetic is easier); a fail is informative. The generator, extractor and scorer seed the M6 eval harness.

## 003: Project name "Mailroom", German-first scope (2026-11-15)
- **Context:** The working title "Briefkasten" is German and implies German letters only; users may receive letters in any language.
- **Options:** keep Briefkasten, Mailroom, Mailroom-ai, Letterbox, Dossier.
- **Choice:** "Mailroom". No "-ai" suffix: the LLM is one replaceable component, the design is "LLM extracts, code decides". v1 stays German-first (Nebenkostenabrechnung, Steuerbescheid, Einspruch); other countries come later as locale packs (document-type schemas plus rules per country).
- **Consequences:** The name promises less than the v1 scope, so the README states the German-first scope honestly. Repo: github.com/saurabhmete/mailroom.

## 004: Multiple LLM providers and key sources, chosen by the host (2026-11-15)
- **Context:** Whoever hosts Mailroom brings their own LLM access. Different hosts will have Anthropic, Google, OpenAI keys, or a local model (Ollama, any OpenAI-compatible endpoint).
- **Choice:** Extraction goes through one small provider interface (`extract(pages) -> Extraction`). Each provider is an adapter configured by `{provider, model, base_url, key source}`. Several can be configured at once, one marked default, and a document can be reprocessed with another (decision principle 5). Key sources, in order of preference: env var or secret file (Docker secret), then an encrypted value in `provider_configs` set through the settings API (master key from a secret file). Keys are never logged and never returned by the API after saving.
- **Consequences:** The pipeline and scorer never import a vendor SDK; only adapters do. Adding a provider means one adapter file plus tests. Provider quirks (structured-output limits, image size caps) stay inside adapters. The schema must stay within the common subset of structured-output features (flat enums, no exotic JSON-Schema).

## 005: Multi-page letters go to the model in one call (2026-11-16)
- **Context:** Real letters (especially Nebenkostenabrechnungen) run several pages: tables continue across pages, totals and deadlines sit on later pages.
- **Options:** (A) all pages in one request, (B) one request per page then merge in code.
- **Choice:** A, capped at 10 pages for v1 (more is rejected and will become `needs_review`). Each image is preceded by a text label "Page i of N", and every quote carries a 1-based `page`. B would force us to re-implement document understanding in the merge step (which page holds the real total, did a table split at a page break).
- **Consequences:** Cost and latency grow roughly linearly with pages. Very long documents are unsupported until the eval shows chunking is needed. Upload must accept several files forming one document, in order. We measure with synthetic multi-page letters first (L11, L12), real ones later.

## 006: No signed numbers from the model; unsigned amount plus direction (2026-11-16)
- **Context:** First batch (gemini-3.5-flash-lite, p2): both credit statements (L01, L10) returned `balance_eur` positive although the schema said "negative for a credit". Every other check passed (61/63 fields). The letter prints an unsigned amount beside the word "Guthaben"; applying a sign convention is extra reasoning the model skipped. The tax block (unsigned amount + `outcome`) had passed 4/4.
- **Options:** (A) keep the signed field and strengthen the description, (B) unsigned amount plus a `balance_direction` enum ("owed" | "credit"), code derives the sign.
- **Choice:** B, same pattern as the tax block. `UtilityFacts.signed_balance()` returns +owed / -credit, or None when the direction is unknown (never a guess).
- **Consequences:** The model reports what is printed and which word applies; code owns the arithmetic convention, in line with "LLM extracts facts, code decides". A credit shown as a debt would arm a wrong payment reminder, so direction is scored as its own field. The p2 results stay as the baseline; the schema change is versioned as p3.

## 007: M0 hold-out round: results and the first real weakness (2026-12-10)
- **Context:** p3 scored 67/67 on L01-L12, but those letters were written by us and the schema was tuned on them, so the number is optimistic. We wrote 11 new letters (H01-H11) with the schema/prompt frozen at p3: other senders and wording, printed minus signs ("-106,05 €"), decoy dates and amounts, Zustimmungsfiktion wording (silence = consent unless you object by a date), a Mahnung, a lawyer letter, a 2-page letter with a decoy on page 1, and a harsher photo effect (more tilt, darker, blurrier, noisier).
- **Result (gemini-3.5-flash-lite, one run, no tuning):** classification 11/11, fields 52/52, deadline recall 10/10, page errors 0, quote mismatches 0, **1 severe deadline error**: H02 (the letter says the Nachzahlung "wird am 05.06.2025 abgebucht"; the model returned that direct-debit date as a `payment_due` deadline). Nothing needs doing on the reader's side on that date. The same trap in L04 had passed in round one, so the prompt rule is not reliable on this wording. Printed minus signs, the Zustimmungsfiktion deadline and the decoy dates were all handled correctly.
- **Choice:** Do not change the prompt in response to this one result and then call the set clean. Record it, and treat "automatic debit dates are not deadlines" as a known weak spot. Fix under a new prompt version (p4), then measure on a third fresh set, plus a few extra debit-date variants.
- **Consequences:** The "LLM extracts facts, code decides" principle covers this: before any reminder is armed, the deadline engine must not rely only on `payment_due`; a later rule can check for direct-debit wording in the quote and show such dates as information, not as a deadline. Sample is small (11 letters, 1 model, synthetic); this is evidence for feasibility, not an accuracy figure. Real letters will be harder.

## 008: Job queue: Procrastinate (Postgres-backed) (2026-12-10)
- **Context:** Upload must return immediately while the slow LLM extraction runs in a worker. Candidates: Procrastinate (jobs in Postgres), Arq (Redis), Celery (broker plus optional result backend).
- **Choice:** Procrastinate. (1) A job is a row in Postgres, so it can be created in the same transaction as the `documents` row: no document without its job, no job without its document (a Redis queue needs an outbox pattern for that). (2) No extra service on a Pi with about 3.7 GB of RAM; Postgres is needed anyway and backups cover the queue. (3) Our load is a few letters a day, far below what `SELECT ... FOR UPDATE SKIP LOCKED` queues handle. (4) Jobs, retries and failures are inspectable with SQL.
- **Consequences:** Smaller community and fewer examples than Celery. Not suitable if throughput ever reaches thousands of jobs per second. Job functions stay plain functions, so switching to Arq or Celery later is work but not a rewrite. Requires psycopg 3.

## 009: Data model v1: documents + pages, UUID keys, explicit state machine (2026-12-10)
- **Context:** First tables for M2. Needs: multi-page letters (decision 005), keep exactly what the model returned, a review gate before anything is trusted (principle: LLM extracts, human confirms, code decides).
- **Choice:** `documents` (UUID pk generated by Postgres, `status`, `doc_type`, `extraction` JSONB = the validated Extraction as returned, provider/model/prompt_version/token counts for later comparison, `error`, timestamps) and `pages` (document_id FK with cascade delete, 1-based `page_number` unique per document, relative `storage_path`, content type, size, sha256). Status is a string with a CHECK constraint (not a native Postgres enum, which is awkward to change in migrations). Legal status moves live in one table, `TRANSITIONS` in `models.py`; `Document.transition_to` raises on anything else, so a document can never reach `confirmed` without passing `needs_review`.
- **Not yet:** a `deadlines` table (M3), cost records (M4), human corrections (stored separately from `extraction` so model output vs. corrected values stays comparable for the M6 eval), users/auth, the job tables (created by Procrastinate's own schema).
- **Consequences:** UUIDs cost a little index size versus integers and are not time-ordered; irrelevant at our scale and they avoid guessable URLs. Files stay on disk, only paths in the DB. Tests build the schema with the real Alembic migrations in a throwaway `mailroom_test` database.

**Update (M2b, 2026-12-10):** transactional enqueue verified. `jobs.enqueue_process_document` runs Procrastinate's INSERT on the SQLAlchemy session's own psycopg connection (`task.configure(connection=raw).defer(...)`). Tests: a commit failure or enqueue failure leaves neither document, job nor files; a contrast test shows that a job inserted over a separate connection survives the rollback (an orphan job).

## 010: Extraction pipeline: safety gate, retries and states (2026-12-10)
- **Context:** M2c connects upload, queue and provider. Two risks: sending real letters to a provider that may train on them, and a flaky provider (429/503) turning documents into silent failures.
- **Choice:** (1) Every document is treated as real unless uploaded with `synthetic=true` (`documents.is_synthetic`). A real document is only sent to a provider whose config says `allows_real_letters`; otherwise it ends `failed` with an instruction, and the provider is not called. The setting `MAILROOM_PROVIDER_ALLOWS_REAL_LETTERS` defaults to false. (2) The adapter has no retry loop: it raises `ProviderBusy` (temporary) or `ProviderError` (permanent). Procrastinate retries `ProviderBusy` (5 attempts, 30 s); the last attempt records `failed`. Permanent errors fail at once. (3) The pipeline locks the document row (`FOR UPDATE`) and treats `processing` as resumable, so retries and duplicate jobs are safe. (4) Alembic ignores `procrastinate_*` objects so autogenerate cannot propose dropping the queue.
- **Consequences:** Dev with a free-tier key needs `synthetic=true` on every upload, which is intended friction. A worker that dies mid-job leaves a document in `processing` until stalled-job handling is added (M5). Only the worker container receives the provider key.

## 011: M3 design: review, one confirmation, reminder defaults (2026-12-10)
- **Context:** M3 turns reviewed extractions into deadlines and reminders. Full note: `docs/m3-design.md`.
- **Choice:** (1) The model's `extraction` stays immutable; a human-approved copy lives in `documents.reviewed` (same schema, whole-object `PUT`). Downstream code reads `reviewed` only; the diff between the two is the correction history and eval data. (2) One confirmation: confirming a document confirms its deadlines, after the human has edited or removed bad candidates; deadlines with engine warnings do not arm reminders. (3) Reminder defaults: objection and cancellation 14 and 3 days before, payment 7 and 2, others 5 and 1, at 09:00 in a configured timezone (`Europe/Berlin`), editable in settings. (4) Deadline rules are a pure function `derive_deadlines(reviewed, today, tz)`, tested with the M0 letters. (5) Notification channel and its privacy trade-off (ntfy vs Telegram, public vs self-hosted server) is deliberately deferred until reminders are built.
- **Consequences:** One state fewer than the original sketch (no per-deadline `proposed`). Reprocessing history (`extractions` table) is postponed until a reprocess endpoint exists. No `user_id` columns yet (single user); revisit before multi-user use.
