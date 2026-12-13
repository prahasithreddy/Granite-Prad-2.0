# Project closure: required functionality

**Date:** 13 December 2026 · **Database migration:** `0007` (applied automatically by `granite init`, which every start script runs)

The closure scope required three capabilities to be fully operational. All three are implemented, connected to each other in the application, and covered by automated tests.

| # | Requirement | Status | Where in the app |
|---|---|---|---|
| 1 | Product demand identification across industries and geographies | Delivered | **Market Demand** (new page), **Discovery** |
| 2 | Buyer identification: company details, email addresses, contact numbers | Delivered | **Buyers**, buyer detail page |
| 3 | Email integration: initiate and send emails from the platform | Delivered | **Buyers → Email selected**, buyer detail page, **Email** page |

---

## 1. Product demand identification

**What it does.** For any product in the catalogue, the platform searches the web in the countries and industries you choose. It checks each company website it finds and then scores how strong the demand evidence is, per market, per industry and per market × industry combination.

**How to use it.**
1. **Products:** create or activate the product with a few search keywords. Target countries are optional; leave them empty to allow every country.
2. **Discovery:** choose the product, any number of countries, and one or more industries/buyer types. The ten built-in options include importers and distributors, wholesalers, retailers, manufacturers, fabricators, construction contractors, architects and designers, real estate developers, hotels and hospitality, and government tenders. You can also type your own, such as "hospital procurement". Start the run. One run can contain up to 60 searches (countries × industries).
3. **Market Demand:** shows every product with its demand level. Select a product to see:
   - an overall score, the strongest market, the strongest industry, and how many potential buyers were found with an email or phone;
   - **Demand by market** and **Demand by industry** tables, each linking to the matching buyers;
   - a **Market × industry** heatmap;
   - **Buying signals found:** search results that name the product together with words such as *importer*, *distributor*, *wholesale*, *tender* or *looking for*, with the source link.

**How the score works (0–100).** 35% volume of relevant companies found (10 or more earns the full 35%), 30% share of checked websites that really mention the product, 20% share of search results with buying/import signals, 15% share of relevant companies with a published email or phone. Levels: High ≥ 60, Medium ≥ 35, otherwise Low. Each row also shows a confidence level based on how many websites were checked. The full explanation appears on the page.

**What changed to make this work.**
- Search now uses the right region for **every country**. Previously everything outside India was searched with UK settings.
- Runs record the industries searched, and each company found is labelled with the industry it was found under. That label becomes the buyer's industry, recorded as unverified evidence.
- New demand-scoring service and API (`GET /api/v1/demand`, `GET /api/v1/demand/{product_id}`).
- The Overview dashboard now shows each product's top countries instead of a fixed India/UK split.

## 2. Buyer identification

**What it does.** Every relevant company found becomes a buyer record with its name, website, country, industry, description, address and published contacts (named people and roles where published, emails, phone numbers, WhatsApp and social profiles). Every item carries a link to the page it came from.

**What changed.**
- **Contact page follow-up.** Contact details are often on a separate *Contact* or *About* page rather than the page a search finds. When the first page lacks an email or phone, the platform now opens up to two of the company's own Contact/About pages and adds what they publish. It recognises these pages in several languages (contact, kontakt, contacto, contatti, impressum, and others). The usual safeguards still apply to these pages: robots.txt is respected, only public addresses are fetched, there is a size limit, and failures are retried.
- **Buyer directory** now shows each company's primary email (click to email) and phone (click to call) directly in the list. It can also be filtered by **industry**, as well as product, country and match quality. Filters are part of the page address, so the Market Demand links open a pre-filtered list.
- One shared contact-merging routine now serves new collections, refreshes and contact-page follow-ups, so the same contact is never stored twice.

## 3. Email integration

**What it does.** Users with edit rights can send email from the platform through the company mailbox configured on the server (Office 365 by default).

- **One contact:** from a buyer's page, as before. The suggested email now describes the product the company was found for, using the product's own name, variety, finish and description, rather than a fixed granite text.
- **Many buyers at once (new):** in **Buyers**, tick up to 25 companies and choose **Email selected**. Pick the product to introduce, then edit the subject and message. Placeholders such as `{{greeting_name}}`, `{{company}}`, `{{country}}` and `{{product}}` are filled in separately for each company. The platform sends to each company's best published address (a named person with a role first) over one mail-server connection.
- **Safeguards:** companies with no email are skipped and listed. By default, an address that was emailed successfully in the last 7 days is skipped (configurable: 7 days, 30 days, or always send). The same address is never emailed twice in one batch. Every send, successful or failed, is logged, audited and added to the buyer's evidence. The results screen shows sent, failed and skipped for each company.
- **Status shown honestly:** Settings now shows email outreach as *Enabled* only when the mailbox is configured, and the composer warns when it is not.

