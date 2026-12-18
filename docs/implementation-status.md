# Implementation verification — 6 December 2026

## P04 update — 9 December 2026

P04 adds the integrated Studio workspace, entrance-aware drawing resolution, validated SVG regions and exact-version PDF authorization. The shared Explorer includes synchronized selection and dynamic apartment presentations. Engineering decisions, construction releases and restoration use the existing architectural version lineage.

The independent fictional onboarding passed using the application UI. Local verification recorded 113 Pytest, 24 Vitest and 33 Playwright passes. Ruff, Mypy, TypeScript, ESLint, the production build and the Alembic schema check passed. The [P04 implementation report](p04-implementation-report.md) links evidence and states the client dependencies. The authoritative v2.1 source and official website integration verification remain open.

Verified on an isolated fictional database and local production frontend build.

- Backend 70 tests passed.
- Playwright 9 tests passed, covering seven workspaces, mobile landing and polygon publication/exploration.
- Production build, TypeScript and Ruff passed.
- ESLint reports one image optimization warning.
- Mypy execution is blocked by Windows Application Control.

Screenshots are in docs/screenshots.

Implemented increments include role dashboards, persisted request routing, stricter reservation approval, private architectural uploads and polygon editing, published public geometry, unit-specific plan downloads, homepage CMS drafts/publication, map and price visibility settings, sitemap/noindex, staff TOTP enrollment/recovery codes, encrypted email queue and PostgreSQL shared throttling.

Migrations 0004–0008 add routing, website content, architectural versions, commercial proposal fields, MFA/session fields, shared rate windows and email deliveries. Apply with alembic upgrade head.

MFA requires MFA_ENCRYPTION_KEY. MFA_REQUIRED_ROLES defaults to empty. Publication follows the `architectural_assets:publish` permission (ASSET_PUBLISHER_ROLES was removed with the Architectural Studio). Mail defaults to disabled. Configure MAIL_ENCRYPTION_KEY, MAIL_MODE and SMTP settings before running python -m app.core.mail. Automated tests suppress email delivery.

Browser verification expects the fictional seeded API at 127.0.0.1:18102 and frontend at 127.0.0.1:13102. Set API_URL accordingly and run npm run test:e2e. PLAYWRIGHT_CHROMIUM_EXECUTABLE can select installed Chromium. Seed accounts use demo123. Backend pytest requires a dedicated disposable database because fixtures rebuild its schema.

The supplied specification remains partially implemented. Outstanding scope includes the complete original-25-requirement coverage audit, comprehensive business workflow browser tests, complete resource authorization review, routing teams/multiple recipients, sales targets/performance widgets, architectural deadlines, explicit pan mode/keyboard vertex editing, project creation without developer intervention, full project draft/preview CMS, recovery administration UI, and dedicated MFA/email concurrency and security tests. The initial request agreement form currently uses a single bank installment.

Real architectural files and production email/integration configuration remain external dependencies. ALPHA_WRITE_ENABLED remains false. No production deployment or commits were performed.

## Update — public website (6 December 2026, evening)

Verified results (executed): API 82 tests passed, Ruff and Mypy clean; web TypeScript, ESLint (0 warnings), Vitest 18 passed, production build OK; Playwright 21 passed (10 public-website tests + 11 workspace/flow tests) on an isolated fictional stack.

