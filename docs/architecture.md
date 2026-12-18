# Messaj Construction Management — Architecture

> Version 0.1 · 22 Nov 2026 · Phase I (Analysis & Design) baseline. Living document: update it in the same merge request as any change it describes.

## Përmbledhje (shqip)

**Messaj Construction** ndërtohet si një **monolit modular**: një API e vetme FastAPI me module të ndara qartë (Katalog & Media, Inventar, CRM, Rezervime, Shitje & Kontrata, Arkëtime, Njoftime, Ndryshime planimetrish, Raportim, Identitet & Audit, Integrim Alpha) dhe një frontend Next.js. Kjo është zgjidhja e duhur për 10–20 përdorues dhe ~500 njësi; modulet mund të ndahen më vonë pa rishkruar domain-in.

Vendimet kryesore:

- **Shitje e dyfishtë e pamundur (R10):** rezervimi dhe shitja bëhen në një transaksion PostgreSQL me `SELECT … FOR UPDATE` mbi njësinë, statusi kontrollohet në server, dhe një **indeks unik i pjesshëm** në databazë ndalon dy rezervime aktive ose dy shitje të hapura për të njëjtën njësi, edhe nëse kodi gabon. Testi automatik me dy përdorues njëkohësisht e vërteton.
- **Audit i plotë (R13):** çdo krijim/ndryshim/fshirje e entiteteve kritike regjistrohet automatikisht me përdoruesin, rolin, kohën, IP, request-id, vlerat para/pas dhe arsyen. Tabela e auditit është **vetëm-shtim**: një trigger në databazë bllokon UPDATE/DELETE. Pagesat nuk fshihen kurrë; korrigjohen me rresht anulimi (REVERSAL).
- **Role (RBAC):** 6 role (Administrator, Menaxher Shitjesh, Agjent Shitjesh, Financa, Arkitekt, Shikues) me 30 leje të detajuara. Kontrolli bëhet gjithmonë në API; frontend-i vetëm fsheh atë që nuk lejohet.
- **Dygjuhësh (sq/en):** shqipja është gjuha kryesore. UI përdor `next-intl` me URL `/sq/...` dhe `/en/...`; API kthen mesazhet e gabimeve sipas `Accept-Language`; përmbajtja e përkthyeshme (emra projektesh etj.) ruhet si `{"sq": "...", "en": "..."}`.
- **Media:** renderat, videot, planimetritë SVG/DWG dhe kontratat ruhen në storage S3 (MinIO lokalisht), me URL të përkohshme të nënshkruara.
- **AlphaWeb:** API-ja e Alpha-s **nuk është verifikuar ende**, prandaj integrimi është vetëm një **adapter** me ndërfaqe të qartë, një “outbox” transaksional dhe çelësa idempotence (asnjë dokument nuk dërgohet dy herë). Sot punon me një mock; adapteri real shkruhet pasi të verifikohen 7 pikat e listës së kontrollit.
- **Mjedise:** Development, Staging (të dhëna fiktive, demo çdo 2 javë) dhe Production. Staging nuk mund të shkruajë kurrë në Alpha prodhim (kontroll në konfigurim).
- **CI/CD (GitLab):** lint → teste (me PostgreSQL real) → skanim sigurie → build imazhesh → deploy DEV automatik → STAGING manual → PROD manual me tag dhe backup.

---

## 1. Context and goals

Messaj Construction is a bilingual (Albanian/English) ERP + CRM for a construction and real-estate developer. It covers the 13 client requirements (R01–R13) from proposal v3.0 and must be delivered as a production-ready MVP in ~14 weeks (Phase I: 2 weeks analysis/design, Phase II: 8 weeks build, Phase III: 4 weeks UAT/deploy), with Sprint Reviews every two weeks on STAGING.

Initial scale (proposal §1.2): one company, 3–5 projects, 10–20 users, ~500 units. Non-functional targets (§12.1): 99.5% monthly availability, p95 < 500 ms on common reads, RPO ≤ 24 h, RTO ≤ 8 h, 100% of critical actions audited, zero real data in STAGING.

