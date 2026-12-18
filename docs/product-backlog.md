# Product backlog

## P04 acceptance backlog

| Item | State |
|---|---|
| Entrance resolution, geometry coverage and exact-version PDF authorization | Local implementation |
| Studio tree, canvas, inspection, independent views and reviewed SVG import | Local implementation |
| Explorer, apartment sheets, inventory synchronization and JSON configuration | Local implementation |
| Engineering decisions, design references, construction issues and audited restoration | Local implementation |
| Verify permitted document destinations and role assignments with MESSAJ CONSTRUCTION | Pending client policy |
| Run a representative project using MESSAJ CONSTRUCTION source drawings and benchmark on client devices | Pending client files |
| Reconcile all 53 FR identifiers against the authoritative v2.1 source | Blocked by missing source document |
| Validate CAD conversion, if commissioned, with verified tooling and reference files | Deferred |

See [P04 evidence and remaining work](p04-implementation-report.md).

Status as of 6 December 2026. Order = priority. "Done" means it meets the Definition of Done below. Sprint dates are not fixed until the backlog has been reviewed with the stakeholders.

## Definition of Done
- Implemented in API and UI, with permissions enforced in the API.
- SQ/EN texts, light and dark mode, keyboard accessibility.
- Automated tests added and green: pytest, Vitest and/or Playwright as relevant. Ruff, Mypy, TypeScript, ESLint and the production build are clean.
- Migration reversible, existing records preserved.
- Documented (guide/ADR/release notes); no production deployment without authorization.

## Epics and items

| # | Item | Requirement | Priority | Status |
|---|---|---|---|---|
| 1 | Original 13 business requirements | FR-001…013 | — | Done (earlier releases) |
| 2 | Negotiated price per m², payment agreements, contract lifecycle, Rep./Kol., notes, expected collections, Reports Center, customer statement, documents, clearing | FR-014…018, 020, 021, 023…025 | P0 | Done |
| 3 | Alpha READ integration, mock provider, reconciliation | FR-022 | P1 | Done (mock); **live READ/WRITE blocked externally** |
| 4 | ERP inventory uses the same architectural assets and polygons as the public site | FR-019 | P0 | Done (this release) |
| 5 | PDF downloads of floor and apartment plans (original PDF preferred, vector derivative otherwise) | FR-019 | P0 | Done |
| 6 | Architectural upload, polygon mapping, review → publication | FR-019 | P0 | Done (verified end to end) |
| 7 | Inventory XLSX/CSV import with dry run, validation report, idempotency | Onboarding | P0 | Done |
| 8 | Project Import Center (readiness, inventory, assets, templates, history) | Onboarding | P0 | Done |
| 9 | Fictional onboarding package (LAK) | Onboarding | P0 | Done |
| 10 | Bulk asset upload with file-name / manifest mapping and mandatory review | Onboarding | P1 | Done |
| 11 | Versioned DOCX contract templates with validated placeholders | Onboarding | P1 | Done |
| 12 | Project readiness dashboard and export | Onboarding | P1 | Done |
| 13 | Browser tests: V8 flow, clearing, onboarding, negatives | Quality | P1 | Done (25 Playwright tests) |
| 14 | Scrum and client documentation | Quality | P1 | Done |
| 15 | CAD (DWG/DXF) conversion adapter with a verified converter | Onboarding | Later | **Blocked**: needs a licensed, verified converter and MESSAJ CONSTRUCTION's real files |
| 16 | Real MESSAJ CONSTRUCTION architectural files, renders and contract templates | Onboarding | — | **External dependency** |
| 17 | Historical sales migration workflow (reserved/sold units with agreements and payments) | Onboarding | Next | Not started; needs data from MESSAJ CONSTRUCTION |
| 18 | Alpha WRITE (sales, collections, clearing documents) | FR-022 | Later | **Blocked**: authorization and verified test environment |
| 19 | Multi-page original PDFs per floor; per-asset page selection | FR-019 | Later | Not started |
| 20 | Background (asynchronous) processing for very large uploads | Onboarding | Later | Not started; current limits are in-memory |


## December 7 scope audit

Use requirements/dependency-matrix.md for P00?P10 sequencing. First review tenant leakage, backup restore and the authoritative scope document. Vendor WRITE remains gated.


## P01.2

P01.2 supersedes the multi-company selector. Deferred within the project authorization work are unit-only assignments, scoped commercial mutations and specialized technical profiles. Finance has further work on receipt/invoice allocation and currency-aware totals.


## P01.3 review

Project and unit assignments, scoped operational paths, technical profiles, property card tabs and a quiesced backup rehearsal are delivered for review. Track the remaining Alpha project binding and approved multi-property financial allocation separately. Confirm which organization-wide administrative actions warrant a future scoped implementation.
