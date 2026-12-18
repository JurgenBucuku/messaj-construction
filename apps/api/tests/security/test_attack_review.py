"""Attack-class review (ATTACK_REVIEW.md): local-only, test-database-only probes.

Conventions:
  * A test that PASSES documents a control that holds (regression guard).
  * A test marked xfail(strict=True) asserts the SECURE behaviour that the current code does
    NOT provide. It stays green while the issue exists and turns red (XPASS) once it is fixed,
    so the marker must then be removed.
Nothing here touches AlphaWeb, S3 (memory backend) or any real service.
"""

import csv
import io
import threading
import time
from datetime import date
from decimal import Decimal

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import Conflict
from app.core.rbac import Role
from app.main import create_app
from app.models import Receipt, Reservation, Sale, Unit
from app.models.sales import PaymentMethod, ReservationStatus
from app.modules.inventory import service as inventory
from app.modules.inventory.service import reserve_unit
from app.modules.sales import service
from tests.factories import make_world, staff_headers

pytestmark = pytest.mark.db

PLAN = service.PlanSpec(
    down_payment=Decimal("30000"),
    installments=3,
    first_due=date(2026, 1, 31),
    interval_months=1,
    method=PaymentMethod.BANK,
)


def _run(session_factory: sessionmaker[Session], n: int, fn) -> list[object]:
    """Run fn(session, i) in n threads released together; return result or exception each."""
    barrier = threading.Barrier(n)
    out: list[object] = [None] * n

    def worker(i: int) -> None:
        with session_factory() as s:
            barrier.wait()
            try:
                out[i] = fn(s, i)
            except Exception as exc:  # noqa: BLE001 - the exception type is the result
                out[i] = exc

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    return out


def _sale(db: Session, w: dict, customer: int = 0) -> Sale:
    return service.create_sale(
        db,
        unit_id=w["unit"].id,
        customer_id=w["customers"][customer].id,
        final_price=Decimal("100000"),
        plan=PLAN,
        agent_id=None,
    )


def _pay(s: Session, sale_id, amount: str, key: str) -> Receipt:
    return service.record_payment(
        s,
        sale_id=sale_id,
        amount=Decimal(amount),
        method=PaymentMethod.CASH,
        received_on=date(2026, 2, 1),
        idempotency_key=key,
        recorded_by=None,
    )


# ------------------------------------------------------------------ 10. race conditions


def test_parallel_sales_same_unit_exactly_one_wins(
    session_factory: sessionmaker[Session], db: Session
) -> None:
    w = make_world(db)
    unit_id = w["unit"].id
    custs = [c.id for c in w["customers"]] * 3

    def sell(s: Session, i: int) -> Sale:
        return service.create_sale(
            s,
            unit_id=unit_id,
            customer_id=custs[i],
            final_price=Decimal("100000"),
            plan=PLAN,
            agent_id=None,
        )

    res = _run(session_factory, 6, sell)
    assert sum(isinstance(r, Sale) for r in res) == 1, res
    assert all(isinstance(r, Conflict) for r in res if not isinstance(r, Sale)), res
    with session_factory() as s:
        assert len(s.scalars(select(Sale).where(Sale.status != "CANCELLED")).all()) == 1


def test_parallel_reserve_vs_sale_never_both(
    session_factory: sessionmaker[Session], db: Session
) -> None:
    w = make_world(db)
    unit_id, (a, b) = w["unit"].id, [c.id for c in w["customers"]]

    def act(s: Session, i: int) -> object:
        if i == 0:
            return reserve_unit(s, unit_id=unit_id, customer_id=a, agent_id=None)
        return service.create_sale(
            s,
            unit_id=unit_id,
            customer_id=b,
            final_price=Decimal("100000"),
            plan=PLAN,
            agent_id=None,
        )

    _run(session_factory, 2, act)
    with session_factory() as s:
        active = s.scalars(select(Reservation).where(Reservation.status == "ACTIVE")).all()
        open_sales = s.scalars(select(Sale).where(Sale.status != "CANCELLED")).all()
        assert not (active and open_sales), "unit is both reserved and sold"
        assert len(active) + len(open_sales) == 1


def test_parallel_same_idempotency_key_creates_one_receipt(
    session_factory: sessionmaker[Session], db: Session
) -> None:
    w = make_world(db)
    sale = _sale(db, w)
    res = _run(session_factory, 8, lambda s, i: _pay(s, sale.id, "40000", "idem-parallel-1"))
    assert all(isinstance(r, Receipt) for r in res), res
    assert len({r.id for r in res}) == 1
    with session_factory() as s:
        assert len(s.scalars(select(Receipt)).all()) == 1