| ID | Requirement | Module(s) | Skeleton status |
|----|-------------|-----------|-----------------|
| R01 | Portfolio of all projects | Catalog | **Implemented** (projects API, editorial portfolio + project detail UI) |
| R02 | Location, maps, renders, video | Catalog & Media | **Implemented** (OSM map embed, render/interior/plan gallery; S3 upload UI pending) |
| R03 | Inventory by count and m², explorer | Inventory, Explorer | **Implemented** (buildings/floors API; stacking plan, interactive floor plan, table, unit sheet) |
| R04 | Sales, pricing, payment terms, cash/bank | Sales, Receivables | **Implemented** (sale service with row lock, installment plans, idempotent receipts, reversals; tests) |
| R05 | Sale linked to versioned contract | Sales & Contracts | **Implemented** (contract versions, issue/sign, printable bilingual contract) |
| R06 | Daily/monthly collection reminders | Notifications | **Implemented** (deduplicated reminder job `POST /notifications/run`, in-app bell; email channel pending) |
| R07 | Financial dashboard | Reporting | **Implemented** (`/reports/dashboard`: KPIs, 12-month collections, per-project stats) |
| R08 | CRM: contacts, history | CRM | **Implemented** (customers CRUD, activity timeline, deals per customer) |
| R09 | Floor-plan change requests | Design Requests | **Implemented** (workflow OPEN→IN_REVIEW→APPROVED→DONE, comments, kanban UI; file attachments pending) |
| R10 | No double reservation/sale | Inventory, Reservation | **Implemented + concurrency test** |
| R11 | Reservation expiry and release | Reservation | **Implemented** (reserve, extend with 90-day cap, release, expire job) |
| R12 | Reports by project/building/unit/customer | Reporting | **Implemented** (CSV exports: units, sales, installments, customers) |
| R13 | Roles, controlled corrections, audit | Identity & Audit | **Implemented** (RBAC matrix, auto-audit, immutable log, user admin + audit viewer UI) |

## 2. Architecture style

**Modular monolith, API-first.** One deployable FastAPI service and one Next.js service, sharing one PostgreSQL database. This avoids premature microservice complexity for 20 users while keeping module boundaries explicit so a module (e.g. Alpha integration, notifications) can be split out later.

```
            ┌───────────────────────────── Browser ─────────────────────────────┐
            │  Next.js (apps/web): App Router, RSC, next-intl, shadcn/ui, GSAP   │
            └───────────────┬───────────────────────────────────────────────────┘
                            │ HTTPS (server-side fetch with httpOnly JWT cookie)
            ┌───────────────▼─────────────── apps/api (FastAPI) ─────────────────┐
            │ RequestContext MW (request-id, IP, locale) → Auth/RBAC deps        │
            │ ┌─────────┐ ┌──────────┐ ┌─────┐ ┌────────────┐ ┌──────────────┐   │
            │ │ Catalog │ │Inventory/│ │ CRM │ │Sales/Contr.│ │ Receivables  │   │
            │ │ & Media │ │Reservat. │ │     │ │            │ │ & Reminders  │   │
            │ └─────────┘ └──────────┘ └─────┘ └────────────┘ └──────────────┘   │
            │ ┌──────────┐ ┌───────────┐ ┌──────────────────┐ ┌───────────────┐  │
            │ │ Design   │ │ Reporting │ │ Identity & Audit │ │ Alpha adapter │  │
            │ │ Requests │ │           │ │ (before_flush)   │ │ + outbox      │  │
            │ └──────────┘ └───────────┘ └──────────────────┘ └──────┬────────┘  │
            └───────┬───────────────────────────────┬────────────────┼───────────┘
                    │                               │                │ (worker)
              ┌─────▼──────┐                 ┌──────▼─────┐   ┌──────▼──────┐
              │ PostgreSQL │                 │ S3 / MinIO │   │  AlphaWeb   │
              └────────────┘                 └────────────┘   └─────────────┘
```

