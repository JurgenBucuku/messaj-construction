# Audit findings

## P04 closure assessment

| Audit finding or dependency | State |
|---|---|
| Restricted original PDF could be selected by shared property context | Fixed by explicit purpose, exact drawing reference, independent approval and eligibility checks on download. |
| Floor-level resolution could select the wrong entrance | Fixed by shared entrance-aware selection and explicit common applicability. |
| Overlap, invalid boundaries or missing mapping could reach publication | Fixed by topology checks, expected scope and audited exclusions. |
| Technical approvals and site issues were absent | Implemented with revision-specific decisions, exact construction file IDs, named recipients, supersession and receipt. |
| Live official website and production delivery controls | Pending authorized integration and infrastructure verification. |
| Approved architectural files, acceptance policies and authoritative v2.1 | Pending MESSAJ CONSTRUCTION. Customer-restricted downloads remain private until delivery rules are agreed. |

The [implementation report](../p04-implementation-report.md) distinguishes technical evidence from open client decisions. Earlier sections preserve the original audit context.

Baseline main at 7f92327. Local tracking ref lagged one commit. Two untracked private transcripts and web test-results existed before inspection. Scope text is provisional pending the v2.1 source comparison.

| Priority | Evidence and consequence | Decision |
|---|---|---|
| Release blocker | reporting/router.py selects projects, customers, receipts and sales across tables. A role guard cannot limit these aggregates to assigned companies. | Scope the query before counting, exporting or paginating. |
| Release blocker | public/router.py accepts sold/all availability and calculates sold/unsold measures. Even hiding summary cards leaves enumeration through filters and floor polygons. | Enforce publication policy in each public response including cached pages and sitemaps. |
| High | inventory/service.py locks units and reservations and expires active reservations by expiry time. A warning date plus manual release policy is a different lifecycle. | Agree decision maker, time zone and behavior when nobody responds. |
| High | clearing.py supports several units and settlements but stores partner_name on the agreement. No evidenced beneficiary ledger or rights chain. | Add effective-dated party shares, assignment instruments, matched liabilities and reviewed settlements. |
| High | Asset review in catalog.py stores approval and alignment; engineering sign-off, site issue register and effective merge/split of legal units need separate events. | Stage changes without mutating existing contracts. |
| High | Financial dashboard queries include excluded sale statuses in some paths, while receipts can be independently selected. | Verify reversals, partial allocations and sale date versus receipt date for each metric. |
| High | Documents support scans. A final sale alone cannot establish handover, title transfer or certificate delivery. | Capture each dated milestone, evidence, officer and exception. |
| Operational | Docker Compose defines web/API/Postgres/MinIO/mailpit. Redis, Nginx, OVH deployment, TLS termination and HA are not established by this stack. GitLab deployment jobs are placeholders, security scan templates are configured. | Verify environment separation, secrets rotation, monitoring, scan results and recovery before real data. |

### Validation, 7 December 2026

Ruff check passed. Mypy failed to import its compiled module under Windows Application Control. Pytest 30 passed, 65 skipped with DB deliberately unreachable because conftest.py downgrades schema and truncates data. Vitest 19 passed. ESLint and TypeScript passed. Production build passed with font access after the offline attempt failed. Six read-only Playwright tests passed on messaj-e2e, including facade navigation, appearance, comparison and plan download. Mutating browser tests were excluded. Running stack image parity with HEAD was not verified. Prior implementation reports are historical evidence only.


## P01.2

P01.2 replaces company switching with project grants. Catalog, dashboard, Reports Center, approved architecture and assigned requests now apply project scope. The public API suppresses commercial inventory aggregates and statuses. Remaining gaps include unit-only grants, Engineer and Site Architect profiles, a unified property timeline, duplicate customer review and explicit multi-sale allocation.


## P01.3 evidence and remaining scope

Project and unit grant paths now constrain reservation and sales flows, contracts, receipts, scoped property documents and notes, CRM relationships, architecture and reports. Project grants cover the project's properties. A unit grant supplies only that unit and minimal parent navigation. Site Architect receives published construction material and approved change information. Engineer can review technical material and add design comments. Both require assignments. Formal engineering approvals and construction issuance are P04.

Operations that implicitly span the organization fail closed for restricted accounts. This includes Alpha sync administration, organization-wide reminder execution, request routing configuration, customer master edits and unscoped legacy exports. Gross clearing agreements require the parent project and every involved unit. Restricted accounts cannot infer partner settlement balances from a single unit grant.

Advanced allocations require an authoritative parent amount, reversal policy and reconciled property lines. Fiscal invoice retrieval and project accounting references remain vendor dependencies. Residual public inference remains possible from catalog changes and eligible reservation attempts, independent of published status and pricing.