**Configuration required.** Set `SMTP_PASSWORD` (and, if different, `SMTP_USER` / `SMTP_FROM_EMAIL`) in `backend/.env`. For Office 365 the mailbox must have *Authenticated SMTP* enabled. If it doesn't, the platform shows the exact admin-centre steps.

---

## Verification

| Check | Result |
|---|---|
| Backend automated tests (`pytest`) | **101 passed**, including 14 new tests for these three capabilities |
| Frontend automated tests (`vitest`) | **76 passed**, including 4 new tests for Market Demand and bulk email |
| Frontend type check and production build | Passed |
| Migration on a copy of the current database | 0006 → 0007 upgraded, integrity check OK, all 33 buyers / 148 contacts / 10 runs preserved |
| Demand report on existing data | Works on runs made before this change (their companies are grouped under a "General" industry). Example: *Kashmir White Granite* scores 90 (High), with India 97 and the United Kingdom 84 |

The new tests use synthetic data and simulated search engines and mail servers. They cover: country-specific search regions, industry × country query generation and the 60-search limit, demand ranking and buying-signal detection, the "not scanned" state, contact-page discovery and enrichment end to end, no follow-up when details are already present, industry filtering, primary email/phone in the directory, personalised bulk sending with skips and duplicate protection, viewer accounts being unable to send, product-specific templates, unconfigured-mailbox handling without any network call, and HTML escaping of message text.

No real search request or real email was sent during verification.

## Limits to keep in mind

- **Search coverage depends on free public search engines** (DuckDuckGo, then Bing). If both block a request, the run reports that coverage was unavailable; it never reports that no buyers exist. No blocking is bypassed and no paid service is used.
- **The demand score compares evidence; it is not a forecast.** It shows where the platform found the most relevant, reachable companies and buying signals for a product. It does not measure market size or sales volume. Small samples are marked low confidence.
- **Contacts are published details, not verified mailboxes.** An address can be valid in format and still bounce.
- **Industry labels** reflect the segment a company was found under, which may need correcting on review.

## Technical change list

Backend
- `app/providers/discovery.py`: per-country DuckDuckGo regions and Bing markets.
- `app/models/discovery.py`, `migrations/versions/0007_demand_industries.py`: `industries` on runs, `industry` on candidates.
- `app/api/schemas.py`: `industries` on discovery input; new `BulkEmailInput`.
- `app/services/discovery.py`: country × industry queries, 60-search limit, industry carried to candidates.
- `app/services/demand.py`, `app/api/demand.py` (new): demand scoring and endpoints.
- `app/providers/extraction.py`: `contact_page_links()`.
- `app/services/buyers.py`: shared `merge_contacts()`, new `enrich_contacts()`.
- `app/services/jobs.py`: `enrich_contacts` job kind, contact-page queueing, buyer industry from the search segment.
- `app/api/buyers.py`: primary email/phone, `category` filter, `/buyers/categories`.
- `app/services/email.py`: batch sending over one connection, configuration check, product-aware and placeholder templates, HTML-escaped message body.
- `app/api/emails.py`: `POST /emails/bulk`, `GET /emails/bulk-template`, product-aware `/emails/template`.
- `app/api/operations.py`: per-product top countries; `outreach_enabled` reflects SMTP configuration.
- Tests: `tests/test_closure_features.py` (new); `tests/test_migrations.py` expects version 0007.

Frontend
- `features/demand/DemandPage.tsx`, `demand.css` (new) and the **Market Demand** navigation entry.
- `features/discovery/DiscoveryForm.tsx`, `RunDetail.tsx`, `lib/industries.ts`: industry selection and display; product preselected from Market Demand.
- `features/buyers/BuyersPage.tsx`, `BulkEmailComposer.tsx` (new): contacts in the list, industry filter, selection and bulk email.
- `features/settings/SettingsPage.tsx`, `features/dashboard/DashboardPage.tsx`, `types/index.ts`: outreach status, top countries, new types.
- Tests: `src/test/closure.test.tsx` (new); discovery tests updated for the "Product" label and the industries in the payload.