### 2.1 Repository layout

```
messaj/
├── apps/
│   ├── api/                      FastAPI service
│   │   ├── app/
│   │   │   ├── core/             config, db, security, rbac, audit, i18n, errors, storage
│   │   │   ├── models/           SQLAlchemy models, one file per bounded context
│   │   │   ├── modules/          auth, catalog, inventory, audit, integrations/alpha
│   │   │   ├── main.py           app factory, router registration, OpenAPI
│   │   │   └── seed.py           fictional demo data (refuses to run in production)
│   │   ├── migrations/           Alembic (0001 = initial schema + audit triggers)
│   │   └── tests/                pytest (unit + PostgreSQL integration/concurrency)
│   └── web/                      Next.js 16 app
│       ├── messages/{sq,en}.json UI translations
│       └── src/
│           ├── app/[locale]/     login, (app)/overview, (app)/inventory, (app)/[section]
│           ├── components/       ui/ (shadcn), shell/, explorer/ (SVG + GSAP)
│           ├── i18n/             next-intl routing/request/navigation
│           ├── lib/              api client, rbac mirror, utils
│           └── proxy.ts          locale routing + login redirect (Next 16 "proxy")
├── docs/architecture.md          this file
├── infra/                        postgres init, minio bucket init
├── docker-compose.yml            postgres, minio (+ api, web under the "app" profile)
├── .gitlab-ci.yml
└── .env.example
```

### 2.2 Module rules

- A module owns its tables and exposes a **service** (Python functions taking a `Session`) and a **router**. Other modules call the service, never another module's router or raw tables.
- Business rules live in services, not in routers or the UI. Routers do validation (Pydantic), RBAC (`Depends(require(Permission.X))`) and mapping.
- Services own the transaction boundary (`commit`), so an action and its audit/outbox rows commit together or not at all.

## 3. Data model

### 3.1 Hierarchies

`Company → Project → Building → Entrance / Floor → Unit`
`Unit (archived source) → merged_into_id → Unit (merged)`: a merge archives the sources and links them to the new unit; a split reverses it (both audited, see `catalog/structure.py: merge_units / unmerge_unit`)
`Customer → Reservation → Sale → Contract (versions) → Installment → Receipt`
`Unit → DesignRequest → Comment / Attachment(MediaAsset)`
`Sale / Receipt / Customer → IntegrationOutbox → ExternalReference (Alpha ids)`
`every critical change → AuditEvent`

### 3.2 ER overview

```mermaid
erDiagram
    COMPANY ||--o{ USER : employs
    COMPANY ||--o{ PROJECT : owns
    COMPANY ||--o{ CUSTOMER : has
    PROJECT ||--o{ BUILDING : contains
    PROJECT ||--o{ MEDIA_ASSET : "renders, video, plans"
    BUILDING ||--o{ ENTRANCE : has
    BUILDING ||--o{ FLOOR : has
    FLOOR ||--o{ UNIT : contains
    ENTRANCE ||--o{ UNIT : serves
    CUSTOMER ||--o{ CUSTOMER_ACTIVITY : history
    UNIT ||--o{ RESERVATION : "max 1 ACTIVE"
    CUSTOMER ||--o{ RESERVATION : makes
    UNIT ||--o{ SALE : "max 1 not CANCELLED"
    CUSTOMER ||--o{ SALE : buys
    RESERVATION |o--o| SALE : "converts to"
    SALE ||--o{ CONTRACT : "versions"
    SALE ||--o{ INSTALLMENT : "payment plan"
    SALE ||--o{ RECEIPT : collections
    INSTALLMENT |o--o{ RECEIPT : settles
    RECEIPT |o--o| RECEIPT : "reversal of"
    UNIT ||--o{ DESIGN_REQUEST : "plan changes"
    DESIGN_REQUEST ||--o{ DESIGN_REQUEST_COMMENT : has
    DESIGN_REQUEST ||--o{ DESIGN_REQUEST_ATTACHMENT : has
    INTEGRATION_OUTBOX }o--|| SALE : "aggregate (any)"
    EXTERNAL_REFERENCE }o--|| CUSTOMER : "maps to Alpha"
    USER ||--o{ AUDIT_EVENT : "actor"
```

