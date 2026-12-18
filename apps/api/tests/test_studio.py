# ruff: noqa: E501
"""Architectural Studio: granular permissions, review workflow, alignment, archive,
notifications, audit history and document ownership by role."""

from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import staging_art as art
from app.core.rbac import Permission, Role, has_permission, may_upload_document
from app.models.audit import AuditEvent
from app.models.catalog import ArchitecturalAsset, Floor, Project, Unit, UnitStatus
from app.models.sales import Notification

from .factories import make_world
from .test_onboarding import _asset
from .test_portal_requests import API, _h

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _world(db: Session) -> tuple[dict[Role, object], Unit, Project]:
    w = make_world(db)
    return w["users"], w["unit"], w["project"]  # type: ignore[return-value]


def _facade(
    client: TestClient, user: object, unit: Unit, name: str = "Facade.svg", **kw: object
) -> dict:
    svg, polys, _w, _h2 = art.facade([1], art.palette("OBR"), **kw)  # type: ignore[arg-type]
    r = _asset(client, user, unit.building_id, "RENDER", name, svg)
    assert r.status_code == 201, r.text
    return r.json() | {"_polys": {str(unit.floor_id): polys[1]}}


def test_permission_matrix_is_granular() -> None:
    arch, mgr = Role.ARCHITECT, Role.SALES_MANAGER
    for p in ("VIEW", "UPLOAD", "EDIT", "MAP", "SUBMIT", "ARCHIVE"):
        assert has_permission(arch, Permission[f"ASSETS_{p}"])
    assert not has_permission(arch, Permission.ASSETS_PUBLISH)
    # The Architect publishes own photos and plans directly, but cannot approve other people's.
    assert has_permission(arch, Permission.ASSETS_PUBLISH_OWN)
    assert not has_permission(Role.ENGINEER, Permission.ASSETS_PUBLISH_OWN)
    # The manager approves publication without technical polygon editing rights.
    assert has_permission(mgr, Permission.ASSETS_PUBLISH)
    assert not has_permission(mgr, Permission.ASSETS_MAP)
    assert not has_permission(mgr, Permission.ASSETS_EDIT)
    for role in (Role.SALES_AGENT, Role.FINANCE, Role.VIEWER, Role.CUSTOMER):
        assert not any(
            has_permission(role, p)
            for p in Permission
            if p.value.startswith("architectural_assets:")
        )
    # Architects never receive financial, customer, contract or accounting access.
    for p in (
        Permission.SALES_READ,
        Permission.CUSTOMERS_READ,
        Permission.PAYMENTS_READ,
        Permission.DOCUMENTS_READ,
        Permission.INTEGRATIONS_MANAGE,
        Permission.FINANCE_DASHBOARD,
        Permission.REPORTS_READ,
    ):
        assert not has_permission(arch, p)