def test_parallel_distinct_keys_cannot_overpay(
    session_factory: sessionmaker[Session], db: Session
) -> None:
    w = make_world(db)
    sale = _sale(db, w)  # total 100000
    res = _run(session_factory, 4, lambda s, i: _pay(s, sale.id, "60000", f"overpay-key-{i:04d}"))
    assert sum(isinstance(r, Receipt) for r in res) == 1, res
    with session_factory() as s:
        total = sum(r.amount for r in s.scalars(select(Receipt)))
        assert total <= Decimal("100000")


def test_parallel_reversal_of_same_receipt_creates_one_reversal(
    session_factory: sessionmaker[Session], db: Session
) -> None:
    w = make_world(db)
    sale = _sale(db, w)
    original = _pay(db, sale.id, "40000", "rev-base-0001")
    res = _run(
        session_factory,
        5,
        lambda s, i: service.reverse_receipt(
            s, receipt_id=original.id, reason="double click", recorded_by=None
        ),
    )
    assert sum(isinstance(r, Receipt) for r in res) == 1, res
    with session_factory() as s:
        assert len(s.scalars(select(Receipt).where(Receipt.kind == "REVERSAL")).all()) == 1


def test_expired_active_reservation_blocks_unit_until_job_runs(db: Session) -> None:
    """Characterisation (F-04): without the scheduled job, an expired hold keeps the unit."""
    w = make_world(db)
    a, b = w["customers"]
    long_ago = date(2020, 1, 1)
    from datetime import UTC, datetime

    reserve_unit(
        db,
        unit_id=w["unit"].id,
        customer_id=a.id,
        agent_id=None,
        days=1,
        now=datetime(2020, 1, 1, tzinfo=UTC),
    )
    assert long_ago.year == 2020
    with pytest.raises(Conflict):
        reserve_unit(db, unit_id=w["unit"].id, customer_id=b.id, agent_id=None)
    assert inventory.expire_due_reservations(db) == 1
    assert reserve_unit(db, unit_id=w["unit"].id, customer_id=b.id, agent_id=None)