### 3.3 Conventions

| Concern | Convention |
|---------|-----------|
| Primary keys | UUID v4 (generated in the app); `audit_events` uses a bigint identity for strict ordering |
| Timestamps | `created_at`, `updated_at` as `timestamptz`, UTC; UI renders in `Europe/Tirane` |
| Money | `NUMERIC(14,2)` + `currency CHAR(3)` (EUR default). Never floats. ALL supported later via currency column |
| Areas | `NUMERIC(9,2)` m², net and gross kept separately |
| Enums | `VARCHAR + CHECK` (not native PG enums) so new states are a simple migration |
| Translatable text | `JSONB {"sq": "...", "en": "..."}` (project/building names, descriptions, media titles) |
| Constraint names | Deterministic naming convention (`uq_`, `fk_`, `ck_`, `ix_`) so migrations are reviewable |
| Deletes | Financial records are never hard-deleted: status `CANCELLED`/`VOID`/`REVERSAL`; master data uses `is_archived` |
| Optimistic locking | `units.version` (SQLAlchemy `version_id_col`) rejects stale edits |

### 3.4 Unit state machine

```
             reserve                 sign contract            fully paid / handover
AVAILABLE ───────────▶ RESERVED ───────────────▶ CONTRACTED ─────────────────▶ SOLD
    ▲  ▲                  │  (release / expire)        │ (cancel sale, audited reason)
    │  └──────────────────┘                            │
    └──────────────────────────────────────────────────┘
AVAILABLE ⇄ BLOCKED   (management hold, units:block permission)
```

Direct sale without reservation goes `AVAILABLE → CONTRACTED` through the same lock.

## 4. Reservation and double-sale protection (R10, R11)

Acceptance criterion (proposal §2): *two users act concurrently, only one reservation/sale succeeds.* Four layers:

1. **Pessimistic row lock.** `reserve_unit()` runs `SELECT … FROM units WHERE id = :id FOR UPDATE`. A second transaction on the same unit waits until the first commits.
2. **Server-side re-check inside the lock.** Status must be `AVAILABLE` (or, for a sale, `RESERVED` by the same customer). The UI state is never trusted.
3. **Database invariants** (cannot be bypassed by any code path):
   - `uq_reservations_active_unit`: `UNIQUE (unit_id) WHERE status = 'ACTIVE'`
   - `uq_sales_open_unit`: `UNIQUE (unit_id) WHERE status <> 'CANCELLED'`
   An `IntegrityError` is translated to HTTP 409 `unit.not_available`.
4. **Optimistic version** on `units` for edits made from stale screens (price, area changes).

Lock ordering rule: always lock the **unit first**, then reservation/sale rows, to avoid deadlocks.

Expiry (R11): `expire_due_reservations()` is run by the scheduler (every 15 min); it releases `ACTIVE` reservations with `expires_at <= now()`, sets the unit back to `AVAILABLE` and audits with reason `expired`. A warning notification is produced `RESERVATION_WARNING_DAYS` before expiry. Extension and manual release need `reservations:extend` / `reservations:release` (Sales Manager, Admin) and a mandatory reason.

Tested by `apps/api/tests/test_reservations.py` (two threads + barrier on real PostgreSQL; plus a test that the DB rejects a second active reservation even without the service).

## 5. Money flows (R04–R07)