def test_review_workflow_keeps_previous_version_live_until_approval(
    client: TestClient, db: Session
) -> None:
    users, unit, project = _world(db)
    arch, mgr, agent = users[Role.ARCHITECT], users[Role.SALES_MANAGER], users[Role.SALES_AGENT]
    v1 = _facade(client, arch, unit)
    # Unauthorized users cannot modify geometry; the manager cannot draw either.
    for who, code in ((agent, 403), (mgr, 403)):
        r = client.put(
            f"{API}/architecture/{v1['id']}",
            json={"revision": 1, "polygons": v1["_polys"]},
            headers=_h(who),
        )
        assert r.status_code == code
    r = client.put(
        f"{API}/architecture/{v1['id']}",
        json={"revision": 1, "polygons": v1["_polys"]},
        headers=_h(arch),
    )
    assert r.status_code == 200
    # No direct publication from the editor, and the architect cannot approve.
    r = client.put(
        f"{API}/architecture/{v1['id']}",
        json={"revision": 2, "polygons": v1["_polys"], "publish": True},
        headers=_h(arch),
    )
    assert r.status_code == 403
    assert (
        client.post(f"{API}/architecture/{v1['id']}/approve", headers=_h(mgr)).status_code == 409
    )  # not submitted
    sub = client.post(
        f"{API}/architecture/{v1['id']}/submit", json={"note": "Ready"}, headers=_h(arch)
    )
    assert sub.status_code == 200 and sub.json()["review_status"] == "PENDING_REVIEW"
    assert (
        client.post(f"{API}/architecture/{v1['id']}/approve", headers=_h(arch)).status_code == 403
    )
    # Pending drafts are not public.
    assert client.get(f"{API}/public/architecture/{v1['id']}/file").status_code == 404
    # The publishers were notified; agents do not see studio notifications.
    note = db.scalar(
        select(Notification).where(
            Notification.kind == "asset_review_requested", Notification.user_id == mgr.id
        )
    )  # type: ignore[attr-defined]
    assert note and note.payload["asset_id"] == v1["id"]
    assert any(
        n["kind"] == "asset_review_requested"
        for n in client.get(f"{API}/notifications", headers=_h(mgr)).json()
    )
    assert client.get(f"{API}/notifications", headers=_h(arch)).json() == []
    # Reviewer previews the queue and approves.
    queue = client.get(f"{API}/studio/assets?status=PENDING_REVIEW", headers=_h(mgr)).json()
    assert [a["id"] for a in queue] == [v1["id"]] and queue[0]["submitted_by_name"] == "ARCHITECT"
    ok = client.post(
        f"{API}/architecture/{v1['id']}/approve",
        json={"revision": sub.json()["revision"]},
        headers=_h(mgr),
    )
    assert (
        ok.status_code == 200 and ok.json()["published"] and ok.json()["reviewed_by"] == str(mgr.id)
    )  # type: ignore[attr-defined]
    assert client.get(f"{API}/public/architecture/{v1['id']}/file").status_code == 200
    assert any(
        n["kind"] == "asset_published"
        for n in client.get(f"{API}/notifications", headers=_h(arch)).json()
    )

    # Replacement with identical dimensions: geometry may be inherited explicitly, the
    # alignment must still be confirmed, and v1 stays live while v2 is in review.
    v2 = _facade(client, arch, unit, "Facade_v2.svg")
    assert v2["alignment"] == "SAME_DIMENSIONS"
    inh = client.post(f"{API}/architecture/{v2['id']}/inherit-geometry", headers=_h(arch))
    assert (
        inh.status_code == 200
        and inh.json()["polygons"] == v1["_polys"]
        and inh.json()["alignment"] == "INHERITED"
    )
    assert client.post(f"{API}/architecture/{v2['id']}/submit", headers=_h(arch)).status_code == 422
    sub2 = client.post(
        f"{API}/architecture/{v2['id']}/submit", json={"confirm_alignment": True}, headers=_h(arch)
    )
    assert sub2.status_code == 200 and sub2.json()["alignment"] == "CONFIRMED"
    live = client.get(f"{API}/architecture/{project.id}/explorer", headers=_h(agent)).json()
    assert [a["id"] for a in live if a["kind"] == "RENDER"] == [v1["id"]]
    # Rejection sends it back to the architect with the note.
    rej = client.post(
        f"{API}/architecture/{v2['id']}/reject", json={"note": "Floor 1 offset"}, headers=_h(mgr)
    )
    assert rej.status_code == 200 and rej.json()["review_note"] == "Floor 1 offset"
    assert any(
        n["kind"] == "asset_rejected" and n["payload"]["note"] == "Floor 1 offset"
        for n in client.get(f"{API}/notifications", headers=_h(arch)).json()
    )
    assert (
        client.post(
            f"{API}/architecture/{v2['id']}/submit",
            json={"confirm_alignment": True},
            headers=_h(arch),
        ).status_code
        == 200
    )
    assert client.post(f"{API}/architecture/{v2['id']}/approve", headers=_h(mgr)).status_code == 200
    states = {
        a["id"]: a["review_status"]
        for a in client.get(f"{API}/architecture/{project.id}", headers=_h(arch)).json()
    }
    assert states[v1["id"]] == "SUPERSEDED" and states[v2["id"]] == "PUBLISHED"

    # Replacement with changed dimensions cannot inherit coordinates.
    other = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300"><rect width="400" height="300" fill="#ddd"/></svg>'
    v3 = _asset(client, arch, unit.building_id, "RENDER", "Facade_v3.svg", other).json()
    assert v3["alignment"] == "REALIGNMENT_REQUIRED"
    assert (
        client.post(f"{API}/architecture/{v3['id']}/inherit-geometry", headers=_h(arch)).status_code
        == 422
    )

    # Audit history records the workflow with actor names.
    hist = client.get(f"{API}/architecture/{v2['id']}/history", headers=_h(arch)).json()
    actions = [h["action"] for h in hist]
    assert {"asset_submit", "asset_reject", "asset_publish", "create"} <= set(actions)
    assert db.scalar(
        select(AuditEvent).where(
            AuditEvent.action == "asset_publish", AuditEvent.entity_id == v2["id"]
        )
    )
    assert (
        client.get(f"{API}/architecture/{v2['id']}/history", headers=_h(agent)).status_code == 403
    )


