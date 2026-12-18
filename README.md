# Messaj Construction Management

Bilingual (Albanian/English) ERP + CRM for construction and real-estate developers: projects, interactive apartment selection, reservations, sales, contracts, collections, CRM, plan-change requests, reporting, RBAC and a full audit trail.

> Platformë dygjuhëshe (shqip/anglisht) për menaxhimin e projekteve rezidenciale. Arkitektura e plotë, me përmbledhje në shqip: [docs/architecture.md](docs/architecture.md).

| Part | Stack |
|------|-------|
| `apps/web` | Next.js 16, TypeScript, Tailwind CSS 4, shadcn/ui, next-intl (sq/en), GSAP |
| `apps/api` | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 |
| Storage | S3-compatible (MinIO locally) |
| CI/CD | GitLab CI (`.gitlab-ci.yml`) |

## Quick start (local)

Requirements: Docker, [uv](https://docs.astral.sh/uv/), Node.js 22.

```bash
cp .env.example .env
cp .env.example apps/api/.env

make infra          # PostgreSQL :5432 + MinIO :9000 (console :9001)
make migrate        # alembic upgrade head
make seed           # fictional demo data
make api            # http://localhost:8000/docs
cd apps/web && npm install && cd ../..
make web            # http://localhost:3000
```

Log in with `admin@messaj.demo` / `demo123`. Other demo roles: `manager@`, `agent@`, `finance@`, `architect@`, `viewer@messaj.demo` (same password).

Everything in containers instead: `cp .env.example .env && docker compose up -d --build` (http://localhost:3410).

## Commands

| | |
|-|-|
| `make test` | API tests (pytest; DB tests need PostgreSQL with database `messaj_test`) + web tests (vitest) |
| `make lint` | ruff, ruff format, mypy, eslint, tsc |
| `cd apps/api && uv run alembic revision --autogenerate -m "..."` | New migration (review it before committing) |
| API docs | Swagger `/docs`, ReDoc `/redoc`, spec `/api/v1/openapi.json` |

## What is in place (skeleton)

- Initial schema for all core entities (22 tables) with integrity constraints, append-only audit table and no-delete receipts (DB triggers).
- Auth (JWT), RBAC with 6 roles and 30 permissions, enforced on every endpoint.
- Automatic audit log of every change with actor, request id, IP and before/after values.
- Reservation service with row locking + partial unique indexes: a unit can never be reserved or sold twice (tested with concurrent requests).
- AlphaWeb adapter interface, transactional outbox with idempotency keys and a mock adapter (real adapter waits for API verification).
- Web: login, role-based navigation (from the client prototype), sq/en switching, overview with live inventory figures, SVG + GSAP floor-plan selector.

## Pushing to GitLab

```bash
git remote add origin git@gitlab.com:<group>/messaj.git
git push -u origin main
```

Then set CI/CD variables (`JWT_SECRET`, deploy credentials) in GitLab → Settings → CI/CD → Variables.