- `Sale.final_price` is the contracted amount. `Installment` rows form the payment plan (`seq`, `due_date`, `amount`, planned `CASH|BANK`).
- `Receipt` = an actual collection. Rules: amount > 0; total receipts may not exceed the contracted amount unless an authorized overpayment flow is used; posted receipts are immutable (DB trigger blocks DELETE); a correction is a `REVERSAL` row that references the original (`reverses_receipt_id`, unique, so a receipt can be reversed once).
- **Idempotency:** every receipt carries a client-generated `idempotency_key` (unique), so double-clicks and retries never record a payment twice.
- Balances are derived (`final_price − Σ receipts`), not stored, so they can never drift. Reporting separates **contracted**, **collected (cash/bank)** and **fiscally invoiced (Alpha)** amounts, as required by proposal §4.1.
- Reminders (R06): a daily job creates `Notification` rows for due/overdue installments with a `dedupe_key` such as `installment-due:<id>:<date>` (unique), so a re-run never duplicates. Monthly summaries use the same mechanism. STAGING sends only to a test inbox.

## 6. Contracts (R05)

Contracts are generated from client-approved DOCX templates (`template_code`, per locale) filled with sale/customer/unit data, rendered to PDF, stored in S3 (`document_media_id`) and versioned (`UNIQUE(sale_id, version)`). A new version supersedes the previous one (`VOID`), never overwrites it. Number format `BON-YYYY-NNNN` from a PostgreSQL sequence. Library choice (docxtpl + LibreOffice headless for PDF) is to be validated in Sprint 3 with the client's real template.

## 7. Audit trail (R13)

| Aspect | Design |
|--------|--------|
| What | Every INSERT/UPDATE/DELETE on models flagged `__audited__ = True` (companies, users, projects, buildings, units, customers, reservations, sales, contracts, installments, receipts, design requests) + explicit business events (`login`, `reserve`, `released`, `expired`, later `cancel_sale`, `reverse_receipt`, `price_change`) |
| How | SQLAlchemy `before_flush` / `after_flush_postexec` listeners (`app/core/audit.py`) write `audit_events` rows **in the same transaction** as the change |
| Fields | `occurred_at, actor_id, actor_role, action, entity_type, entity_id, before (JSONB), after (JSONB), reason, request_id, ip` — only changed columns are stored for updates; secrets (`password_hash`) are excluded |
| Who | Actor comes from the authenticated user (`session.info`); request id/IP/locale from `RequestContextMiddleware` (`X-Request-Id` is echoed in responses for support) |
| Immutability | PostgreSQL trigger `trg_audit_events_immutable` raises on UPDATE/DELETE. Production DB role for the app should additionally have only `INSERT, SELECT` on this table |
| Corrections | Sensitive changes (price, cancellation, payment reversal) require a `reason`, stored on the audit row |
| Access | `GET /api/v1/audit-events` — `audit:read` (Admin only) |
| Retention | Kept for the approved period (proposal §12); partition by month if volume requires |

## 8. RBAC

Source of truth: `apps/api/app/core/rbac.py`. Every endpoint declares its permission with `Depends(require(Permission.X))`. `GET /auth/me` returns the effective permission list so the UI can hide actions, but the UI is **not** a security boundary. Row-level scoping (e.g. an agent sees only own customers, an architect only assigned requests) is added per module in services.

| Permission | Admin | Sales Mgr | Sales Agent | Finance | Architect | Viewer |
|-----------|:-----:|:---------:|:-----------:|:-------:|:---------:|:------:|
| projects:read, units:read | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| projects:write, units:write, units:block, prices:write | ✓ | ✓ | | | | |
| media:upload | ✓ | ✓ | | | ✓ | |
| customers:read | ✓ | ✓ | ✓ | ✓ | | |
| customers:write | ✓ | ✓ | ✓ | | | |
| reservations:read, reservations:create | ✓ | ✓ | ✓ | | | |
| reservations:extend, reservations:release | ✓ | ✓ | | | | |
| sales:read | ✓ | ✓ | ✓ | ✓ | | |
| sales:create | ✓ | ✓ | ✓ | | | |
| sales:approve, sales:cancel | ✓ | ✓ | | | | |
| contracts:generate | ✓ | ✓ | | ✓ | | |
| payments:read | ✓ | ✓ | | ✓ | | |
| payments:record, payments:correct | ✓ | | | ✓ | | |
| finance:dashboard, reports:read | ✓ | ✓ | | ✓ | | ✓ |
| design:read | ✓ | ✓ | | | ✓ | |
| design:create | ✓ | ✓ | ✓ | | | |
| design:review | ✓ | | | | ✓ | |
| integrations:manage | ✓ | | | ✓ | | |
| audit:read, users:manage, settings:manage | ✓ | | | | | |

