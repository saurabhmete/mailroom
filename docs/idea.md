# Mailroom: Expat Paperwork Engine (formerly "Briefkasten")

> Status: idea and design, 2026-11-15. Nothing is built yet.
> Purpose of this file: hand-off document for Claude Code. It records the idea, the decisions already made, the open questions and a milestone plan.

---

## 1. One-paragraph summary

A self-hosted backend (with a thin mobile-first web UI) that turns photos and PDFs of German letters (landlord, health insurance, tax office, utilities) into structured records. For each letter it classifies the type, extracts key facts, writes a short summary in the reader's language (English, Hindi or Marathi), and derives deadlines and actions with reminders. Utility statements also feed a cost history that can be charted. Each user runs their own instance (Docker Compose, runs on a Raspberry Pi) and brings their own LLM API key or a local model. The author's server never holds anyone else's data.

## 2. Why this project (goals)

1. **Primary goal: learn backend engineering** in Python and FastAPI. Kotlin is a possible second implementation or client later.
2. Build a **product the author uses regularly** (expat admin between Germany and India is a steady stream of letters).
3. Produce a **strong portfolio repo** for senior backend roles: architecture diagram, eval results, deployment notes, failure analysis.
4. Non-goals: making money, getting many users, building a SaaS.

Honest note: this space is not empty. Paperless-ngx is a popular self-hosted document system, and community add-ons exist that add LLM tagging and summaries. This project differs by being specific to German letters: deadline and action extraction, summaries in the reader's language, and cost history from utility statements. Treat it as a learning project that is also useful, not as a business.

## 3. Decisions already made

| Topic | Decision | Reason |
|---|---|---|
| Hosting model | **Self-hosted, single-tenant per deployment** | Answers "where does my data stay?" with "on your machine". Avoids running a service holding strangers' sensitive documents. |
| Multi-tenancy / SaaS / billing | **Out of scope** | Complexity and legal burden. May be a separate decision much later. |
| Friends using it | Each runs their own instance. Hosting for a friend on the author's Pi only with their explicit consent. | They would otherwise have to trust the author with their letters. |
| LLM access | **Bring your own key**, or a local model (e.g. Ollama on a GPU machine over Tailscale) | Author never sees keys or letters. |
| Local-first phone-only app | **Rejected for v1** | Removes the backend work, which is the learning goal. Could return later as a client. |
| Backend language | Python + FastAPI first | Matches the learning goal. |
| Remote access | Tailscale or WireGuard, no open ports | Safer than exposing the Pi. |

## 4. Users and core scenarios

- **Primary user:** the author, an Indian national in Germany who receives German letters and needs summaries and deadlines in English.
- **Secondary users:** friends in a similar situation, each on their own instance.

Scenarios:
1. User photographs a letter on their phone and uploads it. A few seconds to minutes later it appears with type, summary, key facts and any deadline.
2. A health insurance notice announces a new premium. The system extracts the old and new rate, the effective date and any response deadline, then creates a reminder.
3. A utility statement (Nebenkostenabrechnung) arrives. The system extracts the line items, consumption (for example heating), period and amount owed or credited. It stores them in a normalized form so costs can be charted year over year.
4. The user opens a "what's due" view and sees upcoming deadlines sorted by date, each with a link to the original letter.
5. The user searches old letters by sender, type or date.

## 5. Key design principles

1. **LLM extracts facts; code decides actions.** The model returns structured fields. Deterministic rules turn them into deadlines, reminders and suggested actions. The model never decides "what to do" on its own.
2. **Never trust extraction blindly.** Every extracted deadline or amount shows its source (page and cropped region or text snippet). The user confirms a deadline before a reminder is armed.
3. **Schema per document type.** Each type has a strict Pydantic schema. A generic fallback type handles everything else (summary only, optional deadline).
4. **Provider-agnostic.** A provider adapter hides the differences between vision LLMs, text LLMs and local models. Output is validated against the schema, with retry and repair on invalid JSON.
5. **Idempotent and replayable.** Re-processing a document with a different model or prompt version must be safe and must keep the history.
6. **Privacy by architecture.** Data stays on the user's server. The only outbound call is to the LLM provider the user configured. The README documents this with a data-flow diagram.
7. **Not legal advice.** The UI says "what the letter says". Deadlines are quoted from the letter, not computed from legal rules.

## 6. Architecture

```
Phone (PWA, camera upload)
        |  over Tailscale / WireGuard
        v
+-----------------------------+
|  FastAPI (api)              |  auth, upload, query, review, config
+--------------+--------------+
               | enqueue
               v
+-----------------------------+      +-----------------------+
|  Worker (job queue)         | ---> | LLM provider (user's  |
|  preprocess -> read ->      |      | key) or local Ollama  |
|  classify -> extract ->     | <--- +-----------------------+
|  validate -> derive actions |
+--------------+--------------+
               v
+-----------------------------+      +-----------------------+
|  Postgres + file storage    |      | Notifier (Telegram /  |
|  (encrypted)                | ---> | ntfy push)            |
+-----------------------------+      +-----------------------+
```

