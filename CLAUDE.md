# Messaj Construction — guide for AI agents and new developers

Bilingual (sq/en) ERP + CRM for a construction and real-estate developer: projects → buildings → floors → units, CRM, reservations, sales and contracts, collections, design/floor-plan requests, customer portal, public website, architectural studio, AlphaWeb accounting integration.

Read this file first. Open the docs below only when the task needs them; do not read the whole codebase.

## Stack

| Path | Tech |
|------|------|
| `apps/api` | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16, uv |
| `apps/web` | Next.js 16 (App Router), React 19, next-intl, Tailwind, GSAP, vitest, Playwright |
| `infra` | Postgres init SQL, MinIO bucket init (S3 storage) |

**Next.js 16 has breaking changes versus older versions.** Before writing web code, check `apps/web/AGENTS.md` and the guides in `apps/web/node_modules/next/dist/docs/`.

## Run

```powershell
docker compose up -d --build        # everything: db, minio, api (migrates + seeds), web
```

- **While someone is working in the app, do not rebuild containers** (a restart drops open editors and unsaved drawings). Use live reload instead: `docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build` (once), then code changes in `apps/web` and `apps/api/app` apply without a restart. Only dependency or migration changes need a rebuild. (The web container polls for changes, `next.config.ts` → `watchOptions`, because Docker on Windows sends no file events; a change to `next.config.ts` itself restarts `next dev` inside the container.)
- Web http://localhost:3410 · API http://localhost:8410/docs · MinIO console http://localhost:9411
- Login `admin@messaj.demo` / `demo123` (also `manager@`, `agent@`, `finance@`, `architect@`, `viewer@messaj.demo`)
- Native dev (no `make` on Windows): `docker compose up -d db minio minio-init`, then
  `cd apps/api; uv run python -m alembic upgrade head; uv run python -m app.seed; uv run uvicorn app.main:app --reload --port 8410`
  and `cd apps/web; npm run dev -- -p 3410`

## Checks

```powershell
cd apps/api; uv run ruff check .; uv run ruff format --check .; uv run mypy app; uv run pytest
cd apps/web; npm run lint; npm run typecheck; npm test
```

- DB tests reset the schema, so they refuse to run unless all of these hold: `APP_ENV=test`, `DATABASE_URL` points to a database named `messaj_test`, and `MESSAJ_DESTRUCTIVE_TEST_URL` equals `DATABASE_URL` (see `apps/api/tests/conftest.py`). Without PostgreSQL they are skipped.
- New migration: `cd apps/api; uv run alembic revision --autogenerate -m "..."`, then review the generated file. Naming: `YYYYMMDD_NNNN_topic.py` in `apps/api/migrations/versions/`.

## Code map

**API** (`apps/api/app`)
- `main.py`: app and router wiring
- `core/`: config, db session, `rbac.py` (roles and permissions), `audit.py` (automatic audit log), `security.py` (JWT, `require(...)` permission dependency, `require_project` scope check), `i18n.py`, `storage.py` (S3), `mail.py`, `ratelimit.py`, `errors.py`
- `models/`: SQLAlchemy models by domain (`catalog`, `sales`, `crm`, `design`, `documents`, `identity`, `integration`, `audit`, ...)
- `modules/<name>/`: one folder per domain with `router.py` (+ service code). Domains: admin, audit, auth, catalog, clearing, collections, crm, design, documents, integrations, inventory, notes, onboarding, portal, public, reporting, requests, sales. Project/unit access checks live in `modules/access.py`.
- `seed.py`: fictional demo data (never production)

**Web** (`apps/web/src`)
- `app/[locale]/(app)`: internal back-office · `(public)`: public website · `portal`: customer portal · `login`, `register`
- `app/api/*`: Next.js route handlers (file downloads/exports proxied to the API)
- `components/`: `ui`, `shell` (layout/nav), `explorer` (floor-plan selector), `studio` (architect), `public`, `onboarding`
- `i18n/` + `apps/web/messages/`: sq/en translations. Every user-facing string needs both languages.
- `lib/`: API client and helpers

## Rules that must not be broken

- **Module boundaries:** business rules live in services, not routers or UI. A module calls another module's service, never its router or tables. Services own the transaction (`commit`) so action + audit + outbox rows commit together.
- **RBAC on the server:** every endpoint uses `Depends(require(Permission.X))`. The web only hides what is not allowed; it never grants access.
- **No double sale:** reservations/sales use `SELECT … FOR UPDATE` on the unit plus partial unique indexes. Keep both.
- **Audit is append-only:** a DB trigger blocks UPDATE/DELETE on audit events. Financial records are never hard-deleted; use `CANCELLED`/`VOID`/`REVERSAL`. Master data uses `is_archived`.
- **Data conventions:** UUID PKs; `timestamptz` UTC (UI shows `Europe/Tirane`); money is `NUMERIC(14,2)` + `currency`, never float; enums are `VARCHAR + CHECK`, not PG enums; translatable text is JSONB `{"sq": ..., "en": ...}`; constraint names use `uq_`/`fk_`/`ck_`/`ix_`.
- **Albanian is the primary language.** API errors follow `Accept-Language`.
- **AlphaWeb:** only a mock adapter + transactional outbox with idempotency keys exist. The real API is not verified; staging must never write to Alpha production.
- Demo data is fictional; never put real client data in seeds, tests or staging.

## Where to read more

| Need | Doc |
|------|-----|
| Glossary (sq), business processes, features per process | `docs/fjalor-dhe-procese-biznesi.md` |
| What each role does, step-by-step flows across roles (sq) | `docs/rolet-dhe-flow-et.md` |
| Architecture, data model, state machines, money flows | `docs/architecture.md` (current; the root `architecture.md` is an older copy, ignore it) |
| What is done / missing | `docs/implementation-status.md`, `docs/release-notes.md` |
| Roles and permissions | `docs/role-permissions.md` |
| Why a decision was made | `docs/adr/` (12 short ADRs) |
| Client requirements v2.1 and traceability | `docs/requirements/` |
| Backlog, user stories, acceptance criteria | `docs/product-backlog.md`, `docs/user-stories.md`, `docs/acceptance-criteria.md` |
| Project import, file formats, contracts | `docs/project-import-guide.md`, `docs/architectural-file-formats.md`, `docs/contract-template-guide.md` |

Update the relevant doc in the same change as the code it describes.