UI navigation per role follows the client prototype (`apps/web/src/lib/rbac.ts`), e.g. Architect sees *Projects, Inventory, Design Changes* only.

Authentication: MVP uses local accounts (bcrypt) and short-lived JWT (8 h) kept in an **httpOnly, SameSite=Lax** cookie by the Next.js server; the browser never sees the token. Planned hardening (proposal §6.1/§12): OIDC (Keycloak or equivalent) with MFA for Admin and Finance; only `app/core/security.py` changes.

## 9. Internationalization (sq/en)

| Layer | Approach |
|-------|----------|
| UI routes | `next-intl`, locale prefix always present: `/sq/...` (default), `/en/...`; switcher keeps the current page |
| UI strings | `apps/web/messages/sq.json` and `en.json`; a test fails CI if the two key sets differ |
| Formatting | `Intl` with `sq-AL` / `en-IE`, EUR, m²; time zone `Europe/Tirane` |
| API messages | Error codes (`unit.not_available`) + localized `message` chosen from `Accept-Language` (`app/core/i18n.py`) |
| Content | Translatable DB fields stored as JSONB `{sq, en}`; UI picks the current locale with fallback to `sq` |
| Documents | Contract templates and notification texts per locale; customer's `preferred_locale` decides |

## 10. Media and storage

S3-compatible object storage (MinIO locally; any S3 provider in STAGING/PROD). Private bucket; access only through **presigned URLs** (15 min) generated by the API after a permission check. Key layout `<project_id>/<kind>/<uuid>-<filename>`. `media_assets` stores kind, content type, size and SHA-256. Upload validation: allow-list of types (PNG/JPG/WebP, MP4, SVG, PDF, DWG/DXF, DOCX), size limits, SVGs sanitized before being used in the explorer (no scripts/external refs). Renders ≥ 2560 px are resized to web variants by a background job.

### 10.1 Interactive explorer (R03)

Facade → floor → apartment. Each floor-plan SVG (delivered by the architect, proposal §3.1) has one shape per unit whose id matches `units.plan_shape_id`; facade SVG floors match `floors.facade_shape_id`. The UI fetches live unit statuses and colours shapes (`--status-*` tokens), GSAP drives hover/selection/transitions. The skeleton ships a schematic placeholder plan wired to real API data.

**Full-screen explorer** (`/[locale]/residences/[slug]/explore`, route group `(immersive)`: no site header or footer). The facade render fills the viewport (`object-fit: cover`). The floor zones are drawn in an SVG with the image's viewBox and `preserveAspectRatio="xMidYMid slice"`, so they stay on the picture at every size. A floor opens a drawer with its units; split levels of one storey are one floor (`lib/floor-groups.ts`). Availability stays private (FR-041): no status per floor or unit.

**Lighting:** `architectural_assets.lighting` is `DAY` (default), `DUSK` or `NIGHT` (`ck_architectural_assets_lighting`). Only a `RENDER` may be `DUSK` or `NIGHT`. Such a variant:
- shows the same camera at another time of day;
- is a picture only, with no zones of its own (saving zones is refused);
- has its own version line (it does not replace the day render);
- is published without mapping coverage;
- is drawn with the zones of the `DAY` render of the same view.

Drawing resolution (`lib/architecture-resolution.ts`) returns `DAY` unless a lighting is asked for, so the project page and the studio editors never pick a variant by mistake. A building without variants darkens its day render with a CSS filter.

