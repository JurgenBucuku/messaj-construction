"""Merging free units of one floor into a new unit, and undoing it (split).

The sources are archived (never deleted) and point to the merged unit; published floor plans
stay live while their regions move to the merged unit in a draft for the architect to review.
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import staging_art as art
from app.core.rbac import Role
from app.models.audit import AuditEvent
from app.models.catalog import ArchitecturalAsset, Unit
from app.modules.inventory import service as inventory_service

from .test_manual_authoring import _hierarchy, _unit, _users
from .test_onboarding import _asset
from .test_portal_requests import API, _h

pytestmark = pytest.mark.db

REASON = "Klienti e blen si një apartament"


def _published_plan(
    client: TestClient, db: Session, users: Any, h: dict[str, Any], units: list[dict[str, Any]]
) -> tuple[str, dict[str, Any]]:
    mgr, arch = users[Role.SALES_MANAGER], users[Role.ARCHITECT]
    specs = [art.UnitSpec(u["id"], u["code"], "1+1", "APARTMENT", None) for u in units]
    svg, polys, _w, _h2 = art.floor_plan(specs, art.palette("MRG"), "Floor 1")
    plan = _asset(
        client,
        arch,
        h["building"]["id"],
        "FLOOR_PLAN_SVG",
        "Floor_01.svg",
        svg,
        floor_id=h["floor"]["id"],
    )
    pid = plan.json()["id"]  # type: ignore[attr-defined]
    r = client.put(
        f"{API}/architecture/{pid}", json={"revision": 1, "polygons": polys}, headers=_h(arch)
    )
    assert r.status_code == 200, r.text
    assert client.post(f"{API}/architecture/{pid}/submit", headers=_h(arch)).status_code == 200
    assert client.post(f"{API}/architecture/{pid}/approve", headers=_h(mgr)).status_code == 200
    return pid, polys


def _draft(db: Session, floor_id: str) -> ArchitecturalAsset:
    db.expire_all()
    drafts = list(
        db.scalars(
            select(ArchitecturalAsset).where(
                ArchitecturalAsset.floor_id == uuid.UUID(floor_id),
                ArchitecturalAsset.published.is_(False),
                ArchitecturalAsset.review_status == "DRAFT",
            )
        )
    )
    assert len(drafts) == 1
    return drafts[0]


def _targets(asset: ArchitecturalAsset) -> dict[str, str]:
    regions = asset.regions or {k: {"target_id": k} for k in asset.polygons or {}}
    return {key: entry["target_id"] for key, entry in regions.items()}


def test_merge_moves_regions_to_a_draft_and_split_undoes_it(
    client: TestClient, db: Session
) -> None:
    users, _w = _users(db)
    mgr = users[Role.SALES_MANAGER]
    h = _hierarchy(client, mgr, "MRG1")
    fid = h["floor"]["id"]
    u1 = _unit(client, mgr, fid).json()
    u2 = _unit(client, mgr, fid, unit_code="A-102").json()
    u3 = _unit(client, mgr, fid, unit_code="A-103").json()
    pid, polys = _published_plan(client, db, users, h, [u1, u2, u3])

    r = client.post(
        f"{API}/units/merge",
        json={
            "unit_ids": [u1["id"], u2["id"]],
            "code": "a-101-102",
            "typology": "3+1",
            "reason": REASON,
        },
        headers=_h(mgr),
    )
    assert r.status_code == 201, r.text
    merged = r.json()
    assert merged["code"] == "A-101-102" and merged["typology"] == "3+1"
    assert (merged["net_area"], merged["gross_area"], merged["contract_area"]) == (
        "168.40",
        "197.00",
        "192.50",
    )
    assert merged["list_price"] is None and merged["status"] == "AVAILABLE"
    assert merged["plan_regions_moved"] == 2
    assert "A-101" in merged["notes"] and "A-102" in merged["notes"]

    # Sources: archived, never deleted, pointing to the merged unit; audited.
    db.expire_all()
    for src in (u1, u2):
        unit = db.get(Unit, uuid.UUID(src["id"]))
        assert unit is not None and unit.is_archived
        assert unit.merged_into_id == uuid.UUID(merged["id"])
    assert db.scalar(
        select(AuditEvent.id).where(
            AuditEvent.entity_id == merged["id"], AuditEvent.action == "unit_merge"
        )
    )
    detail = client.get(f"{API}/units/{merged['id']}", headers=_h(mgr)).json()
    assert [u["code"] for u in detail["merged_from"]] == ["A-101", "A-102"]
    assert (
        client.get(f"{API}/units/{u1['id']}", headers=_h(mgr)).json()["merged_into"]["code"]
        == "A-101-102"
    )

    # The published plan is unchanged; the draft maps the merged unit and is fully covered.
    live = db.get(ArchitecturalAsset, uuid.UUID(pid))
    assert live is not None and live.published and live.polygons == polys
    draft = _draft(db, fid)
    assert sorted(_targets(draft).values()) == sorted([merged["id"], merged["id"], u3["id"]])
    coverage = client.get(
        f"{API}/architecture/{draft.id}/coverage", headers=_h(users[Role.ARCHITECT])
    ).json()
    assert set(coverage["expected"]) == {merged["id"], u3["id"]}
    assert coverage["ready"] is True

    # A merged source cannot be restored on its own: the split is the way back.
    r = client.post(f"{API}/units/{u1['id']}/restore", json={"reason": "undo"}, headers=_h(mgr))
    assert r.status_code == 409

    r = client.post(
        f"{API}/units/{merged['id']}/unmerge", json={"reason": "Klienti anuloi"}, headers=_h(mgr)
    )
    assert r.status_code == 200, r.text
    assert {u["code"] for u in r.json()["restored"]} == {"A-101", "A-102"}
    db.expire_all()
    assert db.get(Unit, uuid.UUID(merged["id"])).is_archived  # type: ignore[union-attr]
    for src in (u1, u2):
        unit = db.get(Unit, uuid.UUID(src["id"]))
        assert unit is not None and not unit.is_archived and unit.merged_into_id is None
    # The same draft is reused and its regions go back to the original units.
    draft = _draft(db, fid)
    assert sorted(_targets(draft).values()) == sorted([u1["id"], u2["id"], u3["id"]])


def test_merge_rules(client: TestClient, db: Session) -> None:
    users, w = _users(db)
    mgr = users[Role.SALES_MANAGER]
    h = _hierarchy(client, mgr, "MRG2")
    fid, bid = h["floor"]["id"], h["building"]["id"]
    u1 = _unit(client, mgr, fid).json()
    u2 = _unit(client, mgr, fid, unit_code="A-102").json()
    other_floor = client.post(
        f"{API}/buildings/{bid}/floors", json={"floor_level": "2"}, headers=_h(mgr)
    ).json()
    u3 = _unit(client, mgr, other_floor["id"], unit_code="A-201").json()
    body = {"code": "A-NEW", "reason": REASON}

    # Agents cannot merge; one unit is not a merge.
    r = client.post(
        f"{API}/units/merge",
        json={**body, "unit_ids": [u1["id"], u2["id"]]},
        headers=_h(users[Role.SALES_AGENT]),
    )
    assert r.status_code == 403
    r = client.post(f"{API}/units/merge", json={**body, "unit_ids": [u1["id"]]}, headers=_h(mgr))
    assert r.status_code == 422
    # Different floors.
    r = client.post(
        f"{API}/units/merge", json={**body, "unit_ids": [u1["id"], u3["id"]]}, headers=_h(mgr)
    )
    assert r.status_code == 422
    # The new code must be free (A-102 is taken).
    r = client.post(
        f"{API}/units/merge",
        json={**body, "code": "A-102", "unit_ids": [u1["id"], u2["id"]]},
        headers=_h(mgr),
    )
    assert r.status_code == 422
    assert ("unit_code", "exists") in {(i["field"], i["code"]) for i in r.json()["issues"]}
    # A reserved unit is locked: no merge, and nothing changed.
    inventory_service.reserve_unit(
        db,
        unit_id=uuid.UUID(u2["id"]),
        customer_id=w["customers"][0].id,
        agent_id=users[Role.SALES_AGENT].id,
    )
    r = client.post(
        f"{API}/units/merge", json={**body, "unit_ids": [u1["id"], u2["id"]]}, headers=_h(mgr)
    )
    assert r.status_code == 409
    db.expire_all()
    assert not db.get(Unit, uuid.UUID(u1["id"])).is_archived  # type: ignore[union-attr]
    assert db.scalar(select(Unit.id).where(Unit.code == "A-NEW")) is None
    # A unit that was never merged cannot be split.
    r = client.post(f"{API}/units/{u1['id']}/unmerge", json={"reason": "test"}, headers=_h(mgr))
    assert r.status_code == 422
