# Granite Buyer Intelligence

Local-first buyer research workspace: **React + Vite + TypeScript** frontend and **Python FastAPI + SQLite** backend. No Redis, Docker, external database, paid data API or Groq account is required for the core workflow.

## Status and boundaries

The three project-closure capabilities are operational. See **[docs/project-closure.md](docs/project-closure.md)** for what each does, how to use it and how it was verified:

1. **Product demand identification:** for any product, in any country and any industry/buyer type, with a Market Demand report scoring each market, industry and market × industry combination.
2. **Buyer identification:** companies with website, industry, address, published email addresses and phone numbers, including automatic follow-up of each company's Contact/About pages.
3. **Email integration:** send from the platform to one contact or to up to 25 selected buyers at once (personalised), with logging, duplicate-send protection and evidence on each buyer record.

**Boundaries that still apply:** search uses free public engines (DuckDuckGo, then Bing). If both block a request, the run shows that coverage is unavailable; it never claims that no buyers exist, and no bypass is attempted. Contacts are *published* details, not mailbox-verified. The demand score ranks the evidence collected; it is not a market-size or sales forecast. Email sending needs the SMTP mailbox password in `backend/.env`. Optional AI summaries are labelled interpretations, never facts.

## Project layout

```text
backend/
  app/
    api/          # versioned routes, validation, role/session dependencies
    core/         # configuration, security, persistence, middleware
    models/       # identity, intelligence, operational models
    providers/    # bounded public HTTP acquisition, HTML extraction, Groq
    services/     # intake, assessment, export, audit and job execution
    cli.py        # migrations, interactive users, draft products, backups
    worker.py     # separate local durable-job worker
    main.py       # FastAPI factory and production SPA serving
  migrations/     # versioned, frozen schema changes
  tests/          # isolated tests and opt-in browser smoke harness
frontend/
  src/
    features/     # auth, buyers, products, dashboard, discovery, settings
    components/   # reusable accessible UI/layout
    lib/          # API client, query management, safe formatting
    types/        # frontend API types
docs/
decision.md       # append-only before/after decisions
progress.md       # append-only implementation/check history
```

## Prerequisites

- Python **3.12+** (validated here on 3.12.3).
- Node **24 LTS recommended**, npm (validated here on Node 24.19.0).
- Internet for package installation; internet is also needed for optional collection/Groq. Installed application CRUD/review/export is local.
- Use one consistent hostname, preferably `127.0.0.1`. Do not alternate localhost/127.0.0.1 during a session.

## Install and initialize

From the project root:

```sh
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip uv
.venv/bin/uv sync --locked --extra dev --inexact
.venv/bin/granite init
.venv/bin/granite create-user --email YOUR_EMAIL_ADDRESS
```

Enter a unique password **directly into the terminal** when prompted. Passwords are not echoed; never put them in chat, command arguments or source files. No default account is created. The CLI defaults to admin; `--role analyst`, `--role sales`, or `--role viewer` creates additional roles. Creation requires local OS access.

`uv` is an open-source local package manager, not an external runtime service. It installs the committed lock. A conventional alternative is `.venv/bin/python -m pip install -e '.[dev]'`, but that resolves version ranges rather than reproducing the lock.

Optional: `.venv/bin/granite seed-products` adds five draft categories from the supplied requirements, with no fabricated product specifications. Activation and matching keywords are operator decisions.

Install the frontend separately:

```sh
cd ../frontend
npm ci
```

## Run for development

Use three terminals:

```sh
# Terminal 1, from backend/
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2, from backend/
.venv/bin/python -m app.worker

# Terminal 3, from frontend/
npm run dev
```

Open **http://127.0.0.1:5173**. Vite proxies `/api` to the backend; cookies and CSRF use the same browser origin. Keep the worker running to execute product searches and automatically queued collection jobs. A stopped/sleeping laptop cannot execute jobs. In this workspace, the current launch task uses **http://127.0.0.1:8766** because other services occupy default ports; use that compiled same-origin app unless you also change the development proxy.

## Run the compiled local app

```sh
# From frontend/
npm run build

# From backend/, first terminal
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

# From backend/, second terminal
.venv/bin/python -m app.worker
```

Open **http://127.0.0.1:8000**. FastAPI serves the compiled frontend and API on one origin. Node is not needed to serve an existing build. Start/restart FastAPI after building so the asset mount is available. Use one web process and one worker for the initial local deployment; do not expose this configuration to the internet.

## Production deployment (2–3 team members)

> **Deploying to `granite.rhinoforge.com`?** Follow the step-by-step runbook:
> **[docs/deployment-guide.md](docs/deployment-guide.md)** — VPS purchase,
> GoDaddy DNS, server hardening, deploy, backups, updates and troubleshooting.

The recommended production target is **one small Linux VPS + Docker Compose +
automatic HTTPS** (~$4/month on Hetzner CX22). The stack ships ready to run:

- `entrypoint.sh` — container modes: `migrate`, `web`, `worker`, `backup`, `all`.
- `docker-compose.yml` — API + SPA, job worker, nightly backup, Caddy (TLS).
- `deploy.sh` — installs Docker, writes `.env`, builds, starts, verifies.
- `.env.production.example` — every setting you need to change.

