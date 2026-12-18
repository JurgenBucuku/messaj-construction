# MESSAJ CONSTRUCTION P04 Advanced Architectural Studio

Local technical verification on 9 December 2026 from baseline `main` at `e3ad4cd`. The implementation extends the existing Studio, inventory and public catalog. The functional reference is a facade that opens floor plans and a list that stays synchronized with the drawing. [AXA Residence](https://premiumgroup.al/axa-residence/) · [Image Map Pro real-estate tutorial](https://imagemappro.com/tutorials/real-estate)

**YES for the fictional local pilot.** Authorized staff imported a new property, created its drawings and mappings, validated and reviewed them, obtained engineering approval where required, and published the Explorer through the UI. The same scenario verified receipt of restricted construction documentation, an authorized reservation, internal status refresh and the public replacement of an independently approved revision. Client acceptance remains pending.

## Package status

| Package | Feature | Classification | Implementation and evidence |
|---|---|---|---|
| A | Existing asset register, upload and public routes | KEPT | Existing project and unit IDs, storage and review entry points remain the basis of each workflow. |
| A | Exact-version original PDFs and private direct-file authorization | FIXED, VERIFIED | Explicit purpose and matching asset UUID, independent review, private storage and release checks. The regression covers direct IDs, archived attachments, superseded drawings, safe PDF fallback and cache headers. |
| A | Entrance resolution and geometry publication gates | FIXED, VERIFIED | Entrance-aware lookup, explicit common applicability, backend topology checks, coverage and reasoned exclusions. Same-level plans resolve by entrance. Shared boundaries are accepted. |
| B | Project tree, canvas, inspection and region editing | EXTENDED, VERIFIED | Search and tree context, independent view codes, multiple regions per target, keyboard editing, region move and duplication, undo/redo and unsaved navigation warning. The tooltip uses an approved label mode. |
| B | SVG preview and assisted matching | BUILT, VERIFIED | Explicit IDs, normalized supported polygons/paths and draft confirmation. Duplicate or unsupported geometry is reported. The source SVG is retained privately. |
| C | Shared Property Explorer | EXTENDED, VERIFIED | View switching, contextual object list, keyboard selection, synchronized highlights, floor and apartment navigation, responsive viewport, zoom and pan. |
| C | Live inventory refresh and public unit presentation | EXTENDED, VERIFIED | Internal refresh on return and at 30-second intervals in visible tabs with stale-state feedback. The marketing sheet uses approved inventory fields and dedicated approved drawings when available. |
| C | Localized marketing PDF and versioned JSON configuration | BUILT, VERIFIED | Presentation generation, exact PDF/public eligibility, authorized export, stable-code reconciliation and draft-only confirmation. |
| D | Engineering decision, design link, construction issue, receipt and restore | BUILT, VERIFIED | API regression verifies assignment, revision-specific approval, exact recipient access, supersession, receipt and draft restoration. |
| D | Independent onboarding | BUILT, VERIFIED | The fictional UI test completed XLSX import, two entrances sharing a floor, two facade perspectives, private construction issuance, reservation status refresh and replacement publication. |
| All | Authoritative requirements and client environment | BLOCKED | The named v2.1 source, client drawings and official integration environment remain outstanding. |
| B | Automatic CAD or PDF vector conversion | DEFERRED | Retained original sources and the architect-provided derivative workflow. |

## Files, data compatibility and API

- **Studio.** `apps/web/src/components/architecture-editor.tsx`, `studio/workspace/page.tsx`, `lib/studio-data.ts`, `components/studio/asset-workflow.tsx` and existing review, technical and version pages. Albanian and English labels use the existing dictionaries.
- **Explorer.** `apps/web/src/components/public/explorer.tsx`, `components/explorer/inventory-explorer.tsx`, `lib/architecture-resolution.ts`, inventory and residence routes and dynamic apartment pages.
- **Backend.** `apps/api/app/modules/design/assets.py`, `geometry.py`, `svg_import.py`, `configuration.py`, `lifecycle.py`, `technical.py`, `router.py` and `pdf.py`. Existing media upload rules, inventory, reservations, contracts and accounting remain the authoritative pathways.
- **Migration 0014.** Adds attachment purpose, exact drawing reference, explicit common-entrance applicability and audited mapping exclusions. Existing PDFs with no public purpose remain private.
- **Migration 0015.** Adds the stable view key, normalized region records and optional private SVG checksum. Existing versions use the default view, and legacy polygon records remain readable throughout rollout.
- **Migration 0016.** Adds technical assignments and decisions keyed to the submission revision, design request links and construction release/receipt records. New fields are additive. All prior inventory and architectural UUIDs remain valid.

The compatibility check upgraded a populated fictional database from `0013` to `0016`. It preserved the unit UUID, optimistic version and contractual area, and the drawing UUID, version and legacy polygon. The existing private PDF remained unavailable by its direct public ID and the authorized drawing download returned the generated derivative.

| API | Authorization or behavior |
|---|---|
| `POST /architecture/{id}/validate-geometry`, `GET /architecture/{id}/svg-import` | Scoped preview and validation before saving. Publication rechecks backend geometry and coverage. |
| `GET /public/architecture/{id}/file` and `/pdf` | Current public-safe release. Original PDFs require explicit public purpose and the exact drawing link. |
| `GET /public/units/{id}/presentation.pdf` | Approved public unit data and eligible drawing. Marketing notice, no negotiated price or customer data. |
| `GET /architecture-configuration/{project}`, `POST /{project}/preview`, `POST /{project}/{batch}/apply` under the same prefix | Project-scoped mapping permissions, schema version and canonical checksum, private registered asset references and idempotent draft creation. |
| `GET /architecture/{id}/workflow`, `POST /architecture/{id}/technical-decision`, `POST /architecture/{id}/restore` | Assignment or publisher permission, revision-specific decision, comparison and restoration with reason. |
| `GET` and `PUT /design-requests/{id}/architecture` | Unit-scoped original/proposed/approved versions, finance reference subject to access, construction links tied to the approved plan. |
| `POST /architecture/{id}/construction-release`, `GET /architecture-construction/{project}`, `POST /architecture-construction/{release}/acknowledge` | Named release and acknowledgement, current project grant, audited history and supersession. |

Download and publication decisions are checked on each request. Authorized editors still receive private materials for their scope. Notification delivery in this verification used the isolated application with outbound mail disabled. Public demo responses use `INQUIRY`. A configured public commercial policy remains separate from geometry and the presentation PDF excludes prices. Construction documents and linked design revisions require technical review. Other drawings may request it. The upload author and submitter cannot approve public release. An issued construction release remains accessible to its recipient until superseded explicitly or withdrawn. Its stable view code identifies the issue series.

## Fictional evidence and examples

- [Workbook for P04 Pilot Residence](onboarding-sample/p04-fictional-project.xlsx) contains building A, entrances E and W, floors 0 and 1, four units and four typologies.
- [Studio workspace](screenshots/p04-studio-workspace.png) and [SVG preview](screenshots/p04-svg-preview.png) show the project tree, normalized region editor and validation.
- [Explorer selection](screenshots/p04-explorer-sidebar.png) and [sample presentation PDF](screenshots/p04-sample-presentation.pdf) show a synchronized object list and a generated English apartment sheet.
- The pilot evidence includes the [XLSX dry run](screenshots/p04-pilot-import-preview.png), [Studio pilot mappings](screenshots/p04-pilot-studio.png), the [west-entrance Explorer](screenshots/p04-pilot-west-explorer.png), the [apartment detail](screenshots/p04-pilot-unit-detail.png) and the [generated pilot PDF](screenshots/p04-pilot-apartment-presentation.pdf).
- The [issued document and receipt](screenshots/p04-pilot-construction.png), [inventory refresh](screenshots/p04-pilot-inventory-refresh.png) and [approved replacement](screenshots/p04-pilot-replacement.png) document the handoffs across authorized roles.
- The pilot draws and maps one facade by hand and imports explicit SVG outlines for other views. One supported mapping is `<path id="unit-E-101" d="M 36 30 H 377 V 225 H 36 Z"/>` in a `0 0 420 260` viewBox. The ID proposes the authorized unit UUID. The upload preview requires confirmation.
- The browser scenario uses the normal roles and web forms for import, mapping, validation, submission, engineering and publication, issuance, receipt and reservation. API setup creates the fictional Engineer and Site Architect and grants their project access. Verification reads compare exact public and issued file bytes and check public denial.

## Verification commands and checkpoints

The API used a temporary PostgreSQL 16 schema and memory storage. Browser runs used local Next.js production builds, isolated PostgreSQL and MinIO, a local Chrome executable and fictional fixtures. Alpha ran in mock mode with writes disabled. The commands below were run in their respective application directories. `$auditTemp` and `$auditResults` refer to dedicated temporary paths.

| Checkpoint | Observed result |
|---|---|
| A | Selected backend regressions and Alembic check passed. Browser regression 27 passed. |
| B | PostgreSQL regression 28 passed, Vitest 24 passed, browser checkpoint 6 passed and production build passed. |
| C | PostgreSQL regression 30 passed, Vitest 24 passed, browser checkpoint 13 passed and production build passed. |
| D backend | Targeted archival lifecycle run 7 passed. Full PostgreSQL suite 113 passed in 177.13 seconds, including existing inventory, reservation and financial regressions. Alembic reported no schema drift. |
| Compatibility rehearsal | `alembic upgrade 0013`, fixture insert, `alembic upgrade head` and `alembic check` completed on disposable PostgreSQL. Pre-existing records and the private PDF boundary passed verification. |
| Full web verification | Playwright 33 passed in 1.6 minutes. The independent fictional pilot passed in 32.5 seconds. Vitest 24 passed. TypeScript, ESLint and the Next.js production build passed. |
| Static and migration checks | Ruff and Mypy passed. Alembic reported no pending operations. The existing customer/user foreign-key cycle and test dependency deprecations produced warnings. |

```powershell
# apps/api with the disposable DATABASE_URL and MESSAJ_DESTRUCTIVE_TEST_URL
.\.venv\Scripts\python.exe -m pytest -q -ra -p no:cacheprovider --basetemp $auditTemp --tb=short
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m ruff check app tests migrations/versions/20261209_0014_architecture_integrity.py migrations/versions/20261209_0015_architecture_views.py migrations/versions/20261209_0016_architectural_lifecycle.py
.\.venv\Scripts\python.exe -m mypy app

# apps/web with loopback E2E_BASE_URL, E2E_API_URL and the isolated API_URL
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run test
npm.cmd run build
npm.cmd run test:e2e -- --output $auditResults
```

## Traceability and client decisions

The [requirements matrix](requirements/requirements-traceability-matrix.md) retains FR-001–FR-053. P04 evidence is provisional against the available v2.0 baseline and repository registry. The exact `MESSAJ_Kerkesat_e_Konsoliduara_v2.1_53_Kerkesa.txt` was unavailable in the searched project records. FR-045 uses the corrected single-organization, project-based model.

MESSAJ CONSTRUCTION must confirm the engineering and publication decision matrix, named construction recipients and customer document delivery rules. The v2.1 document, real architectural drawings, approved public originals, evidence of ClamAV/production storage integration, and official-site scope and access are pending. Shared and contractual areas require approved inventory fields and files. Geometry remains a presentation and navigation layer. Real CAD inputs and verified conversion remain a separate acceptance item.

## Independent Claude Code review

1. Reconcile the 53 identifiers against the authoritative source and review the technical and customer-release rules with MESSAJ CONSTRUCTION.
2. Re-run API and browser suites on a fresh isolated stack. Challenge direct UUID access, withdrawal/revocation, simultaneous approvals, replacement issuance and configuration replay using fictional records.
3. Add a client-supplied complex SVG and two entrance drawings for the same floor. Measure mapping and Explorer responsiveness on a representative phone and desktop.
4. Exercise the official integration in authorized staging with expiry, source-file scanning, storage isolation and public response policy verified end to end.
