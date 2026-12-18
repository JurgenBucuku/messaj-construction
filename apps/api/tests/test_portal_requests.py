"""Unified auth, Customer Requests and Customer Portal (public website spec, section 6-9, 14)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import Role
from app.models import Unit
from app.models.catalog import Project, UnitStatus
from app.models.documents import Document, DocumentStatus, DocumentType
from app.models.identity import User
from app.models.requests import CustomerRequest, RequestStatus

from .factories import make_world, staff_headers

pytestmark = pytest.mark.db
API = "/api/v1"


def _h(user: User) -> dict[str, str]:
    return staff_headers(user)


def _register(client: TestClient, email: str, **extra: object) -> dict:
    body = {
        "full_name": "Ana Klienti",
        "email": email,
        "password": "a-strong-password",
        "locale": "sq",
        "consent": True,
        **extra,
    }
    r = client.post(f"{API}/auth/register", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _login(client: TestClient, email: str, password: str = "a-strong-password") -> Any:  # noqa: S107
    return client.post(f"{API}/auth/login", data={"username": email, "password": password})


def _customer(client: TestClient, db: Session, email: str) -> tuple[User, dict[str, str]]:
    out = _register(client, email)
    assert (
        client.post(f"{API}/auth/verify-email", json={"token": out["dev_token"]}).status_code == 200
    )
    r = _login(client, email)
    assert r.status_code == 200
    user = db.scalar(select(User).where(User.email == email))
    assert user is not None
    return user, {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_registration_creates_customer_only_and_requires_verification(
    client: TestClient, db: Session
) -> None:
    make_world(db)
    out = _register(client, "new@example.com", role="ADMIN", permissions=["users:manage"])
    assert out["verification_required"] is True
    user = db.scalar(select(User).where(User.email == "new@example.com"))
    assert user is not None and user.role == Role.CUSTOMER and user.customer_id is not None
    assert _login(client, "new@example.com").status_code == 403  # not verified yet
    assert (
        client.post(f"{API}/auth/verify-email", json={"token": out["dev_token"]}).status_code == 200
    )
    # Tokens are single use.
    assert (
        client.post(f"{API}/auth/verify-email", json={"token": out["dev_token"]}).status_code == 400
    )
    token = _login(client, "new@example.com").json()["access_token"]
    me = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["role"] == "CUSTOMER" and me["permissions"] == ["portal:access"]
    # Same answer for an existing address (no account enumeration), no second account.
    again = _register(client, "new@example.com")
    assert again.get("dev_token") is None
    assert len(list(db.scalars(select(User).where(User.email == "new@example.com")))) == 1


def test_customer_cannot_reach_staff_endpoints(client: TestClient, db: Session) -> None:
    make_world(db)
    _, h = _customer(client, db, "c1@example.com")
    for path in ("/customers", "/sales", "/requests", "/units", "/reports/center"):
        assert client.get(f"{API}{path}", headers=h).status_code == 403, path
    assert client.get(f"{API}/notifications", headers=h).json() == []


def test_reservation_request_flow_end_to_end(client: TestClient, db: Session) -> None:
    world = make_world(db)
    unit: Unit = world["unit"]  # type: ignore[assignment]
    users = world["users"]
    manager, agent = users[Role.SALES_MANAGER], users[Role.SALES_AGENT]  # type: ignore[index]

    # Public exploration needs no login; requesting does.
    assert client.get(f"{API}/public/units/{unit.id}").status_code == 200
    body = {"kind": "RESERVATION", "unit_id": str(unit.id), "message": "Interested"}
    assert client.post(f"{API}/portal/requests", json=body).status_code == 401

    cust, h = _customer(client, db, "buyer@example.com")
    r = client.post(f"{API}/portal/requests", json=body, headers=h)
    assert r.status_code == 201, r.text
    req_id = r.json()["id"]
    assert r.json()["status"] == "NEW"
    # A request does not touch inventory; duplicates are refused.
    db.refresh(unit)
    assert unit.status == UnitStatus.AVAILABLE
    assert client.post(f"{API}/portal/requests", json=body, headers=h).status_code == 409

    # Sales Manager sees it, assigns it to an agent.
    queue = client.get(f"{API}/requests", headers=_h(manager)).json()
    assert [q["id"] for q in queue] == [req_id]
    assert queue[0]["source"] == "PORTAL"
    r = client.post(
        f"{API}/requests/{req_id}/assign", json={"user_id": str(agent.id)}, headers=_h(manager)
    )
    assert r.status_code == 200 and r.json()["status"] == "ASSIGNED"
    assert (
        client.post(f"{API}/requests/{req_id}/approve", json={}, headers=_h(manager)).status_code
        == 409
    )
    assert (
        client.post(
            f"{API}/requests/{req_id}/status",
            json={"status": "PENDING_APPROVAL"},
            headers=_h(agent),
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"{API}/requests/{req_id}/status", json={"status": "IN_PROGRESS"}, headers=_h(agent)
        ).status_code
        == 200
    )
    # The agent works it but cannot approve.
    assert client.get(f"{API}/requests/{req_id}", headers=_h(agent)).status_code == 200
    r = client.post(
        f"{API}/requests/{req_id}/status",
        json={
            "status": "PENDING_APPROVAL",
            "note": "price agreed",
            "proposed_price_per_m2": "1500",
            "proposed_due_date": "2099-01-01",
        },
        headers=_h(agent),
    )
    assert r.status_code == 200
    assert (
        client.post(f"{API}/requests/{req_id}/approve", json={}, headers=_h(agent)).status_code
        == 403
    )
    # Finance and architects never see the sales request.
    assert (
        client.get(f"{API}/requests/{req_id}", headers=_h(users[Role.FINANCE])).status_code == 404
    )  # type: ignore[index]
    assert client.get(f"{API}/requests", headers=_h(users[Role.ARCHITECT])).json() == []  # type: ignore[index]

    # Manager approval creates the reservation and updates inventory, atomically.
    r = client.post(f"{API}/requests/{req_id}/approve", json={"days": 5}, headers=_h(manager))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "APPROVED" and r.json()["reservation_id"]
    db.refresh(unit)
    assert unit.status == UnitStatus.RESERVED
    detail = client.get(f"{API}/requests/{req_id}", headers=_h(manager)).json()
    assert [e["action"] for e in detail["events"]] == [
        "created",
        "assigned",
        "status",
        "status",
        "approved",
    ]

    # The customer portal shows the reservation and the request outcome + a notification.
    ov = client.get(f"{API}/portal/overview", headers=h).json()
    assert [x["unit_code"] for x in ov["reservations"]] == [unit.code]
    mine = client.get(f"{API}/portal/requests", headers=h).json()
    assert mine[0]["status"] == "APPROVED"
    notes = client.get(f"{API}/portal/notifications", headers=h).json()
    assert any(n["payload"]["status"] == "APPROVED" for n in notes)
    # Public availability matches the ERP inventory.
    assert client.get(f"{API}/public/units/{unit.id}").json()["status"] == "INQUIRY"
    assert cust.customer_id is not None


def test_customers_are_isolated(client: TestClient, db: Session) -> None:
    world = make_world(db)
    unit: Unit = world["unit"]  # type: ignore[assignment]
    _, h1 = _customer(client, db, "one@example.com")
    _, h2 = _customer(client, db, "two@example.com")
    body = {"kind": "VISIT", "unit_id": str(unit.id), "preferred_date": "2099-01-10"}
    req_id = client.post(f"{API}/portal/requests", json=body, headers=h1).json()["id"]
    assert client.get(f"{API}/portal/requests", headers=h2).json() == []
    assert client.post(f"{API}/portal/requests/{req_id}/cancel", headers=h2).status_code == 404
    assert (
        client.post(f"{API}/portal/requests/{req_id}/cancel", headers=h1).json()["status"]
        == "CANCELLED"
    )


def test_design_change_only_for_own_unit(client: TestClient, db: Session) -> None:
    world = make_world(db)
    unit: Unit = world["unit"]  # type: ignore[assignment]
    _, h = _customer(client, db, "d@example.com")
    body = {"kind": "DESIGN_CHANGE", "unit_id": str(unit.id), "message": "move a wall"}
    assert client.post(f"{API}/portal/requests", json=body, headers=h).status_code == 403


def test_portal_documents_require_explicit_customer_visibility(
    client: TestClient, db: Session
) -> None:
    make_world(db)
    cust, h = _customer(client, db, "docs@example.com")
    for visible in (False, True):
        db.add(
            Document(
                doc_type=DocumentType.ID_DOCUMENT,
                status=DocumentStatus.AVAILABLE,
                customer_id=cust.customer_id,
                original_filename=f"doc-{visible}.pdf",
                mime_type="application/pdf",
                size_bytes=10,
                sha256="0" * 64,
                storage_key=f"test/{visible}",
                customer_visible=visible,
            )
        )
    db.commit()
    ov = client.get(f"{API}/portal/overview", headers=h).json()
    docs = ov["documents"]
    assert [d["title"] for d in docs] == ["doc-True.pdf"]


def test_public_inquiry_consent_honeypot_and_routing(client: TestClient, db: Session) -> None:
    world = make_world(db)
    manager = world["users"][Role.SALES_MANAGER]  # type: ignore[index]
    base = {"kind": "CONTACT", "name": "Visitor", "email": "v@example.com", "message": "Hi"}
    assert (
        client.post(f"{API}/public/inquiries", json={**base, "consent": False}).status_code == 422
    )
    r = client.post(f"{API}/public/inquiries", json={**base, "consent": True, "website": "spam"})
    assert r.status_code == 201 and r.json()["reference"] is None
    r = client.post(f"{API}/public/inquiries", json={**base, "consent": True, "project": "TST"})
    assert r.status_code == 201 and r.json()["reference"].startswith("REQ-")
    reqs = list(db.scalars(select(CustomerRequest)))
    assert len(reqs) == 1 and reqs[0].status == RequestStatus.NEW
    # The sales lead is notified.
    notes = client.get(f"{API}/notifications", headers=_h(manager)).json()
    assert any(n["kind"] == "customer_request" for n in notes)


def test_new_request_notifies_everyone_who_may_open_it(client: TestClient, db: Session) -> None:
    world = make_world(db)
    unit: Unit = world["unit"]  # type: ignore[assignment]
    users = world["users"]
    _, h = _customer(client, db, "notified@example.com")
    body = {"kind": "RESERVATION", "unit_id": str(unit.id), "message": "Interested"}
    req_id = client.post(f"{API}/portal/requests", json=body, headers=h).json()["id"]

    def mine(role: Role) -> list[dict[str, Any]]:
        notes = client.get(f"{API}/notifications", headers=_h(users[role])).json()  # type: ignore[index]
        return [n for n in notes if n["kind"] == "customer_request"]

    # Admin, Sales Manager and (shared queue) Sales Agent; not Finance or the Architect.
    for role in (Role.ADMIN, Role.SALES_MANAGER, Role.SALES_AGENT):
        notes = mine(role)
        assert len(notes) == 1, role
        p = notes[0]["payload"]
        assert p["request_id"] == req_id and p["kind"] == "RESERVATION"
        assert p["project"] == "TST" and p["unit"] == "A-1.01" and p["customer"]
    for role in (Role.FINANCE, Role.ARCHITECT, Role.VIEWER):
        assert mine(role) == [], role

    # Opening the request reads the opener's notification, nobody else's.
    manager = users[Role.SALES_MANAGER]  # type: ignore[index]
    assert client.get(f"{API}/requests/{req_id}", headers=_h(manager)).status_code == 200
    assert mine(Role.SALES_MANAGER)[0]["read_at"] is not None
    assert mine(Role.ADMIN)[0]["read_at"] is None


def test_public_endpoints_are_rate_limited(client: TestClient, db: Session) -> None:
    make_world(db)
    base = {
        "kind": "CONTACT",
        "name": "Vi",
        "email": "v@example.com",
        "consent": True,
        "website": "x",
    }
    codes = [client.post(f"{API}/public/inquiries", json=base).status_code for _ in range(12)]
    assert codes[:10] == [201] * 10 and codes[-1] == 429


def test_unpublished_projects_are_hidden(client: TestClient, db: Session) -> None:
    world = make_world(db)
    project: Project = world["project"]  # type: ignore[assignment]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    project.is_published = False
    db.commit()
    assert all(p["code"] != "TST" for p in client.get(f"{API}/public/projects").json())
    assert client.get(f"{API}/public/projects/tst").status_code == 404
    assert client.get(f"{API}/public/units/{unit.id}").status_code == 404


def test_portal_seed_is_additive_and_leaves_inventory_alone(
    client: TestClient, db: Session
) -> None:
    from app.seed import seed, seed_deals, seed_portal

    seed(db)
    seed_deals(db)
    before = {u.id: u.status for u in db.scalars(select(Unit))}
    seed_portal(db)
    seed_portal(db)  # second run changes nothing

    user = db.scalar(select(User).where(User.email == "customer@messaj.demo"))
    assert user is not None and user.role == Role.CUSTOMER
    assert user.customer_id is not None and user.email_verified_at is not None
    reqs = list(db.scalars(select(CustomerRequest)))
    assert len(reqs) == 3 and all(r.status == RequestStatus.NEW for r in reqs)
    assert {u.id: u.status for u in db.scalars(select(Unit))} == before

    ov = client.get(f"{API}/portal/overview", headers=_h(user)).json()
    assert ov["properties"] and all(p["unit_id"] for p in ov["properties"])
    assert [d["title"] for d in ov["documents"]] == ["plani-i-pagesave-demo.pdf"]
    assert client.get(f"{API}/portal/requests", headers=_h(user)).json()[0]["kind"] == (
        "RESERVATION"
    )