```sh
cp .env.production.example .env    # set DOMAIN, admin email + password
sudo ./deploy.sh
```

See the complete **[Production Deployment Guide](docs/deployment-guide.md)**
for server selection, DNS, updates, backup/restore, hardening and
troubleshooting.

## Configuration and Groq

Defaults work without an environment file. For customization, copy [backend/.env.example](backend/.env.example) to a local `.env` file in the backend directory (ignored by Git). Relative database paths are resolved against the backend directory, not the terminal's working directory.

- `GRANITE_GROQ_API_KEY`: enter locally, never in the frontend or chat.
- `GRANITE_GROQ_MODEL`: model ID available to your account; no invented/default model assumption.
- `GRANITE_GROQ_DAILY_LIMIT`: local request limit, including failed calls (default 20).
- `GRANITE_SECURE_COOKIES`: false for local HTTP; true only with reviewed HTTPS setup.
- `GRANITE_ALLOWED_ORIGINS`: JSON list of explicitly permitted browser origins.

Groq is a requested **hosted-service exception** to local/open-source operation. Review its current free-tier/account/model/processing terms before enabling. The application never falls back to another paid provider. A local request quota does not guarantee the provider will not bill an account; enforce free-only use in your provider account too. No real Groq request has been made during implementation validation.

Only bounded source excerpts are submitted, with basic email/phone redaction. This is **not comprehensive anonymization**: names or other personal information can remain in public text. Obtain the appropriate review before enabling inference. No model output changes source facts, contacts or quantities.

## Workflow

1. Create an approved product with configurable keywords; leave unsupported product claims blank.
2. In **Discovery**, select the product, any countries, the industries/buyer types to target and a candidate limit. Acknowledge the responsible-research policy and start. **No company URLs are required.**
3. The worker builds country/product/buyer-role queries, searches the public provider, records candidates, and queues their pages automatically. Review run queries, search failures, rejected/duplicate candidates and collected records. Extracted page titles/names and target-country labels are unverified; collection does not independently validate legal identity, actual company location or purchasing activity.
4. Contacts published on the company page, and on up to two of its Contact/About pages, are added automatically. Add others manually. Syntax validation is not deliverability verification.
5. Open **Market Demand** to compare markets and industries for the product, then follow the links to the buyers in each.
6. In **Buyers**, filter by product, country or industry, select companies and choose **Email selected**. Or email one contact from the buyer's page.
7. Run an assessment after catalogue/rule changes. C means a relevant unverified candidate; D means missing evidence or review needed. A/B and live outreach require later verification workflows.
8. Export the 13-sheet workbook. Future-module worksheets intentionally contain headers only, not fabricated records.

## Validate

```sh
# backend/
.venv/bin/pytest -q
.venv/bin/ruff check app migrations tests

# frontend/
npm test
npm run lint
npm run build
npm audit --omit=dev
```

See [validation notes and remaining work](docs/implementation-status.md). All automated business fixtures are synthetic and isolated. Real India/UK source coverage and lead accuracy still need a reviewed pilot.

## Operations

- Run `.venv/bin/granite backup /ABSOLUTE/PATH/TO/NEW_BACKUP.sqlite3` from the backend directory. Existing files are never overwritten. Store backups on encrypted media.
- Restore with web and worker stopped: preserve the current database, restore the complete checked backup to the configured database path, clear only the old stopped database's WAL/SHM files, reapply migrations, check integrity and permissions, then restart. Never swap live SQLite files or copy only a live WAL-mode database file.
- `.venv/bin/granite disable-user --email ACCOUNT_EMAIL` disables a compromised account and revokes its sessions without deleting the database. OS access is the administration trust boundary.
- Bound collection: one page per job, HTTP(S) public hosts only, robots checks, 1 MB decompressed response limit, 90-second total collection timeout, three attempts for transient failures, 100 active queued jobs.
- Product discovery: at most two searches per selected country and 1–10 accepted candidate domains per country per run. Excluded directories/social sites remain rejected candidates. Searches and page collection are separate durable jobs; a successful search is not a verified buyer. Query keywords are snapshotted. Existing same-domain records are flagged as duplicates without merging.
- `GRANITE_DISCOVERY_ENABLED` disables new/search jobs; `GRANITE_DISCOVERY_BUYER_TERMS` configures the bounded role-search terms; `GRANITE_DISCOVERY_EXCLUDED_DOMAINS` configures non-company-source exclusions. No search API key is required. Search-provider and company-site terms still apply.
- Do not place the live database on a network drive or cloud-synced folder. Local application RBAC does not protect against someone who has full OS/database-file access. FileVault/encrypted backups are recommended.
- API/worker logs go to the console with request/job identifiers and no logged passwords, API keys or raw page bodies. Rotating/persistent operational logging is later hardening work.

## Historical records

- [Original architecture proposal](docs/architecture-review.md) — preserved; the frontend choice is superseded by D002.
- [Decision history](decision.md) — append-only changes, reasons and consequences.
- [Progress history](progress.md) — append-only observed work/results.
- [Backend details](backend/README.md) and [frontend details](frontend/README.md).