Components (Docker Compose, arm64-compatible images):
- `api`: FastAPI app
- `worker`: background job runner (candidates: Procrastinate on Postgres, Arq, Celery. Decide in milestone 1)
- `db`: Postgres
- `files`: documents stored on disk (SSD recommended, not an SD card), encrypted at rest
- optional: `ollama` or a remote local-model endpoint, and `tesseract` / `ocrmypdf` for the OCR path

## 7. Processing pipeline

States of a document: `uploaded -> preprocessed -> read -> classified -> extracted -> validated -> needs_review | confirmed -> actions_created`, with `failed` reachable from any state.

1. **Upload:** accept JPG, PNG and PDF (multi-page). Compute a content hash and deduplicate.
2. **Preprocess:** orient, crop and enhance phone photos. Split PDFs into pages.
3. **Read:** two interchangeable paths.
   - Path A: send page images directly to a vision-capable LLM.
   - Path B: local OCR (Tesseract or ocrmypdf), then send text to a text LLM.
4. **Classify:** document type plus confidence.
5. **Extract:** type-specific schema, with a source reference for each field (page number and bounding region or quoted text).
6. **Validate:** schema check, date sanity (not in the distant past or future, consistent with the letter date), amount sanity. Low confidence or failed checks go to `needs_review`.
7. **Summarize:** short summary in the user's chosen language.
8. **Derive actions:** rules per type create deadlines, reminders and cost records.
9. **Notify:** push a message when processing finishes or when review is needed.

All LLM calls are logged (model, prompt version, tokens, latency, result hash) but **never** log API keys or raw document text in application logs.

## 8. Document types (start with three)

### 8.1 Utility statement (Nebenkostenabrechnung)
Fields: landlord or property manager, billing period, total costs, prepayments, balance (owed or credit), payment due date, line items (category, amount, allocation basis), consumption values (for example heating units), objection deadline if stated.
Actions: store a cost record per line item, create a "payment due" deadline, feed the cost history chart.

### 8.2 Health insurance notice (premium change)
Fields: insurer, member number (handle as sensitive), old rate, new rate, effective date, response or cancellation deadline if stated, what the letter asks the user to do.
Actions: create a deadline for any stated response window, show a before and after comparison.

### 8.3 Tax office notice (Steuerbescheid or similar) (suggested third type, open for discussion)
Fields: tax year, assessed amount, refund or payment, payment due date, objection (Einspruch) deadline as stated in the letter.
Actions: create deadlines from the dates in the letter. Do not hard-code the objection period. Extract it from the letter text.

### 8.4 Fallback: generic letter
Summary, sender, letter date, any dates that look like deadlines (flagged for review).

Later candidates: rental contract changes, bank notices, insurance renewals, city registration (Meldebehörde) letters, Indian-origin documents.

## 9. Data model (first draft)

- `users` (id, email or username, language preference, notification settings)
- `provider_configs` (id, user_id, provider, model, encrypted_api_key, base_url, is_default)
- `documents` (id, user_id, content_hash, original_filename, mime, uploaded_at, status, doc_type, doc_type_confidence)
- `document_pages` (id, document_id, page_no, file_path, width, height)
- `extractions` (id, document_id, schema_version, prompt_version, model, result_json, confidence, created_at, is_current)
- `field_sources` (id, extraction_id, field_path, page_no, region or snippet)
- `deadlines` (id, document_id, kind, due_date, description, status [proposed|confirmed|done|dismissed], source_ref)
- `reminders` (id, deadline_id, remind_at, channel, sent_at)
- `cost_records` (id, document_id, period_start, period_end, category, amount, currency, unit_value, unit)
- `audit_log` (id, user_id, action, entity, entity_id, at)
- `eval_cases` (id, document_id, expected_json, notes), used only by the eval harness

Even though each deployment is single-tenant, keep `user_id` on user-owned tables. It is cheap and allows a small household or friend group on one instance later.

## 10. API sketch

- `POST /documents` (upload, returns id, enqueues processing)
- `GET /documents`, `GET /documents/{id}` (list, filter by type, sender, date; detail with extraction and sources)
- `POST /documents/{id}/reprocess` (new model or prompt version)
- `GET /deadlines?status=...` and `POST /deadlines/{id}/confirm | dismiss | done`
- `GET /costs/summary?category=&from=&to=` (cost history for charts)
- `GET/PUT /settings/providers` (add, test and select the LLM provider)
- `GET /health` and `GET /metrics`