- Migration 0009: `projects.public_meta` (SEO titles/descriptions, project contact — moved out of `amenities`, data copied, not dropped) and `architectural_assets.illustrative`.
- Staging seed (`seed_architecture`, development/staging only): per project a gallery (one render + three illustrations in the project's palette), a facade per building with one polygon per floor, a detailed illustrative floor plan per floor (walls, rooms, doors, windows, balconies, stairs, lift, corridor, unit codes) with one polygon per unit, and a plan per unit. All are flagged illustrative, carry a visible "staging illustration" label, have no dimensions, and pass the same SVG sanitizer as uploads. `seed_website` publishes fictional homepage content.
- API: `GET /public/stats` (from published inventory only, no financial data), cover image + `public_meta` on public projects, per-building floor counts, homepage CMS now under `public:manage` with contact, social links and statistics fields; published public files are cacheable for 5 minutes.
- Web: new `/residences` (all projects with filters), `/about`, `/register` (→ unified login, customer accounts only); ERP section **Website** (Admin, Sales Manager) for homepage draft → preview → publish; facade tooltip anchored to the floor, touch = tap to preview, tap again to open.

CMS: ERP → Website (homepage texts SQ/EN, hero image/video, contact, social, statistics; tick "Publish" to go live, "Preview" shows the draft). Project content: ERP → Projects → project → "Public website" (publication, featured order, pricing visibility, map, SEO, contact) and "Architectural assets" (upload facade/floor/unit plans and gallery, draw and link polygons, publish).

Browser tests: start the isolated stack and run Playwright against it:

    WEB_PORT=13202 API_PORT=18202 DB_PORT=15433 S3_PORT=19002 S3_CONSOLE_PORT=19003 \
    PUBLIC_SITE_URL=http://127.0.0.1:13202 PUBLIC_RATE_LIMIT_PER_MINUTE=300 LOGIN_RATE_LIMIT_PER_MINUTE=300 \
    docker compose -p messaj-e2e --profile app up -d --build
    cd apps/web && E2E_BASE_URL=http://127.0.0.1:13202 E2E_API_URL=http://127.0.0.1:18202 \
    PLAYWRIGHT_CHROMIUM_EXECUTABLE="C:/Program Files/Google/Chrome/Application/chrome.exe" npx playwright test

(Ports 13102/18102 were occupied by older local node/python processes, hence 13202/18202.)


## Update — Project Import Center and FR-019 (6 December 2026, night)

Executed results:
- **API:** pytest 91 passed; Ruff and Mypy clean.
- **Web:** Vitest 18 passed; TypeScript and ESLint clean; production build OK.
- **Playwright:** 25 passed on a freshly recreated isolated stack (`down -v` before the run).

Delivered:
- FR-019 in the ERP (same assets and polygons as the public site), PDF plan downloads, the Import Center, inventory import, bulk asset mapping, contract templates, readiness, and the fictional onboarding package.
- Migration 0010.
- Documentation: `product-backlog.md`, `user-stories.md`, `acceptance-criteria.md`, `client-materials-checklist.md`, `architectural-file-formats.md`, `project-import-guide.md`, `contract-template-guide.md`, `role-permissions.md`, `adr/`, `release-notes.md`.

External dependencies are unchanged: real MESSAJ CONSTRUCTION files and templates, a verified CAD converter, the historical sales migration, and Alpha WRITE. No commit, push or deployment was performed.


## December 7 scope audit

Current audit evidence and limitations are in requirements/gap-analysis.md. The v2.1 scope register contains 53 items. The 7f92327 baseline is not production acceptance.

## P01-A baseline, 7 December 2026

HEAD 322d57b includes the P00 documents. Only the two confidential transcripts were untracked at entry. The consolidated v2.1 source was not found beside the project or under Downloads. The 53 audited IDs remain the baseline.

Development Compose database messaj on port 5433 was backed up with pg_dump -Fc. The matching volume messaj_miniodata was archived read-only. Private artifacts are outside Git under %LOCALAPPDATA%/MessajBackups/p01-20261207-214301. PostgreSQL restored into a fresh network-isolated container, revision 0011, one company and three projects. The storage archive extracted 301 files. This was a physical archive of a live storage volume; simultaneous DB/object point-in-time consistency and actual document downloads after recovery remain unverified.

New PostgreSQL container messaj-p01-tests used a blank messaj_test database on loopback port 49978. Test schema reset and truncate require APP_ENV=test, a PostgreSQL database named messaj_test and explicit MESSAJ_DESTRUCTIVE_TEST_URL matching DATABASE_URL. CI opts in on its disposable service. A negative run against a differently named target stopped before connection. Do not configure this opt-in in application environments.

Pytest 95 passed (94 warnings); Vitest 19 passed. Ruff, Mypy (95 source files), TypeScript, ESLint, Prettier and production build passed. Build requires network font access. Offline alternative: bundle licensed Inter and Fraunces assets plus their exact license files and use next/font/local. Playwright on the pre-existing fictional messaj-e2e stack: 23 passed, 2 failed, 1 did not run. Import preview found 12 existing units instead of 12 new units. Studio timed out at 90 seconds. No baseline assertion was weakened.

Alembic check initially proposed dropping rate_windows and changing the encrypted mail column from TEXT. Aligned ORM metadata with the existing migrations; alembic check then reported no new operations, with a warning about circular users/customers foreign keys. No migration file or development data was changed.

Ownership review: both website_content rows (draft and published) have no company relationship; admin and public routers address global IDs. A single company in the current database is insufficient evidence that the homepage belongs to that company. Decide group-owned vs company-owned publication before backfill. The restored outbox had 27 sale, 176 receipt and 21 customer jobs with no missing aggregates in that check. This does not certify all ownership paths.

P01-B through H remain unaccepted. No isolation grant, public representation, multi-company financial result, or Alpha configuration was certified. FR-041/042/045 remain partial. Resume with a clean fictional browser stack and the CMS ownership decision.

## P01.2 project-based implementation

P01.2 supersedes the planned operational multi-company architecture. FR-045 retains its ID and now describes one MESSAJ CONSTRUCTION organization with project-based work. Company rows remain legal metadata. The public Next.js site is the demo and reference client for the official website. See architecture/external-website-integration.md.

- Migration 0012 adds project grants, the restricted staff flag, property hierarchy constraints and a unique customer-scoped portal request replay key. Existing commercial model remains single-sale. No inferred allocation or ownership rewrite is performed.
- The project selector resets the current page's project-specific filters. Inventory resolves the selected project and property cards link back to their building and floor. Cards show authorized history and documents and use the approved unit drawing if available.
- Catalog, assigned request operations, dashboard, Reports Center and architectural exploration apply project scope. PDF, XLSX and CSV report handlers use the same scoped builder as report preview. Unscoped staff operations reject restricted accounts.
- Global customer records retain multiple properties. Project-specific statements filter the existing ledger and staff CRM rejects exact normalized duplicate IDs for review. Existing ambiguous records are retained.
- Public endpoints use INQUIRY status, reject sold/reserved filters and suppress internal inventory statistics. PRICE disclosure uses the global opt-in and project toggles. Public drawings stop being cacheable and private contract links validate their parents. Customer request retries can replay a submitted request without allocating a unit.

Baseline browser recovery: all 26 baseline tests passed against a new fictional stack and volumes. The import test created 12 units and replayed without adding any. Studio took 16.3 seconds in that stack. The time-out from the reused original stack did not reproduce. No timeout was raised.

Functional restoration: API, PostgreSQL and MinIO were started in an internal Docker network from the P01-A development backup. All 276 distinct referenced objects were readable with the stored checksums where present. The Finance download returned 200 and matched the stored SHA-256, Architect returned 403 and anonymous returned 401. Revision 0012 upgraded the restored copy from 0011. Counts stayed at 216 units, 28 sales, 176 receipts and 8 documents. The backup was a live database dump and storage archive, so atomic capture during concurrent writes remains unverified.

Outstanding P01.2 scope: unit-only grants, dedicated technical profiles, scoped commercial operations beyond supported routes, complete unified property timeline, atomic multi-sale/multi-unit allocation and invoice integration. Proposed admission gates are documented in the ADRs. Official site integration requires access to its real architecture and authorized end-to-end testing. Alpha remained mock or disabled.

### P01.2 acceptance evidence

The PostgreSQL suite passed 101 tests with 103 warnings and no skips. Ruff, Mypy, TypeScript, ESLint, Prettier and Vitest (19 tests) passed. Alembic check reported no new upgrade operations and retained the prior cyclical users/customers foreign-key metadata warning. The last build used Docker Next.js production compilation with network font access.

- Project tests exercised three projects under one fictional legal entity, and distinct collection amounts of 4,321 and 9,876 in two projects for the same customer. The consolidated statement returned 14,197 and the requested project returned 9,876. A grant to the first project constrained the dashboard and report preview. CSV contained the permitted amount, and all three output formats rejected the forbidden project parameter.
- PostgreSQL rejected an incorrect unit and floor pairing. Customer portal replay preserved a single request and did not reserve the property. A changed payload under the same key was rejected.
- The property card was checked in Chromium with an authorized Finance login. It rendered sale history, documents and a link to the selected building and floor. Screenshots are in screenshots/p012-property-record.png and screenshots/p012-project-dashboard.png.
- FR-041, FR-042 and FR-045 remain partial for acceptance because official-site integration and complete project/unit-level operations are still outstanding. The named authoritative v2.1 source remains unavailable. The P01.2 owner clarification was recorded directly under FR-045 while retaining all 53 IDs.

Final browser regression on the fresh, readiness-checked messaj-p012-verified stack passed all 27 tests in 58.5 seconds, including import replay, Studio approval in 14.3 seconds, status-neutral plans, manual payment calculator and project switching. The local fictional preview is http://127.0.0.1:13702 and its API is on port 18702. The snapshot of the status-neutral public detail is screenshots/p012-public-property.png.

## P01.3 project integrity and security, 8 December 2026

The implementation continues the local P01.2 changes. Revision 0013 adds an audited unit assignment table and the composite receipt/installment sale constraint. The staff Admin form reads and replaces scoped grants. Project assignments cover the scope of their buildings. Unit assignments allow their own records and minimal parent navigation. The technical profiles use existing account roles and require explicit assignments. The official public website remains an external integration.

Scoped API paths include catalog, assigned requests and proposals, reservation creation and transitions, sales and contract transitions, receipt registration and reversal, clearing agreements, linked documents and commercial notes, customer relationships, design requests, architectural assets and Reports Center. Role authorization remains independent of property grants. Global customer master mutation, global audit and bulk operations, legacy unscoped exports, global reminder jobs, and Alpha synchronization administration remain global-only. No Alpha live call or notification delivery was performed.

The Property Card presents its actual status, floor context and approved plan, and conditionally exposes reservations, sales and contracts, schedule, collections, invoices status, changes, clearing, documents and unit activity. Existing contextual sale forms perform the write operations. Named ownership certificates use the existing private document workflow. Customer statements filter by project and scoped customer relationships. Executive dashboard months are UTC and label the active scope. Cash/bank outstanding and actual figures use the corresponding installment and receipt dates.

Public tests cover neutral plan and inventory status before and after reservation, price masking, calculator input, and approved plan downloads. The authorized integration design and remaining official-site decisions are in architecture/external-website-integration.md.

For the quiesced recovery drill, only the fictional browser stack was stopped. Restored revision 0013 and verified 290 references with zero missing or checksum mismatch. Finance returned 200 with matching bytes. Architect returned 403 and anonymous returned 401. The rehearsal did not measure recovery under concurrent writes. Migration upgrade on a separate fictional 0012 copy preserved 230 units, 28 sales, 184 receipts and 9 documents. See architecture/consistent-backup.md.

The authoritative v2.1 requirements source remains unavailable. The owner-approved interpretation of FR-045 remains in the 53-ID record. See requirements/requirements-traceability-matrix.md for counts and classifications. Review P01 with the remaining clearly global-only paths, formal engineering workflow, external privacy verification and advanced multi-property allocation. No commit or push was made.

### P01.3 browser evidence

The fictional preview runs on `http://127.0.0.1:13905` with the API on port `18905`. All 28 Playwright tests passed in 59.7 seconds against fresh volumes.

- [Project and unit assignments](screenshots/p013-assignments.png)
- [Unified Property Card](screenshots/p013-property-card.png)
- [Unit-restricted external agent](screenshots/p013-external-agent.png)
- [Architect workspace](screenshots/p013-architect.png)
- [Engineer workspace](screenshots/p013-engineer.png)
- [Consolidated customer statement](screenshots/p013-customer-statement.png)
- [Project financial dashboard](screenshots/p013-project-dashboard.png)

### P01.3 final validation

| Check | Result |
|---|---|
| PostgreSQL Pytest | 106 passed, 0 failed, 0 skipped. Two existing deprecation warnings. |
| Vitest | 19 passed, 0 failed, 0 skipped. |
| Playwright | 28 passed, 0 failed, 0 skipped. |
| Ruff, Mypy, TypeScript and ESLint | Passed. |
| Prettier | Passed for the changed web files. The repository-wide run flagged existing formatting in `next.config.ts`, `package.json`, `playwright.config.ts` and an ignored test result. |
| Alembic check | No new operations. Existing warning about the circular `users` and `customers` foreign keys. |
| Migration and Docker production build | Passed. |
| Blocked acceptance | End-to-end official website validation needs access to the external website. Live Alpha and fiscal invoices remain vendor-dependent. |

The notes regression verifies access for an assigned customer, denial for unrelated customer IDs and omission of internal clearing notes from unauthorized details, previews and CSV exports. Public geometry verification includes a legacy polygon with commercial metadata and a reference to a different floor. The public response excludes both entries.

## Manual project authoring, 11 December 2026

Everything the inventory import does can now be done step by step from the back-office (ADR 0014).

| Area | Delivered |
|---|---|
| Shared validation | `apps/api/app/modules/catalog/structure.py` holds the field parsers, row validators, locked-unit rule and column builders. The import (`onboarding/inventory.py`) and the manual endpoints (`catalog/authoring.py`) both call it; the import's behaviour and tests are unchanged. |
| API | `POST/PATCH /projects`, `GET /projects/{id}/structure`, `GET /projects/{id}/history`, `POST /projects/{id}/buildings`, `PATCH /buildings/{id}`, `POST /buildings/{id}/entrances`, `POST /buildings/{id}/floors`, `PATCH /floors/{id}`, `POST /floors/{id}/units`, `PATCH /units/{id}`, archive/restore for buildings, entrances, floors and units. `projects:write` for the hierarchy, `units:write` for units. Errors return the import's issue format with localized messages (HTTP 422). |
| Archive | Migration `0014` adds `is_archived` to buildings, entrances, floors and units. Only safe archives are allowed. Archived records are hidden from listings, plan details, the public site and public geometry; reservations, sales and clearing reject archived units; the import reports them. |
| History | Entrances and floors are now audited too. The structure page and the unit's Activity tab show who/when/before/after/reason. |
| Architecture | The editor's pickers list manually created floors/units; the structure page links each floor to the editor; a **Create new version (edit)** button pre-fills building/kind/entrance/floor/unit for published drawings, and the newest version is selected after upload. |
| Project documents | Migration `0014` adds `documents.project_id`. The project page has a Documents panel with upload, replace (new version, old `SUPERSEDED`) and access scope. Uploading needs `projects:write`. |
| Web | "New project" on the projects list, `/projects/{id}/structure` (buildings → entrances/floors → units, edit, archive/restore, history), Structure button on the project page. All strings in sq and en. |

### Validation

| Check | Result |
|---|---|
| PostgreSQL Pytest | 114 passed (106 existing + 8 new in `tests/test_manual_authoring.py`), 0 failed, 0 skipped. |
| Ruff, ruff format, Mypy | Passed. |
| Alembic check | No new operations after `0014`. |
| ESLint, TypeScript (`next typegen && tsc`) | Passed. |
| Vitest | Not run: `vite`, a peer dependency of `vitest` 5, is missing from `node_modules` and the lock file, and installing packages was out of scope. The new `tests/authoring.test.ts` assertions were run against `src/lib/authoring.ts` with Node's type stripping and passed. |

### Open decisions

- Codes and floor levels are fixed after creation (import natural keys). A wrong code is archived and recreated.
- The project history needs `projects:write` (Administrator, Sales Manager). Other roles do not see it.
- Reports (`reporting/*`) and the customer portal still count archived units; only units without commercial history can be archived, so this affects inventory totals only.
