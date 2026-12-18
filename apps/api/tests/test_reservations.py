"""R10/R11: double-booking protection, release and audit trail (needs PostgreSQL)."""

import threading
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import Conflict
from app.core.rbac import Role
from app.models import AuditEvent, Reservation, Unit
from app.models.catalog import UnitStatus
from app.models.sales import ReservationStatus
from app.modules.inventory.service import (
    expire_due_reservations,
    release_reservation,
    reserve_unit,
)
from tests.factories import make_world

pytestmark = pytest.mark.db


def test_concurrent_reservations_only_one_wins(
    session_factory: sessionmaker[Session], db: Session
) -> None:
    w = make_world(db)
    unit, customers = w["unit"], w["customers"]
    barrier = threading.Barrier(2)
    results: list[str] = []

    def attempt(customer_id: object) -> None:
        with session_factory() as s:
            barrier.wait()
            try:
                reserve_unit(s, unit_id=unit.id, customer_id=customer_id, agent_id=None)
                results.append("ok")
            except Conflict:
                results.append("conflict")

    threads = [threading.Thread(target=attempt, args=(c.id,)) for c in customers]
    for th in threads:
        th.start()
    for th in threads:
        th.join()

    assert sorted(results) == ["conflict", "ok"]
    with session_factory() as s:
        active = s.scalars(select(Reservation).where(Reservation.status == "ACTIVE")).all()
        assert len(active) == 1
        assert s.get(Unit, unit.id).status == UnitStatus.RESERVED


def test_database_rejects_second_active_reservation(db: Session) -> None:
    """Even code that skips the service lock cannot create a double booking."""
    w = make_world(db)
    now = datetime.now(UTC)
    for c in w["customers"]:
        db.add(
            Reservation(
                unit_id=w["unit"].id,
                customer_id=c.id,
                reserved_at=now,
                expires_at=now + timedelta(days=1),
            )
        )
    with pytest.raises(IntegrityError):
        db.commit()


def test_release_and_expiry_free_the_unit(db: Session) -> None:
    w = make_world(db)
    r = reserve_unit(
        db, unit_id=w["unit"].id, customer_id=w["customers"][0].id, agent_id=None, days=1
    )
    release_reservation(db, reservation_id=r.id, reason="Klienti tërhoqi ofertën")
    assert db.get(Unit, w["unit"].id).status == UnitStatus.AVAILABLE

    r2 = reserve_unit(
        db, unit_id=w["unit"].id, customer_id=w["customers"][1].id, agent_id=None, days=1
    )
    assert expire_due_reservations(db, now=datetime.now(UTC) + timedelta(days=2)) == 1
    db.refresh(r2)
    assert r2.status == ReservationStatus.EXPIRED
    assert db.get(Unit, w["unit"].id).status == UnitStatus.AVAILABLE


def test_actions_are_audited_and_audit_is_immutable(db: Session) -> None:
    w = make_world(db)
    reserve_unit(db, unit_id=w["unit"].id, customer_id=w["customers"][0].id, agent_id=None)
    actions = db.scalars(
        select(AuditEvent.action).where(AuditEvent.entity_id == str(w["unit"].id))
    ).all()
    assert {"create", "update", "reserve"} <= set(actions)
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("UPDATE audit_events SET action = 'tampered'"))
    db.rollback()


def test_reservation_api_enforces_rbac(client: TestClient, db: Session) -> None:
    w = make_world(db)

    def token(role: Role) -> dict[str, str]:
        res = client.post(
            "/api/v1/auth/login",
            data={"username": f"{role.value.lower()}@t.test", "password": "pw"},
        )
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    body = {"unit_id": str(w["unit"].id), "customer_id": str(w["customers"][0].id)}
    viewer = client.post("/api/v1/reservations", json=body, headers=token(Role.VIEWER))
    assert viewer.status_code == 403

    agent_headers = token(Role.SALES_AGENT)
    first = client.post("/api/v1/reservations", json=body, headers=agent_headers)
    assert first.status_code == 201, first.text
    again = client.post(
        "/api/v1/reservations", json=body, headers={**agent_headers, "Accept-Language": "en"}
    )
    assert again.status_code == 409
    assert again.json()["code"] == "unit.not_available"

    me = client.get("/api/v1/auth/me", headers=agent_headers).json()
    assert me["role"] == "SALES_AGENT" and "reservations:create" in me["permissions"]