**Street view:** `GALLERY` assets with `view_key = "street-<n>"` are eye-level pictures of the project, shown in `n` order by `components/public/street-view.tsx` in the explorer.
- **Names:** the title is `media_assets.title` and the caption is `architectural_assets.caption` (both `{"sq", "en"}`). They are set with `PATCH /architecture/{id}/caption` (`ASSETS_PUBLISH`, project-scoped). That works while the picture is published and only bumps the revision, like the gallery order. The public listing returns both for gallery pictures only. A picture with no title is left out of the street view.
- **Explorer:** all pictures are stacked; CSS swaps them with a directional swing (`--dir`), a blur and a slow drift. The name rises in again with each picture.
  - The tour advances on a timer unless the pointer is on the cards or the visitor asks for reduced motion.
  - The view uses `overflow: clip`, so focusing a card never scrolls it.
- **Lighting:** a `GALLERY` asset may have `DUSK`/`NIGHT` variants with the same `view_key` (same camera, not mapped). The explorer page groups them per place and crossfades between them with the Dusk/Day/Night switch; a missing variant falls back to a CSS filter on the day picture. Project galleries, apartment pictures and covers use `DAY` pictures only (`covers.py` refuses a dusk/night cover).

## 11. AlphaWeb integration (adapter design)

The Alpha API is **not verified**. Nothing is built against assumed endpoints. The design isolates Alpha completely:

```
Sale/Receipt service ──(same DB transaction)──▶ integration_outbox (PENDING, idempotency_key)
                                                         │
                         worker: dispatch_pending()  ◀───┘  FOR UPDATE SKIP LOCKED
                                   │
                       AlphaAdapter (Protocol) ──▶ MockAlphaAdapter (dev/staging)
                                   │           └─▶ AlphaWebAdapter (after verification)
                                   ▼
                       external_references (local id ⇄ Alpha id)
```

- **Interface** `AlphaAdapter`: `capabilities()`, `upsert_customer`, `create_sales_invoice`, `record_collection` (costs = phase 2). DTOs are Alpha-agnostic dataclasses.
- **Outbox**: written in the same transaction as the business change, so an event is never lost and never sent for a rolled-back sale.
- **Idempotency**: key `"<operation>:<aggregate_id>:<version>"` is unique in the outbox (`ON CONFLICT DO NOTHING`) and is passed to Alpha (header/reference) or checked against existing documents before writing.
- **Retry**: exponential backoff (30 s → max 6 h), max 8 attempts, then `DEAD` for a human; non-retryable errors go straight to `DEAD`.
- **Capability gating**: if the verified API does not support an operation (e.g. collections POST), rows become `SKIPPED` and the agreed fallback (official import file) is used.
- **Environment guard**: `ALPHA_MODE=live` is refused unless `APP_ENV=production`; STAGING uses the mock or Alpha's official test organization.

Verification checklist (Phase I, owner: Jorgen): 1 auth (Basic/token, test organization) · 2 customers GET/POST with external code · 3 sales invoices (customer, item, VAT, amount) · 4 collections POST cash/bank linked to invoice (critical; fallback = official import) · 5 costs (phase 2) · 6 reference lists (accounts, items, currencies, VAT) · 7 limits, error format, idempotency. Each capability is tracked as **confirmed / mocked / blocked** in the Definition of Ready.

## 12. Background jobs

MVP: a single worker process using APScheduler-style periodic tasks (reservation expiry every 15 min, reminders daily 07:00 Europe/Tirane, outbox dispatch every minute). All jobs are idempotent (dedupe keys, `SKIP LOCKED`), so running two workers is safe. Proposal §6.1 suggests Redis + Celery; introduce it only when job volume needs it.

## 13. Environments

