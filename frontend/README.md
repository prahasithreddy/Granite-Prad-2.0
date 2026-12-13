# Granite frontend

Local-first buyer intelligence UI for the separately implemented FastAPI backend. React, Vite, strict TypeScript, React Router, TanStack Query, and Lucide. No sample records, browser registration, default accounts, campaigns, or sending features.

## Run and validate

Run these commands from this `frontend` directory (Node **22.13+ in the 22.x line, 24.x, or 26+** and npm required; Node 24 LTS recommended):

```sh
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. Start the backend separately on `http://127.0.0.1:8000`. Vite proxies `/api` without rewriting the path or origin. Use the same browser hostname consistently; do not switch between `localhost` and `127.0.0.1` for a session. The backend must allow the development frontend Origin for CSRF/origin validation. Create your initial administrator using the backend's documented interactive CLI. This frontend does not invent a CLI command or provide default credentials.

```sh
npm test
npm run lint
npm run build
npm run preview
```

`npm test` runs Vitest with jsdom and Testing Library. All API responses in tests are mocked; tests never contact a live backend. `npm run build` runs the strict TypeScript check and writes the production bundle to `dist/`. `npm run preview` is a local build check, not a production server; it also proxies `/api` to port 8000. `npm run test:watch` enables interactive test watching.

## Architecture

- `src/features/auth`: initial cookie session restore, login/logout, role policy, in-memory CSRF.
- `src/features/dashboard`: authoritative API counts, countries, priorities, recent buyers/jobs.
- `src/features/buyers`: debounced search/filtering, manual source-backed intake, details, contacts, assessments, optional labelled AI interpretation.
- `src/features/products`: configurable product create/update, with no business-specific defaults beyond draft and IN/GB in the form.
- `src/features/discovery`: product-led India/UK search, product/market selection, policy acknowledgement, run history, candidate reasons/provenance and search/collection job polling every five seconds. No company URL input.
- `src/features/settings`: read-only architecture/Groq information and admin-only audit.
- `src/components`: layout, semantic tables, native accessible dialog, states, and shared form components.
- `src/lib`: async API helper, Query setup/mutation invalidation, safe source-link and date formatting.
- `src/types`: backend request/response interfaces.

## Backend contract

All JSON requests use `/api/v1`. Cookies use `credentials: 'same-origin'`; requests opt out of the browser HTTP cache. No tokens, credentials, records, or API keys are persisted in localStorage/sessionStorage/IndexedDB. Query data and CSRF are held in memory only. There is no service worker or offline data persistence. Local-first means the backend/database run locally, not that the UI works without the backend.

- Session restore: `GET /auth/me`; login: `POST /auth/login` with `{email,password}`; logout: `POST /auth/logout`.
- All non-GET calls except login require the loaded `X-CSRF-Token`. Missing tokens fail closed before fetching. A protected 401 clears session/CSRF and the Query cache and routes back to login; a failed login retains its own error message.
- String and Pydantic-array `detail` errors are displayed accessibly. Network failures, unexpected proxy responses, loading, empty, and refresh failures have distinct states. Requests time out after 30 seconds; queries accept cancellation. Mutations are never retried automatically.
- Product creation/updates submit only ProductInput fields, never IDs or timestamps. Countries and keywords are editable comma-separated strings converted to arrays.
- Buyer searches send `q`, `country`, and `priority` and explicitly identify the 200-result limit. Manual buyer intake requires a source URL and excerpt. Blank website is `null`; blank buyer category becomes `Unknown`.
- Contacts submit only name/email/role/source_url. No verification flags are sent. Scores, priorities, confidence, verification, match levels, and reasons are displayed as returned by the backend without invented scales or frontend scoring.
- Discovery submits product ID, selected IN/GB countries, 1–10 candidate limit per country and `policy_acknowledged` to `/discovery/runs`. It reads provider/worker status, runs and run details. The worker discovers URLs and schedules collection. Search jobs have nullable URLs and a `payload.query`; their completion is not company verification. The UI shows provider errors, no coverage guarantee, rejected/duplicate candidates and target market versus verified location.
- AI controls are available only to editing roles and disabled unless settings confirm Groq is enabled. The external inference boundary is disclosed. AI text is rendered as plain text, never HTML or factual record updates.
- Audit is fetched only for admins. No settings writes or secret input fields exist.
- Excel export is a normal authenticated GET download link to `/api/v1/exports/workbook`. The backend must return the XLSX content and an appropriate Content-Disposition header. Native browser downloads handle errors independently of the JSON helper.

Admins/analysts see mutation controls. Sales/viewers are read-only for this increment; **server-side RBAC remains mandatory**. Session cookies should be HttpOnly, SameSite, and Secure when served over HTTPS. Origin validation, session expiry, password hashing, rate limits, URL/SSRF validation and source policy enforcement remain backend responsibilities. UI URL checks are not a security boundary.

## Production serving

Serve `dist/` and the API on the same origin using FastAPI or a reverse proxy. Route `/api/*` to the backend before the SPA fallback; serve `index.html` for frontend navigation paths such as `/buyers/:id`. Do not redirect unknown API routes to the SPA. Vite's proxy is development/preview-only. Keep private API responses non-cacheable. This bundle contains no backend credentials and requires no frontend environment variables.

DM Sans is bundled from the open-source Fontsource package and served locally; there are no CDN fonts or runtime third-party asset requests. Discovery collection and optional hosted Groq inference are separate backend network operations. Layout supports small screens, keyboard navigation, visible focus, reduced motion, semantic forms/tables, native dialog focus management, and an accessible skip link.

## Integration status

Implemented against the supplied contract with no intentional endpoint or payload deviations. Automated tests use contract fixtures, not proof of live backend interoperability. Validate real cookie/CSRF/origin behavior, administrator provisioning, worker execution, optional Groq errors, and the XLSX download against the completed backend before deployment. No root documentation or backend code is owned or modified by this frontend.