def test_archive_floor_plan_mapping_and_availability_from_inventory(
    client: TestClient, db: Session
) -> None:
    users, unit, project = _world(db)
    arch, mgr, agent = users[Role.ARCHITECT], users[Role.SALES_MANAGER], users[Role.SALES_AGENT]
    other_floor = Floor(building_id=unit.building_id, level=2)
    db.add(other_floor)
    db.commit()
    spec = art.UnitSpec(str(unit.id), unit.code, "2+1", "APARTMENT", None)
    svg, polys, _w, _h2 = art.floor_plan([spec], art.palette("OBR"), "Floor 1")
    plan = _asset(
        client,
        arch,
        unit.building_id,
        "FLOOR_PLAN_SVG",
        "Floor_01.svg",
        svg,
        floor_id=str(unit.floor_id),
    ).json()
    # A unit polygon must reference a unit on the plan's own floor.
    wrong = _asset(
        client,
        arch,
        unit.building_id,
        "FLOOR_PLAN_SVG",
        "Floor_02.svg",
        svg,
        floor_id=str(other_floor.id),
    ).json()
    assert (
        client.put(
            f"{API}/architecture/{wrong['id']}",
            json={"revision": 1, "polygons": polys},
            headers=_h(arch),
        ).status_code
        == 422
    )
    # Polygons carry geometry only: an availability status cannot be stored in them.
    bad = {str(unit.id): {"status": "AVAILABLE"}}
    assert (
        client.put(
            f"{API}/architecture/{plan['id']}",
            json={"revision": 1, "polygons": bad},
            headers=_h(arch),
        ).status_code
        == 422
    )
    assert (
        client.put(
            f"{API}/architecture/{plan['id']}",
            json={"revision": 1, "polygons": polys},
            headers=_h(arch),
        ).status_code
        == 200
    )
    client.post(f"{API}/architecture/{plan['id']}/submit", headers=_h(arch))
    client.post(f"{API}/architecture/{plan['id']}/approve", headers=_h(mgr))
    # Availability comes from inventory: reserving the unit changes the ERP detail while the
    # published geometry stays untouched.
    before = client.get(f"{API}/floors/{unit.floor_id}/plan-details", headers=_h(agent)).json()
    assert before[0]["status"] == "AVAILABLE"
    db.get(Unit, unit.id).status = UnitStatus.RESERVED  # type: ignore[union-attr]
    db.commit()
    after = client.get(f"{API}/floors/{unit.floor_id}/plan-details", headers=_h(agent)).json()
    assert after[0]["status"] == "RESERVED"
    live = client.get(f"{API}/architecture/{project.id}/explorer", headers=_h(agent)).json()
    assert live[0]["polygons"] == polys and "status" not in str(live[0]["polygons"])

    public_architecture = f"{API}/public/projects/{project.code}/architecture"
    assert client.get(public_architecture).json()[0]["polygons"] == polys
    other_unit = Unit(
        building_id=unit.building_id,
        floor_id=other_floor.id,
        code="A-2.01",
        net_area=unit.net_area,
        gross_area=unit.gross_area,
    )
    db.add(other_unit)
    db.flush()
    stored_plan = db.get(ArchitecturalAsset, UUID(plan["id"]))
    assert stored_plan is not None
    stored_plan.polygons = {
        str(unit.id): {"status": "RESERVED"},
        str(other_unit.id): polys[str(unit.id)],
    }
    db.commit()
    assert client.get(public_architecture).json()[0]["polygons"] == {}
    stored_plan.polygons = polys
    db.commit()

    # Archive: the architect withdraws drafts but not live plans; a published derivative's
    # source document cannot be archived.
    assert (
        client.post(
            f"{API}/architecture/{plan['id']}/archive", json={}, headers=_h(arch)
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{API}/architecture/{wrong['id']}/archive",
            json={"note": "wrong floor"},
            headers=_h(arch),
        ).json()["review_status"]
        == "ARCHIVED"
    )
    assert (
        client.post(f"{API}/architecture/{wrong['id']}/submit", headers=_h(arch)).status_code == 409
    )
    cad = _asset(
        client,
        arch,
        unit.building_id,
        "CAD",
        "Floor_01.dwg",
        b"AC1032" + b"\x00" * 64,
        floor_id=str(unit.floor_id),
    ).json()
    derived = _asset(
        client,
        arch,
        unit.building_id,
        "UNIT_PLAN",
        "A-1.01.svg",
        svg,
        floor_id=str(unit.floor_id),
        unit_id=str(unit.id),
        source_asset_id=cad["id"],
    ).json()
    client.post(f"{API}/architecture/{derived['id']}/submit", headers=_h(arch))
    assert (
        client.post(f"{API}/architecture/{derived['id']}/approve", headers=_h(mgr)).status_code
        == 200
    )
    assert (
        client.post(
            f"{API}/architecture/{cad['id']}/archive", json={}, headers=_h(arch)
        ).status_code
        == 409
    )
    # Technical sources stay private.
    assert client.get(f"{API}/public/architecture/{cad['id']}/file").status_code == 404
    assert client.get(f"{API}/architecture/{cad['id']}/file", headers=_h(agent)).status_code == 404

    # Dashboard coverage and asset register, without commercial data.
    summary = client.get(f"{API}/studio/summary", headers=_h(arch)).json()
    cov = next(p for p in summary["projects"] if p["code"] == "TST")["coverage"]
    assert cov["floors_with_plan"] == 1 and cov["units_mapped"] == 1 and cov["units_with_plan"] == 1
    text = str(summary) + str(client.get(f"{API}/studio/assets", headers=_h(arch)).json())
    for secret in ("price", "customer", "contract", "alpha"):
        assert secret not in text.lower()
    for who in (agent, users[Role.FINANCE], users[Role.VIEWER]):
        assert client.get(f"{API}/studio/summary", headers=_h(who)).status_code == 403


