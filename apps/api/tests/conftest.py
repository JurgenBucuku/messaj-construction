import os
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("STORAGE_BACKEND", "memory")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://messaj:messaj@localhost:5433/messaj_test"
)

from app.core.config import get_settings  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def _authorize_test_database() -> None:
    settings = get_settings()
    url = make_url(settings.database_url)
    if (
        settings.app_env != "test"
        or url.get_backend_name() != "postgresql"
        or url.database != "messaj_test"
        or os.getenv("MESSAJ_DESTRUCTIVE_TEST_URL") != settings.database_url
    ):
        pytest.fail("Schema reset requires explicit authorization for a disposable messaj_test DB")


def _db_available() -> bool:
    try:
        with create_engine(get_settings().database_url).connect() as conn:
            conn.execute(text("select 1"))
        return True
    except Exception:
        return False


@pytest.fixture(scope="session")
def migrated_db() -> Iterator[None]:
    _authorize_test_database()
    if not _db_available():
        pytest.skip("PostgreSQL not reachable (set DATABASE_URL); skipping DB tests")
    from alembic import command
    from alembic.config import Config

    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option(
        "script_location", os.path.join(os.path.dirname(__file__), "..", "migrations")
    )
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture
def session_factory(migrated_db: None) -> sessionmaker[Session]:
    _authorize_test_database()
    engine = create_engine(get_settings().database_url)
    with engine.begin() as conn:  # clean slate per test (audit rows included, via TRUNCATE)
        conn.execute(
            text(
                "TRUNCATE unit_grants, project_grants, email_deliveries, rate_windows, "
                "website_content, request_routes, "
                "architectural_assets, customer_request_events, "
                "customer_requests, favorites, auth_tokens, "
                "document_access_log, documents, entity_notes, "
                "integration_reconciliation_lines, integration_sync_runs, clearing_settlements, "
                "clearing_items, clearing_units, contracts, clearing_agreements, "
                "reservation_installments, notifications, integration_outbox, "
                "external_references, receipts, installments, sales, reservations, "
                "design_request_attachments, "
                "design_request_comments, design_requests, customer_activities, customers, units, "
                "floors, entrances, buildings, media_assets, projects, users, companies, "
                "audit_events CASCADE"
            )
        )
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def db(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as s:
        yield s


def unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"
