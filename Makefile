.PHONY: help infra up down api web migrate seed test lint

help:            ## Show targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/\t/'

infra:           ## Start PostgreSQL + MinIO
	docker compose up -d db minio minio-init

up:              ## Run the whole stack in containers
	docker compose --profile app up -d --build

down:            ## Stop everything
	docker compose --profile app down

migrate:         ## Apply database migrations
	cd apps/api && uv run python -m alembic upgrade head

seed:            ## Load fictional demo data (never in production)
	cd apps/api && uv run python -m app.seed

api:             ## Run the API with reload on :8410
	cd apps/api && uv run uvicorn app.main:app --reload --port 8410

web:             ## Run the web app on :3410
	cd apps/web && npm run dev -- -p 3410

test:            ## Run all tests
	cd apps/api && uv run pytest
	cd apps/web && npm test

lint:            ## Lint and type-check both apps
	cd apps/api && uv run ruff check . && uv run ruff format --check . && uv run mypy app
	cd apps/web && npm run lint && npm run typecheck