## 11. Security and privacy

- Single-tenant by deployment. Each user's data lives only on their server.
- API keys encrypted at rest with a master key supplied via a secret file or environment variable. Never logged, never returned by the API after saving.
- Files and sensitive fields encrypted at rest. Full-disk encryption on the host is recommended in addition.
- Auth: password plus TOTP, or rely on the Tailscale identity. Keep it simple for v1.
- No open ports. Remote access via Tailscale or WireGuard only.
- Encrypted offsite backups (for example restic). Test restores.
- Clear UI and README disclosure that letter content is sent to the LLM provider the user chose.
- Optional later: local redaction of IBANs and account numbers before sending text to a cloud model.
- GDPR still applies to anyone hosting other people's data. If the author hosts for friends, get explicit consent and keep it informal and small. This is not legal advice. Read up on it before widening use.

## 12. Evaluation plan (the portfolio centerpiece)

- Build an eval set from real letters (the author's and consenting friends'), photographed as they would really be uploaded. Store labeled expected JSON per letter. Keep the set out of the public repo.
- Metrics:
  - classification accuracy
  - per-field exact match and tolerance match (amounts, dates)
  - **deadline precision and recall**, with a "severe error" metric for a wrong date (worse than a missing date)
  - cost per document and latency
- Compare: vision path vs OCR path, different models, local vs cloud, prompt versions.
- Publish aggregate results and a failure analysis in the README (without any personal data).

## 13. Milestones

- **M0 (about 1 hour): feasibility test.** Photograph 10 real letters. Send each to a vision model with a prompt asking for type, key facts and deadlines as JSON. Judge by eye. If it is mostly right, continue. If not, note why, because it may change the design.
- **M1: skeleton.** Repo layout, Docker Compose (api, worker, db), migrations, settings, health check, CI, pre-commit. Choose the job queue.
- **M2: one document type end to end.** Upload, read, classify, extract (utility statement), store, view. Provider adapter with one provider.
- **M3: review and deadlines.** Source snippets, confirm flow, deadline engine, reminders with Telegram or ntfy.
- **M4: more types and cost history.** Health insurance notice and the third type, normalized cost records, chart endpoint, summaries in other languages.
- **M5: hardening and deployment.** Run on the Raspberry Pi, Tailscale access, encrypted storage, backups and restore test, structured logging, metrics.
- **M6: eval and polish.** Eval harness, model comparison, README with architecture and data-flow diagrams, published results, a short write-up.
- **Later (optional):** PWA polish, local model path via the GPU machine, Kotlin client or Android share-sheet integration, end-to-end encrypted backup or sync service, more document types.

## 14. Explicit non-goals

- A hosted multi-tenant service, billing, or user acquisition
- Legal or tax advice
- Auto-sending replies or making payments
- Perfect OCR of handwriting
- Competing feature-for-feature with Paperless-ngx

## 15. Open questions

1. Which third document type is most useful in practice (tax office, bank, insurance renewal)?
2. Which job queue: Procrastinate (Postgres-based, fewer moving parts), Arq (Redis), or Celery?
3. Vision path vs OCR path: which is more accurate on real phone photos, and which does the Raspberry Pi handle well? (The M0 test and later eval answer this.)
4. How accurate is a local model on German letters compared to a cloud model?
5. Is a PWA enough for camera upload and review, or is a thin Android share-target worth adding later?
6. Which Raspberry Pi model and storage is the deployment target? (Affects OCR and database choices.)

## 16. How to work on this with Claude Code (learning-first)

The goal is learning backend engineering, not just shipping code. Suggested working rules for the Claude Code session (put these in `CLAUDE.md`):

- Explain the concept and the trade-offs before implementing anything non-trivial.
- Work in small steps. After each step, stop and let the author read, run and understand the code.
- Prefer the author writing the core logic (pipeline states, deadline rules, schema validation) with Claude reviewing. Claude can write boilerplate, tests and configuration.
- Every design decision gets a short entry in `docs/decisions.md` (context, options, choice, consequences).
- Write tests alongside the code, especially for the deadline engine and schema validation.
- Never commit secrets, real letters or personal data. Use synthetic or redacted samples in the repo.
- Keep the README honest about limitations and accuracy.

## 17. Suggested repository layout (starting point)

```
mailroom/
  CLAUDE.md
  README.md
  docker-compose.yml
  docs/
    decisions.md
    architecture.md
    data-flow.md
  app/
    api/            # FastAPI routers
    core/           # config, security, logging
    db/             # models, migrations
    pipeline/       # preprocess, read, classify, extract, validate, actions
    providers/      # LLM provider adapters
    schemas/        # Pydantic schemas per document type
    worker/         # job definitions
  eval/             # eval harness (data kept out of git)
  tests/
```
