"""Manual, step-by-step project authoring (ADR 0014): same validation as the import,
locked units, archive instead of delete, audit history, architecture and project documents."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import staging_art as art
from app.core.rbac import Role
from app.models.audit import AuditEvent
from app.models.catalog import Unit, UnitStatus
from app.modules.catalog import structure
from app.modules.inventory import service as inventory_service

from .factories import make_world
from .test_onboarding import _asset, _book, _upload
from .test_portal_requests import API, _h

pytestmark = pytest.mark.db

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _users(db: Session) -> tuple[dict[Role, Any], dict[str, Any]]:
    w = make_world(db)
    return w["users"], w  # type: ignore[return-value]


def _project(client: TestClient, user: Any, code: str = "MAN1", **extra: Any) -> dict[str, Any]:
    body = {
        "project_code": code,
        "name_sq": "Rezidenca Manuale",
        "name_en": "Manual Residence",
        "city": "Tirana",
        "address": "Rruga Demo 2",
        "latitude": "41.3275",
        "longitude": "19.8187",
        "status": "PLANNING",
        **extra,
    }
    return client.post(f"{API}/projects", json=body, headers=_h(user)).json()


def _hierarchy(client: TestClient, mgr: Any, code: str = "MAN1") -> dict[str, Any]:
    p = _project(client, mgr, code)
    b = client.post(
        f"{API}/projects/{p['id']}/buildings",
        json={"building_code": "a", "name_sq": "Objekti A"},
        headers=_h(mgr),
    )
    assert b.status_code == 201, b.text
    bid = b.json()["id"]
    e = client.post(
        f"{API}/buildings/{bid}/entrances", json={"entrance_code": "01"}, headers=_h(mgr)
    )
    assert e.status_code == 201, e.text
    f = client.post(f"{API}/buildings/{bid}/floors", json={"floor_level": "1"}, headers=_h(mgr))
    assert f.status_code == 201, f.text
    return {"project": p, "building": b.json(), "entrance": e.json(), "floor": f.json()}


UNIT = {
    "unit_code": "a-101",
    "entrance_code": "01",
    "property_type": "APARTMENT",
    "typology": "2+1",
    "net_area": "84.20",
    "gross_area": "98.50",
    "contract_area": "96.25",
    "orientation": "s",
    "pricing_method": "PER_M2",
    "price_per_m2": "1333.33",
    "status": "AVAILABLE",
}


def _unit(client: TestClient, user: Any, floor_id: str, **extra: Any) -> Any:
    return client.post(f"{API}/floors/{floor_id}/units", json={**UNIT, **extra}, headers=_h(user))


def test_manual_project_is_a_draft_validated_like_the_import(
    client: TestClient, db: Session
) -> None:
    users, _w = _users(db)
    mgr = users[Role.SALES_MANAGER]
    p = _project(client, mgr, "man1")
    assert p["code"] == "MAN1" and p["is_published"] is False and p["slug"] == "man1"
    assert p["name"] == {"sq": "Rezidenca Manuale", "en": "Manual Residence"}
    # Duplicate code (case-insensitive), too precise coordinates, bad status: rejected.
    r = client.post(
        f"{API}/projects",
        json={"project_code": "Man1", "name_sq": "X", "latitude": "41.12345678", "status": "X"},
        headers={**_h(mgr), "Accept-Language": "en"},
    )
    assert r.status_code == 422
    codes = {(i["field"], i["code"]) for i in r.json()["issues"]}
    assert codes == {
        ("project_code", "exists"),
        ("latitude", "too_precise"),
        ("status", "invalid_enum"),
    }
    assert "already exists" in r.json()["message"]
    # Edit the name with history; the code is never renamed.
    r = client.patch(
        f"{API}/projects/{p['id']}",
        json={"name_sq": "Rezidenca e Re", "name_en": "New Residence", "project_code": "ZZZ"},
        headers=_h(mgr),
    )
    assert r.status_code == 200, r.text
    assert r.json()["code"] == "MAN1" and r.json()["name"]["sq"] == "Rezidenca e Re"
    assert r.json()["city"] is None  # manual edit clears what the form leaves empty
    events = client.get(f"{API}/projects/{p['id']}/history", headers=_h(mgr)).json()
    assert [e["action"] for e in events] == ["update", "create"]
    assert events[0]["before"]["name"]["sq"] == "Rezidenca Manuale"
    assert events[0]["after"]["name"]["sq"] == "Rezidenca e Re"
    assert events[0]["actor_name"] == mgr.full_name


def test_rbac_agent_viewer_and_others_cannot_author(client: TestClient, db: Session) -> None:
    users, w = _users(db)
    mgr = users[Role.SALES_MANAGER]
    h = _hierarchy(client, mgr)
    unit: Unit = w["unit"]
    for role in (Role.SALES_AGENT, Role.VIEWER, Role.FINANCE, Role.ENGINEER):
        u = users[role]
        assert _project(client, u, "NOPE").get("code") == "auth.forbidden"
        assert (
            client.post(
                f"{API}/projects/{h['project']['id']}/buildings",
                json={"building_code": "Z"},
                headers=_h(u),
            ).status_code
            == 403
        )
        assert _unit(client, u, h["floor"]["id"]).status_code == 403
        assert (
            client.patch(
                f"{API}/units/{unit.id}", json={**UNIT, "version": 1}, headers=_h(u)
            ).status_code
            == 403
        )
        assert (
            client.get(f"{API}/projects/{h['project']['id']}/history", headers=_h(u)).status_code
            == 403
        )
    # Admin has every permission.
    assert _project(client, users[Role.ADMIN], "ADM1")["code"] == "ADM1"


def test_architect_creates_a_project_with_several_buildings_but_no_units(
    client: TestClient, db: Session
) -> None:
    users, w = _users(db)
    arch, mgr = users[Role.ARCHITECT], users[Role.SALES_MANAGER]
    project = _project(client, arch, "ARCH2")
    assert project["code"] == "ARCH2"
    pid = project["id"]
    buildings = {}
    for code, name in (("Q1", "Objekti 1"), ("Q2", "Objekti 2")):
        b = client.post(
            f"{API}/projects/{pid}/buildings",
            json={"building_code": code, "name_sq": name},
            headers=_h(arch),
        )
        assert b.status_code == 201, b.text
        buildings[code] = b.json()["id"]
        e = client.post(
            f"{API}/buildings/{b.json()['id']}/entrances",
            json={"entrance_code": "01"},
            headers=_h(arch),
        )
        assert e.status_code == 201, e.text
        f = client.post(
            f"{API}/buildings/{b.json()['id']}/floors",
            json={"floor_level": "1", "label_sq": "Kati 1"},
            headers=_h(arch),
        )
        assert f.status_code == 201, f.text
    tree = client.get(f"{API}/projects/{pid}/structure", headers=_h(arch))
    assert tree.status_code == 200 and [b["code"] for b in tree.json()] == ["Q1", "Q2"]
    # Units, prices and the project history stay with Administrator and Sales Manager.
    floor_id = tree.json()[0]["floors"][0]["id"]
    assert _unit(client, arch, floor_id).status_code == 403
    assert client.get(f"{API}/projects/{pid}/history", headers=_h(arch)).status_code == 403
    assert _unit(client, mgr, floor_id).status_code == 201
    seen = client.get(f"{API}/projects/{pid}/structure", headers=_h(arch)).json()
    units = [u for b in seen for fl in b["floors"] for u in fl["units"]]
    assert units and all("list_price" not in u for u in units)
    assert any(
        "list_price" in u
        for b in client.get(f"{API}/projects/{pid}/structure", headers=_h(mgr)).json()
        for fl in b["floors"]
        for u in fl["units"]
    )


def test_manual_hierarchy_units_and_audit(client: TestClient, db: Session) -> None:
    users, _w = _users(db)
    mgr = users[Role.SALES_MANAGER]
    h = _hierarchy(client, mgr)
    bid, fid = h["building"]["id"], h["floor"]["id"]
    assert h["building"]["code"] == "A" and h["building"]["is_archived"] is False
    assert h["floor"]["label"] == {"sq": "Kati 1", "en": "Floor 1"}
    # Duplicates are rejected at every level.
    dup = client.post(f"{API}/buildings/{bid}/floors", json={"floor_level": "1"}, headers=_h(mgr))
    assert dup.status_code == 422 and dup.json()["issues"][0]["code"] == "exists"
    bad_level = client.post(
        f"{API}/buildings/{bid}/floors", json={"floor_level": "1.5"}, headers=_h(mgr)
    )
    assert bad_level.json()["issues"][0]["code"] == "invalid_int"
    dup = client.post(
        f"{API}/buildings/{bid}/entrances", json={"entrance_code": "01"}, headers=_h(mgr)
    )
    assert dup.status_code == 422

    r = _unit(client, mgr, fid)
    assert r.status_code == 201, r.text
    unit = r.json()
    # PER_M2 x contract area, rounded half-up with the import's warning.
    assert unit["code"] == "A-101" and unit["list_price"] == "128333.01"
    assert [w["code"] for w in unit["warnings"]] == ["rounded"]
    assert unit["orientation"] == "S" and unit["status"] == "AVAILABLE"
    # Same code again, unknown entrance, reserved status, net > gross (warning only).
    r = _unit(client, mgr, fid, entrance_code="09", status="RESERVED")
    assert r.status_code == 422
    assert {(i["field"], i["code"]) for i in r.json()["issues"]} == {
        ("unit_code", "exists"),
        ("entrance_code", "unknown_parent"),
        ("status", "status_requires_migration"),
    }
    r = _unit(
        client,
        mgr,
        fid,
        unit_code="A-102",
        net_area="99",
        pricing_method="FIXED",
        fixed_price="90000",
    )
    assert r.status_code == 201 and [w["code"] for w in r.json()["warnings"]] == ["net_above_gross"]

    # Edit: optimistic version, audited before/after, code and status never change.
    r = client.patch(
        f"{API}/units/{unit['id']}",
        json={**UNIT, "typology": "3+1", "status": "SOLD", "version": unit["version"]},
        headers=_h(mgr),
    )
    assert r.status_code == 200, r.text
    assert r.json()["typology"] == "3+1" and r.json()["status"] == "AVAILABLE"
    stale = client.patch(
        f"{API}/units/{unit['id']}", json={**UNIT, "version": unit["version"]}, headers=_h(mgr)
    )
    assert stale.status_code == 409 and stale.json()["code"] == "unit.stale"

    # Rename floor and building; every level is in the project history.
    assert client.patch(
        f"{API}/floors/{fid}", json={"label_sq": "Kati i parë"}, headers=_h(mgr)
    ).json()["label"] == {"sq": "Kati i parë", "en": "Floor 1"}
    client.patch(f"{API}/buildings/{bid}", json={"name_sq": "Kulla A"}, headers=_h(mgr))
    hist = client.get(f"{API}/projects/{h['project']['id']}/history", headers=_h(mgr)).json()
    seen = {(e["entity_type"], e["action"]) for e in hist}
    for entity in ("projects", "buildings", "entrances", "floors", "units"):
        assert (entity, "create") in seen
    assert ("floors", "update") in seen and ("units", "update") in seen
    unit_hist = client.get(
        f"{API}/projects/{h['project']['id']}/history",
        params={"entity_type": "units", "entity_id": unit["id"]},
        headers=_h(mgr),
    ).json()
    assert [e["action"] for e in unit_hist] == ["update", "create"]
    assert unit_hist[0]["before"] == {"typology": "2+1"} and unit_hist[0]["after"] == {
        "typology": "3+1"
    }
    # The ERP structure lists what was created manually.
    tree = client.get(f"{API}/projects/{h['project']['id']}/structure", headers=_h(mgr)).json()
    assert [u["code"] for u in tree[0]["floors"][0]["units"]] == ["A-101", "A-102"]
    assert tree[0]["floor_count"] == 1
    buildings = client.get(f"{API}/projects/{h['project']['id']}/buildings", headers=_h(mgr)).json()
    assert buildings[0]["entrances"] == ["01"] and buildings[0]["floors"][0]["units"] == 2


def test_locked_units_and_safe_archive(client: TestClient, db: Session) -> None:
    users, w = _users(db)
    mgr = users[Role.SALES_MANAGER]
    h = _hierarchy(client, mgr)
    fid = h["floor"]["id"]
    sold = _unit(client, mgr, fid).json()
    free = _unit(client, mgr, fid, unit_code="A-102").json()
    inventory_service.reserve_unit(
        db,
        unit_id=uuid.UUID(sold["id"]),
        customer_id=w["customers"][0].id,
        agent_id=users[Role.SALES_AGENT].id,
    )
    locked = db.get(Unit, uuid.UUID(sold["id"]))
    assert locked is not None and locked.status == UnitStatus.RESERVED
    db.refresh(locked)
    r = client.patch(
        f"{API}/units/{sold['id']}",
        json={**UNIT, "net_area": "80", "version": locked.version},
        headers=_h(mgr),
    )
    assert r.status_code == 422
    assert r.json()["issues"][0]["code"] == "locked_unit"
    assert r.json()["issues"][0]["params"]["fields"] == "net_area"
    # Same values (nothing changes) is accepted; the status is untouched.
    r = client.patch(
        f"{API}/units/{sold['id']}", json={**UNIT, "version": locked.version}, headers=_h(mgr)
    )
    assert r.status_code == 200 and r.json()["status"] == "RESERVED"
    # Units with commercial history are never archived; floors with active units neither.
    reason = {"reason": "Created by mistake"}
    r = client.post(f"{API}/units/{sold['id']}/archive", json=reason, headers=_h(mgr))
    assert r.status_code == 409 and r.json()["code"] == "structure.unit_in_use"
    r = client.post(f"{API}/floors/{fid}/archive", json=reason, headers=_h(mgr))
    assert r.status_code == 409 and r.json()["code"] == "structure.has_units"
    r = client.post(f"{API}/units/{free['id']}/archive", json=reason, headers=_h(mgr))
    assert r.status_code == 200 and r.json()["is_archived"] is True
    assert (
        db.scalar(
            select(AuditEvent.reason).where(
                AuditEvent.entity_id == free["id"], AuditEvent.action == "archive"
            )
        )
        == "Created by mistake"
    )
    listed = client.get(
        f"{API}/units", params={"project_id": h["project"]["id"]}, headers=_h(mgr)
    ).json()
    assert [u["code"] for u in listed] == ["A-101"]
    # An archived unit cannot be reserved or edited, and its code stays taken.
    with pytest.raises(Exception, match="unit.not_available"):
        inventory_service.reserve_unit(
            db, unit_id=uuid.UUID(free["id"]), customer_id=w["customers"][1].id, agent_id=None
        )
    db.rollback()
    assert _unit(client, mgr, fid, unit_code="A-102").json()["issues"][0]["code"] == "exists"
    assert (
        client.post(f"{API}/units/{free['id']}/restore", json=reason, headers=_h(mgr)).status_code
        == 200
    )
    # Agent cannot archive.
    assert (
        client.post(
            f"{API}/units/{free['id']}/archive", json=reason, headers=_h(users[Role.SALES_AGENT])
        ).status_code
        == 403
    )
    # An empty floor can be archived; units cannot be added to it.
    empty = client.post(
        f"{API}/buildings/{h['building']['id']}/floors", json={"floor_level": "-1"}, headers=_h(mgr)
    ).json()
    assert (
        client.post(f"{API}/floors/{empty['id']}/archive", json=reason, headers=_h(mgr)).status_code
        == 200
    )
    r = _unit(client, mgr, empty["id"], unit_code="P-01")
    assert ("floor_level", "archived") in {(i["field"], i["code"]) for i in r.json()["issues"]}


def test_import_and_manual_share_validation(client: TestClient, db: Session) -> None:
    users, _w = _users(db)
    mgr = users[Role.SALES_MANAGER]
    h = _hierarchy(client, mgr, "SHR1")
    bad = {"net_area": "84.123", "currency": "EURO", "property_type": "CASTLE", "status": "SOLD"}
    manual = _unit(client, mgr, h["floor"]["id"], unit_code="X-1", **bad).json()["issues"]
    row = [
        "SHR1",
        "A",
        "01",
        "1",
        "X-1",
        "CASTLE",
        "",
        "84.123",
        "90",
        "",
        "",
        "EURO",
        "",
        "",
        "",
        "SOLD",
        "",
    ]
    r = _upload(client, mgr, _book(Units=[row]))
    imported = [i for i in r.json()["issues"] if i["level"] == "error"]  # type: ignore[attr-defined]
    key = lambda i: (i["field"], i["code"])  # noqa: E731
    assert sorted(map(key, manual)) == sorted(map(key, imported))
    # The import sees manually created records as existing natural keys (no duplicates).
    row_ok = [
        "SHR1",
        "A",
        "01",
        "1",
        "A-101",
        "APARTMENT",
        "2+1",
        "84.20",
        "98.50",
        "96.25",
        "S",
        "EUR",
        "PER_M2",
        "1333.33",
        "",
        "AVAILABLE",
        "",
    ]
    _unit(client, mgr, h["floor"]["id"])
    r = _upload(
        client,
        mgr,
        _book(
            Buildings=[["SHR1", "A", "Objekti A", ""]],
            Entrances=[["SHR1", "A", "01"]],
            Floors=[["SHR1", "A", "1", "", ""]],
            Units=[row_ok],
        ),
    )
    summary = r.json()["summary"]  # type: ignore[attr-defined]
    assert summary["errors"] == 0
    assert summary["units"] == {"create": 0, "update": 0, "unchanged": 1}
    assert summary["floors"] == {"create": 0, "update": 0, "unchanged": 1}
    # Archived structure is reported by the import instead of being reused silently.
    empty = client.post(
        f"{API}/buildings/{h['building']['id']}/floors", json={"floor_level": "7"}, headers=_h(mgr)
    ).json()
    client.post(f"{API}/floors/{empty['id']}/archive", json={"reason": "typo"}, headers=_h(mgr))
    r = _upload(client, mgr, _book(Floors=[["SHR1", "A", "7", "", ""]]))
    assert [i["code"] for i in r.json()["issues"]] == ["archived"]  # type: ignore[attr-defined]


def test_shared_parsers_directly() -> None:
    ctx = structure.Issues()
    code, level, ecode, values = structure.unit_row(
        ctx,
        "manual",
        0,
        {
            "unit_code": "b-1",
            "floor_level": "2",
            "property_type": "parking",
            "net_area": "12",
            "gross_area": "12.5",
        },
    )
    assert (code, level, ecode) == ("B-1", 2, None) and ctx.errors == 0
    assert values["unit_type"] == "PARKING" and values["status"] == "AVAILABLE"
    assert structure.raw_row({"a": None, "b": 1}) == {"a": "", "b": "1"}


def test_manual_floor_and_units_flow_into_architecture_and_public_site(
    client: TestClient, db: Session
) -> None:
    users, _w = _users(db)
    mgr, arch = users[Role.SALES_MANAGER], users[Role.ARCHITECT]
    h = _hierarchy(client, mgr, "ARC1")
    fid, bid = h["floor"]["id"], h["building"]["id"]
    u1 = _unit(client, mgr, fid).json()
    u2 = _unit(client, mgr, fid, unit_code="A-102").json()
    # The editor's pickers come from /projects/{id}/buildings and /units: both list them.
    floors = client.get(f"{API}/projects/{h['project']['id']}/buildings", headers=_h(arch)).json()
    assert floors[0]["floors"][0]["id"] == fid
    codes = [
        u["code"]
        for u in client.get(
            f"{API}/units", params={"project_id": h["project"]["id"]}, headers=_h(arch)
        ).json()
    ]
    assert codes == ["A-101", "A-102"]
    specs = [art.UnitSpec(u["id"], u["code"], "2+1", "APARTMENT", None) for u in (u1, u2)]
    svg, polys, _w2, _h2 = art.floor_plan(specs, art.palette("OBR"), "Floor 1")
    plan = _asset(client, arch, bid, "FLOOR_PLAN_SVG", "Floor_01.svg", svg, floor_id=fid)
    assert plan.status_code == 201, plan.text  # type: ignore[attr-defined]
    pid = plan.json()["id"]  # type: ignore[attr-defined]
    r = client.put(
        f"{API}/architecture/{pid}", json={"revision": 1, "polygons": polys}, headers=_h(arch)
    )
    assert r.status_code == 200, r.text
    assert client.post(f"{API}/architecture/{pid}/submit", headers=_h(arch)).status_code == 200
    assert client.post(f"{API}/architecture/{pid}/approve", headers=_h(mgr)).status_code == 200
    # Draft project: nothing public until it is published from the CMS.
    assert client.get(f"{API}/public/projects/arc1/architecture").status_code == 404
    r = client.patch(
        f"{API}/projects/{h['project']['id']}/public",
        json={"is_published": True},
        headers=_h(mgr),
    )
    assert r.status_code == 200
    public = client.get(f"{API}/public/projects/arc1/architecture").json()
    assert public[0]["polygons"] == polys
    units = client.get(f"{API}/public/projects/arc1/floors/1").json()
    assert {u["id"] for u in units} == {u1["id"], u2["id"]}
    # Archiving a unit hides it and its polygon from the public site.
    client.post(f"{API}/units/{u2['id']}/archive", json={"reason": "merged"}, headers=_h(mgr))
    public = client.get(f"{API}/public/projects/arc1/architecture").json()
    assert set(public[0]["polygons"]) == {u1["id"]}
    assert [u["id"] for u in client.get(f"{API}/public/projects/arc1/floors/1").json()] == [
        u1["id"]
    ]
    # A new version of the published plan inherits its geometry (same dimensions).
    v2 = _asset(client, arch, bid, "FLOOR_PLAN_SVG", "Floor_01_v2.svg", svg, floor_id=fid).json()  # type: ignore[attr-defined]
    assert v2["version"] == 2 and v2["alignment"] == "SAME_DIMENSIONS"


def test_project_documents_upload_replace_and_scope(client: TestClient, db: Session) -> None:
    users, _w = _users(db)
    mgr, agent = users[Role.SALES_MANAGER], users[Role.SALES_AGENT]
    p = _project(client, mgr, "DOC1")
    up = lambda u, **extra: client.post(  # noqa: E731
        f"{API}/documents",
        data={"doc_type": "OTHER", **extra},
        files={"file": ("permit.pdf", PDF, "application/pdf")},
        headers=_h(u),
    )
    r = up(mgr, project_id=p["id"])
    assert r.status_code == 201, r.text
    v1 = r.json()
    assert v1["project_id"] == p["id"] and v1["version"] == 1
    r = up(mgr, replaces_id=v1["id"])
    assert r.status_code == 201 and r.json()["version"] == 2 and r.json()["project_id"] == p["id"]
    docs = client.get(f"{API}/documents", params={"project_id": p["id"]}, headers=_h(mgr)).json()
    assert [(d["version"], d["status"]) for d in docs] == [(2, "AVAILABLE"), (1, "SUPERSEDED")]
    # Agents may upload sales documents, not project documents.
    assert up(agent, project_id=p["id"]).status_code == 403
    hist = client.get(
        f"{API}/projects/{p['id']}/history", params={"entity_type": "documents"}, headers=_h(mgr)
    ).json()
    assert {e["action"] for e in hist} >= {"create", "update"}


def test_empty_form_fields_arrive_as_null_and_are_accepted(client: TestClient, db: Session) -> None:
    """The web form sends blank optional fields as null; that must never be a 500."""
    users, _w = _users(db)
    mgr = users[Role.SALES_MANAGER]
    h = _hierarchy(client, mgr, "NUL1")
    blank = {
        "entrance_code": None,
        "typology": None,
        "contract_area": None,
        "orientation": None,
        "currency": None,
        "pricing_method": None,
        "price_per_m2": None,
        "fixed_price": None,
        "notes": None,
    }
    r = _unit(client, mgr, h["floor"]["id"], unit_code="P-01", property_type="PARKING", **blank)
    assert r.status_code == 201, r.text
    assert r.json()["list_price"] is None
    r = client.patch(
        f"{API}/units/{r.json()['id']}",
        json={**UNIT, **blank, "version": r.json()["version"], "reason": None},
        headers=_h(mgr),
    )
    assert r.status_code == 200, r.text
    # A required field left blank is a translated 422, not a server error.
    r = _unit(client, mgr, h["floor"]["id"], unit_code="P-02", net_area=None)
    assert r.status_code == 422 and r.json()["code"] == "structure.invalid"


def test_per_m2_without_price_reports_only_the_missing_price(
    client: TestClient, db: Session
) -> None:
    """ "Per m²" chosen but no price: one clear error, not a bogus "invalid pricing method"."""
    users, _w = _users(db)
    mgr = users[Role.SALES_MANAGER]
    h = _hierarchy(client, mgr, "PPM1")
    r = _unit(client, mgr, h["floor"]["id"], unit_code="A-109", price_per_m2=None)
    assert r.status_code == 422
    assert [i["field"] for i in r.json()["issues"]] == ["price_per_m2"]