def test_document_ownership_by_role(client: TestClient, db: Session) -> None:
    w = make_world(db)
    users = w["users"]
    customer = w["customers"][0]  # type: ignore[index]

    def up(role: Role, doc_type: str) -> int:
        return client.post(
            f"{API}/documents",
            headers=_h(users[role]),  # type: ignore[index]
            data={"customer_id": str(customer.id), "doc_type": doc_type},
            files={"file": ("d.pdf", PDF, "application/pdf")},
        ).status_code

    assert up(Role.SALES_AGENT, "PROMISE_CONTRACT") == 201
    assert up(Role.SALES_AGENT, "PAYMENT_PROOF") == 403
    assert up(Role.FINANCE, "PAYMENT_PROOF") == 201
    assert up(Role.FINANCE, "CLEARING_AGREEMENT") == 201
    assert up(Role.FINANCE, "FINAL_CONTRACT") == 403
    assert up(Role.ARCHITECT, "OTHER") == 403
    assert up(Role.VIEWER, "OTHER") == 403
    assert not may_upload_document(Role.CUSTOMER, "OTHER")
    # Architects never read customer documents.
    assert client.get(f"{API}/documents", headers=_h(users[Role.ARCHITECT])).status_code == 403  # type: ignore[index]


def test_architect_publishes_photos_and_plans_in_one_step(client: TestClient, db: Session) -> None:
    users, unit, _project = _world(db)
    arch, agent = users[Role.ARCHITECT], users[Role.SALES_AGENT]
    v1 = _facade(client, arch, unit)
    # A mapped drawing still needs its polygons, even for the one-step publication.
    assert (
        client.post(f"{API}/architecture/{v1['id']}/publish", headers=_h(arch)).status_code == 422
    )
    r = client.put(
        f"{API}/architecture/{v1['id']}",
        json={"revision": 1, "polygons": v1["_polys"]},
        headers=_h(arch),
    )
    assert r.status_code == 200
    # Agents cannot publish; the architect can, without submit and without a second reviewer.
    assert (
        client.post(f"{API}/architecture/{v1['id']}/publish", headers=_h(agent)).status_code == 403
    )
    done = client.post(f"{API}/architecture/{v1['id']}/publish", headers=_h(arch))
    assert done.status_code == 200, done.text
    assert done.json()["published"] and done.json()["reviewed_by"] == str(arch.id)  # type: ignore[attr-defined]
    assert client.get(f"{API}/public/architecture/{v1['id']}/file").status_code == 200
    # Publishing twice is a conflict, and the audit trail says it was a direct publication.
    assert (
        client.post(f"{API}/architecture/{v1['id']}/publish", headers=_h(arch)).status_code == 409
    )
    event = db.scalar(
        select(AuditEvent).where(
            AuditEvent.action == "asset_publish", AuditEvent.entity_id == v1["id"]
        )
    )
    assert event is not None and event.after["direct"] is True  # type: ignore[index]
    # Technical documents are not publishable in one step; they keep their own review.
    doc = _asset(client, arch, unit.building_id, "ATTACHMENT", "Technical.pdf", PDF)
    assert doc.status_code == 201, doc.text  # type: ignore[attr-defined]
    assert (
        client.post(
            f"{API}/architecture/{doc.json()['id']}/publish",  # type: ignore[attr-defined]
            headers=_h(arch),
        ).status_code
        == 403
    )
