# Granite backend

Python FastAPI, SQLAlchemy 2, SQLite WAL, Alembic. Start with the [root setup guide](../README.md). Production runtime is the application and a separate worker on one host; no broker or cloud database.

## Boundaries

- `api`: request validation, session/role dependencies and HTTP responses. Version prefix `/api/v1`.
- `services`: authoritative intelligence/intake/job/export logic; shared with worker.
- `providers`: external collection/LLM boundaries. No provider can mark facts verified or send mail.
- `models`: identity, intelligence and operational persistence.
- `core`: settings, transactions, sessions, security and request size controls.
- `migrations`: explicit schema history; startup refuses an unmigrated database.
- `tests`: disposable migrated databases, no network by default, synthetic fixtures only.

Domain records retain UUIDs, UTC ISO timestamps, raw source IDs and source excerpts. `FACT` is an observed/source-supplied assertion, not independent verification. SQLAlchemy model defaults apply in application writes; migrations deliberately do not inject fake business defaults or seed users.

## API overview

| Method/path under `/api/v1` | Access | Purpose |
|---|---|---|
| POST `/auth/login` | Anonymous, throttled | Email/password → HttpOnly session cookie and CSRF token |
| GET `/auth/me` | Session | Current identity and CSRF token |
| POST `/auth/logout` | Session + CSRF | Revoke current session |
| DELETE `/auth/sessions` | Session + CSRF | Revoke all sessions belonging to the caller |
| GET `/products` | Any authenticated role | List up to 500 configured products |
| POST `/products` | Admin/analyst + CSRF | Create product |
| PATCH `/products/{id}` | Admin/analyst + CSRF | Replace editable product fields (complete ProductInput) |
| GET `/buyers` | Any authenticated role | Search by q/country/priority, maximum 200 rows |
| POST `/buyers` | Admin/analyst + CSRF | Source-backed manual intake with exact-payload idempotency |
| GET `/buyers/{id}` | Any authenticated role | Evidence, contacts, assessment and optional AI interpretation |
| POST `/buyers/{id}/contacts` | Admin/analyst + CSRF | Sourced contact; mailbox status Unknown |
| POST `/buyers/{id}/assess` | Admin/analyst + CSRF | New append-only assessment snapshot |
| POST `/buyers/{id}/ai-summary` | Admin/analyst + CSRF | Optional externally processed interpretation |
| GET/POST `/jobs` | Read: authenticated; write: editor + CSRF | Up to 100 recent jobs / queue one public HTML URL |
| GET `/discovery/provider` | Authenticated | No-key search configuration, limits and worker status |
| GET `/discovery/runs` | Authenticated | Latest 30 product discovery runs and outcome counts |
| POST `/discovery/runs` | Admin/analyst + CSRF | Product ID, countries, per-country limit, policy acknowledgement; no company URL |
| GET `/discovery/runs/{id}` | Authenticated | Query snapshot, candidates, source URLs/reasons and child jobs |
| GET `/dashboard` | Authenticated | Database counts and recent records |
| GET `/settings` | Authenticated | Nonsecret local/Groq/worker status |
| GET `/settings/rules` | Authenticated | Current bounded qualification settings |
| PUT `/settings/rules` | Admin + CSRF | Update rule version; reassess records explicitly |
| GET `/audit` | Admin | Most recent 100 audit events |
| GET `/exports/workbook` | Authenticated | 13-sheet XLSX, source/cell injection-safe text |

`GET /api/health` reports process/database health without personal records. Interactive API docs/schema endpoints are disabled by default; this table and typed request schemas document the current interface. Unknown `/api/*` paths return JSON 404, never the SPA.

Session cookies are HttpOnly, SameSite=Strict and expire after eight hours by default; Secure is configurable for HTTPS. Mutations require `X-CSRF-Token`; login additionally rejects unapproved browser origins. Passwords are opaque (never trimmed). Account/IP login quotas are SQLite-backed. Administrative configuration never returns secrets.

## Jobs and acquisition

Enqueue only after confirming permitted collection and source terms. This confirmation is audited, not a substitute for legal review. The worker uses short `BEGIN IMMEDIATE` claims/mutations, expiring ownership tokens, recovery of crashed work and bounded retry scheduling. Raw HTML is committed before parsing; parse failures retain evidence. No unsafe networking occurs on an API request.

SSRF validation rejects non-public literals, encoded/ambiguous numeric host formats, URL credentials and nonstandard ports. A custom resolver validates **all answers on the actual aiohttp connection path**; DNS cache/proxy environment use is disabled. Every redirect destination is revalidated; content robots policy is checked before destination acquisition. Redirects, response size and total task duration are bounded. Long robots delays conservatively stop acquisition rather than ignoring policy. Only HTML is supported initially; no JavaScript browser bypass, CAPTCHA solving or authenticated scraping.

The primary workflow is **product → selected IN/GB markets → search jobs → discovered candidates → automatic collection**. No company URL input is required. An active catalogue product with search keywords is required; users configure business products, not company lists. Empty product target-country settings mean unrestricted within the two supported markets. The earlier `/jobs` URL endpoint remains available for operator compatibility, not the main UI.

`providers/discovery.py` defines a replaceable search interface and initial no-key DuckDuckGo HTML adapter. It uses the same SSRF/robots-protected collector, does not spoof identity or solve access challenges, and reports changed result layouts as failures. Queries snapshot product keywords/name plus configured role terms, with two searches per country by default. Raw search HTML, candidate query/source/snippet, rejection reasons and collection-job lineage are retained in migration 0002 tables. Jobs support nullable URLs for product searches and reference their run/candidate.

At most 1–10 non-rejected candidate domains per country are accepted into a run. Marketplace/social/directory exclusions are configurable. Same-domain candidates are deduplicated within each market/run; existing records are flagged, not merged. Candidate pages that lack configured product keywords are rejected without creating buyer records. Search results are never copied straight into verified company facts. The first page heading/title remains an unverified name candidate, and the search target country is **not verified company location**. One page is collected per company job; deeper contact crawling and identity/location verification remain future work.

Source policy acknowledgement is not legal consent for unknown websites. Robots permission alone is not a licence. On 2026-09-21 live probes for both markets received HTTP 202 from the free provider. This is reported as unavailable coverage, with no bypass or alternate restricted endpoint fallback. No claim of successful live India/UK coverage is made. Tests exercise both-market success, rejection, duplicate handling and unavailable-source paths through controlled responses.

## Rule/AI limitations

Editable weights describe completeness. Product matching is deterministic keyword evidence, not semantic purchase intent; negation and broader context need human review. No A/B verification workflow exists yet. Stale source observations do not match even if a fresh contact was added. Changing products/rules flags old detail assessments as stale; lists/dashboard/export still contain last recorded snapshot values until reassessment.

Groq is disabled without both backend key and model. A SQLite-reserved daily request budget includes failed calls. Prompts have no tools; output is length/type validated and stored only as `AI_INTERPRETATION`. There is no guarantee that prose is hallucination-free; it must be reviewed. Live provider access is untested without a user-supplied account. No automatic retry or paid fallback occurs.

## Schema changes and upgrades

Install locked dependencies, back up, stop web/worker, review migrations, run `granite init`, run tests against a restored copy and restart. Add a new Alembic revision for schema changes; do not edit applied migration history. Tests compare model metadata to the migrated schema.

The first schema intentionally implements the current slice, not empty tables for every future feature. Rich product specifications, general identifiers, source licensing registry, separate staging review, contact verification history, merge history and outreach tables require subsequent migrations.