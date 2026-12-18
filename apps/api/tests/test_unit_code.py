"""Changing a unit's code (studios coded "Q2/BK1A1"): audited, unique, other units untouched."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import Role
from app.models.audit import AuditEvent
from app.models.catalog import Unit
from app.modules.inventory import service as inventory_service

from .test_manual_authoring import _hierarchy, _unit, _users
from .test_portal_requests import API, _h

pytestmark = pytest.mark.db

REASON = "Kodifikimi i garsoniereve sipas Bonitës"


def test_studio_code_change_is_audited_and_unique(client: TestClient, db: Session) -> None:
    users, w = _users(db)
    mgr = users[Role.SALES_MANAGER]
    h = _hierarchy(client, mgr, "Q2")
    fid = h["floor"]["id"]
    studio = _unit(client, mgr, fid, unit_code="Q2/K1A1", typology="1+0").json()
    flat = _unit(client, mgr, fid, unit_code="Q2/K1A2").json()

    def rename(unit: dict[str, str], code: str, user: object = mgr, **extra: object) -> object:
        db.expire_all()
        version = db.get(Unit, uuid.UUID(unit["id"])).version  # type: ignore[union-attr]
        body = {"code": code, "version": version, "reason": REASON, **extra}
        return client.post(f"{API}/units/{unit['id']}/code", json=body, headers=_h(user))

    # Upper-cased like the import; the audit keeps before/after and the reason.
    r = rename(studio, "q2/bk1a1")
    assert r.status_code == 200, r.text  # type: ignore[attr-defined]
    assert r.json()["code"] == "Q2/BK1A1"  # type: ignore[attr-defined]
    event = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.entity_id == studio["id"])
        .order_by(AuditEvent.occurred_at.desc())
    ).first()
    assert event is not None and event.reason == REASON
    assert (event.before or {}).get("code") == "Q2/K1A1"
    assert (event.after or {}).get("code") == "Q2/BK1A1"
    # Other units keep their codes.
    db.expire_all()
    assert db.get(Unit, uuid.UUID(flat["id"])).code == "Q2/K1A2"  # type: ignore[union-attr]

    # A code already used in the building is refused (case-insensitive).
    r = rename(flat, "q2/bk1a1")
    assert r.status_code == 422  # type: ignore[attr-defined]
    assert r.json()["issues"][0]["code"] == "exists"  # type: ignore[attr-defined]
    # A reason is required, and a stale version is a conflict.
    assert rename(flat, "Q2/K1A9", reason="").status_code == 422  # type: ignore[attr-defined]
    r = client.post(
        f"{API}/units/{flat['id']}/code",
        json={"code": "Q2/K1A9", "version": 999, "reason": REASON},
        headers=_h(mgr),
    )
    assert r.status_code == 409
    # Agents cannot rename.
    assert rename(flat, "Q2/K1A9", users[Role.SALES_AGENT]).status_code == 403  # type: ignore[attr-defined]

    # A reserved unit can still be recoded: the code is its name, not a commercial term.
    inventory_service.reserve_unit(
        db,
        unit_id=uuid.UUID(flat["id"]),
        customer_id=w["customers"][0].id,
        agent_id=users[Role.SALES_AGENT].id,
    )
    r = rename(flat, "Q2/BK1A2")
    assert r.status_code == 200 and r.json()["status"] == "RESERVED"  # type: ignore[attr-defined]