| | Development | Staging (client demo) | Production |
|-|-------------|------------------------|-----------|
| Purpose | Local dev, automated tests | Sprint Reviews every 2 weeks, UAT | Real business use |
| Data | Seed (`app/seed.py`) | Synthetic: 3 projects, ~200 units, 30–50 customers; reset by agreed policy | Real, authorized data only; never copied to other envs |
| Alpha | mock | mock or Alpha test org | live (after go/no-go) |
| Notifications | console | test inbox only | real recipients |
| Secrets | `.env` | GitLab CI/CD variables / secret manager | secret manager |
| Deploy | — | manual job from `main` | manual job on tag `vX.Y.Z`, DB backup first |

Config is 12-factor (environment variables, `app/core/config.py`). The app refuses to start in staging/production with the default JWT secret, and `seed.py` refuses to run in production.

## 14. CI/CD (GitLab)

`.gitlab-ci.yml`: **lint** (ruff, ruff format, mypy; eslint, tsc) → **test** (pytest against a PostgreSQL service incl. `alembic upgrade` + `alembic check` and concurrency tests; vitest) → **security** (GitLab SAST, secret detection, dependency scanning) → **build** (Docker images to the GitLab registry, tagged by commit) → **deploy** DEV (auto on `main`), STAGING (manual), PRODUCTION (manual on tag).

Release procedure for production: backup (`pg_dump`) → `alembic upgrade head` as a separate step → roll out images → smoke test `/health` → rollback plan = previous image + downgrade migration or restore. Branching: short-lived feature branches → merge request (review + green pipeline) → `main`.

## 15. Quality and testing

| Level | Tooling | In skeleton |
|-------|---------|-------------|
| Unit | pytest, vitest | RBAC matrix, i18n parity, locale negotiation |
| Integration (DB) | pytest + PostgreSQL | migrations, audit immutability, outbox idempotency |
| Concurrency | pytest threads + barrier | double reservation → exactly one wins |
| API contract | OpenAPI at `/api/v1/openapi.json`, Swagger `/docs`, ReDoc `/redoc` | ✓ |
| E2E | Playwright: reserve → sell → contract → collect → report | Phase II |
| Security | OWASP ASVS checks, GitLab SAST/secret/dependency scans | CI templates |
| Performance | 20 users, 500 units, p95 < 500 ms | Phase III |

Definition of Done (proposal §8.4): reviewed MR, green pipeline, tested reversible migration, authorization + validation + logging in place, responsive UI with empty/loading/error states, deployed to STAGING with fictional data.

## 16. Security

TLS everywhere; JWT in httpOnly cookie; CORS restricted to the web origin; authorization on every endpoint server-side; Pydantic validation on every input; parameterized SQL only (SQLAlchemy); upload allow-list and SVG sanitizing; secrets only in env/secret manager; least-privilege DB roles (app role cannot UPDATE/DELETE `audit_events`); request-id correlation in logs; backups encrypted, restore tested monthly.

## 17. Next steps (Sprint plan sketch)

| Sprint | Focus |
|--------|-------|
| 1 (Phase I) | Client workshop on prototype, confirm R01–R13, Alpha feasibility test, hosting choice, STAGING up |
| 2 | Projects/media CRUD + uploads, facade → floor → unit explorer with real SVGs |
| 3 | CRM, reservations UI (create/extend/release, expiry job + warnings) |
| 4 | Sales, payment plans, contract generation from DOCX template |
| 5 | Collections (cash/bank, reversals), reminders, finance dashboard |
| 6 | Design change requests, reporting, admin (users, corrections, audit viewer) |
| 7 | Alpha adapter per verified capabilities, E2E, performance, UAT fixes |

## 18. Open questions for the client

1. Overpayment/prepayment policy and who may authorize it.
2. Reservation default length, maximum extensions, and whether a deposit is required.
3. Contract templates (DOCX) per language and numbering format.
4. Hosting provider and region (EU), backup/RPO expectations beyond 24 h.
5. Alpha test organization credentials (checklist above).
6. Whether ALL (lek) prices are needed in addition to EUR.