@pytest.mark.xfail(
    strict=True,
    reason="ABBA lock order: release_reservation locks reservation->unit, create_sale locks "
    "unit->reservation (inventory/service.py:277-289 vs sales/service.py:212-224)",
)
def test_release_vs_sale_does_not_deadlock(
    session_factory: sessionmaker[Session], db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = make_world(db)
    a = w["customers"][0]
    res = reserve_unit(db, unit_id=w["unit"].id, customer_id=a.id, agent_id=None)
    original = inventory._lock_unit

    def slow_lock_unit(s: Session, unit_id):  # widen the window between the two locks
        time.sleep(1.0)
        return original(s, unit_id)

    monkeypatch.setattr(inventory, "_lock_unit", slow_lock_unit)

    def act(s: Session, i: int) -> object:
        if i == 0:
            return inventory.release_reservation(s, reservation_id=res.id, reason="manager release")
        time.sleep(0.3)
        return service.create_sale(
            s,
            unit_id=w["unit"].id,
            customer_id=a.id,
            final_price=Decimal("100000"),
            plan=PLAN,
            agent_id=None,
        )

    out = _run(session_factory, 2, act)
    assert not any("Deadlock" in type(e).__name__ or "deadlock" in str(e).lower() for e in out), out
    with session_factory() as s:  # whatever happened, the unit state must stay coherent
        unit = s.get(Unit, w["unit"].id)
        active = s.scalars(
            select(Reservation).where(Reservation.status == ReservationStatus.ACTIVE)
        )
        assert not (unit.status == "AVAILABLE" and active.all())


# ------------------------------------------------------------------ 8. authorization


def test_every_route_has_a_server_side_guard() -> None:
    """Regression guard: a new route without auth/permission must be added here on purpose."""
    public = (
        "/health",
        "/public/",
        "/auth/login",
        "/auth/register",
        "/auth/verify-email",
        "/auth/password/forgot",
        "/auth/password/reset",
        "/auth/mfa/enroll",
        "/auth/mfa/confirm",
    )
    app = create_app()

    def guarded(dep) -> bool:
        name = getattr(dep.call, "__name__", "")
        if name in ("_checker", "get_current_session", "get_current_user") or name.startswith(
            ("_staff", "_customer")
        ):
            return True
        return any(guarded(d) for d in dep.dependencies)

    def routes(rs, prefix=""):
        for r in rs:
            if isinstance(r, APIRoute):
                yield prefix + r.path, r
            elif hasattr(r, "original_router"):
                yield from routes(
                    r.original_router.routes, prefix + (getattr(r, "prefix", "") or "")
                )

    missing = [
        p
        for p, r in routes(app.routes)
        if not any(p.endswith(x) or x in p for x in public) and not guarded(r.dependant)
    ]
    assert not missing, missing


@pytest.mark.xfail(
    strict=True,
    reason="require_customer() is a no-op for non-restricted users (access.py:106-108): a "
    "SALES_AGENT can attach another agent's customer by UUID",
)
def test_agent_cannot_reserve_for_another_agents_customer(client: TestClient, db: Session) -> None:
    w = make_world(db)
    agent_a, agent_b = w["users"][Role.SALES_AGENT], w["users"][Role.SALES_MANAGER]
    agent_b.role = Role.SALES_AGENT
    agent_b.email = "agent-b@t.test"
    customer = w["customers"][0]
    customer.owner_id = agent_a.id
    db.commit()
    r = client.post(
        "/api/v1/reservations",
        json={"unit_id": str(w["unit"].id), "customer_id": str(customer.id)},
        headers=staff_headers(agent_b),
    )
    assert r.status_code in (403, 404), r.text


def test_viewer_cannot_mutate_anything(client: TestClient, db: Session) -> None:
    w = make_world(db)
    h = staff_headers(w["users"][Role.VIEWER])
    body = {"unit_id": str(w["unit"].id), "customer_id": str(w["customers"][0].id)}
    for path in ("/api/v1/reservations", "/api/v1/sales"):
        assert client.post(path, json=body, headers=h).status_code == 403
    assert client.post(f"/api/v1/units/{w['unit'].id}/block", json={}, headers=h).status_code == 403


# ------------------------------------------------------------------ 11. export injection


@pytest.mark.xfail(
    strict=True,
    reason="CSV exports write user-controlled text unescaped (reporting/router.py:523-540)",
)
def test_csv_export_neutralises_formulas(client: TestClient, db: Session) -> None:
    w = make_world(db)
    unit = w["unit"]
    unit.code = "=1+1"
    db.commit()
    r = client.get(
        "/api/v1/reports/export/units.csv", headers=staff_headers(w["users"][Role.ADMIN])
    )
    assert r.status_code == 200, r.text
    cells = [c for row in csv.reader(io.StringIO(r.text.lstrip("﻿"))) for c in row]
    assert not [c for c in cells if c[:1] in ("=", "+", "-", "@")]


# ------------------------------------------------------------------ 13. long passwords


@pytest.mark.xfail(
    strict=True,
    reason="bcrypt 5 raises ValueError for >72 bytes; hash_password does not catch it "
    "(core/security.py:27) -> HTTP 500 on register/reset/admin create",
)
def test_long_password_is_not_a_server_error(db: Session) -> None:
    make_world(db)
    c = TestClient(create_app(), raise_server_exceptions=False)
    r = c.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Long Pass",
            "email": "long.pass@example.com",
            "password": "p" * 100,
            "consent": True,
        },
    )
    assert r.status_code < 500, r.status_code


# ------------------------------------------------------------------ 9. JWT / sessions


def test_jwt_alg_none_and_tampered_roles_are_rejected(client: TestClient, db: Session) -> None:
    import base64
    import json

    w = make_world(db)
    viewer = w["users"][Role.VIEWER]
    good = staff_headers(viewer)["Authorization"].split()[1]
    head, payload, _sig = good.split(".")

    def b64(d: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()

    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    claims["role"] = "ADMIN"
    for token in (
        f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64(claims)}.",
        f"{head}.{b64(claims)}.{_sig}",
    ):
        r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401
    # a valid token for a Viewer never yields Admin permissions, whatever the claim says
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {good}"}).json()
    assert me["role"] == "VIEWER" and "users:manage" not in me["permissions"]


def test_token_is_dead_after_logout(client: TestClient, db: Session) -> None:
    w = make_world(db)
    h = staff_headers(w["users"][Role.ADMIN])
    assert client.get("/api/v1/auth/me", headers=h).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=h).status_code == 204
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401
