from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.rbac import Role
from app.models import Building, Company, Floor, Project, Unit
from app.models.catalog import UnitStatus
from app.models.documents import DocumentType
from app.models.sales import Installment, PaymentMethod
from app.modules.documents.router import store_document
from app.modules.sales.service import PlanSpec, create_sale, record_payment

from .factories import make_world, staff_headers
from .test_portal_requests import _customer
from .test_studio import _facade

pytestmark = pytest.mark.db
API = "/api/v1"


def _additional_project(db: Session, company: Company, code: str) -> tuple[Project, Unit]:
    project = Project(company_id=company.id, code=code, name={"en": code, "sq": code})
    db.add(project)
    db.flush()
    building = Building(project_id=project.id, code="B1", name={"en": "Building 1"})
    db.add(building)
    db.flush()
    floor = Floor(building_id=building.id, level=1)
    db.add(floor)
    db.flush()
    unit = Unit(
        building_id=building.id,
        floor_id=floor.id,
        code="A-1.01",
        net_area=Decimal("61"),
        gross_area=Decimal("75"),
        list_price=Decimal("97000"),
    )
    db.add(unit)
    db.commit()
    return project, unit


def _auth(world: dict[str, Any], role: Role) -> dict[str, str]:
    return staff_headers(world["users"][role])


def test_project_grants_precede_filters_and_detail_lookup(client: TestClient, db: Session) -> None:
    world: dict[str, Any] = make_world(db)
    p1, unit1 = world["project"], world["unit"]
    p2, unit2 = _additional_project(db, world["company"], "TST2")
    p3, _ = _additional_project(db, world["company"], "TST3")
    admin = _auth(world, Role.ADMIN)
    agent = _auth(world, Role.SALES_AGENT)
    architect = _auth(world, Role.ARCHITECT)
    finance = _auth(world, Role.FINANCE)
    for role in (Role.SALES_AGENT, Role.FINANCE):
        user = world["users"][role]
        r = client.put(
            f"{API}/users/{user.id}/projects",
            headers=admin,
            json={"restricted": True, "project_ids": [str(p1.id)]},
        )
        assert r.status_code == 200, r.text
    assert {r["id"] for r in client.get(f"{API}/projects", headers=admin).json()} == {
        str(p1.id),
        str(p2.id),
        str(p3.id),
    }
    assert len(client.get(f"{API}/projects", headers=architect).json()) == 3
    assert [r["id"] for r in client.get(f"{API}/projects", headers=agent).json()] == [str(p1.id)]
    assert client.get(f"{API}/units/{unit2.id}", headers=agent).status_code == 404
    assert client.get(f"{API}/units?project_id={p2.id}", headers=agent).json() == []
    assert client.get(f"{API}/units/{unit1.id}", headers=architect).json()["list_price"] is None
    assert client.get(f"{API}/units/{unit1.id}", headers=agent).json()["list_price"] is None
    assert client.get(f"{API}/reports/export/units.csv", headers=agent).status_code == 403
    assert (
        client.get(f"{API}/reports/dashboard?project_id={p2.id}", headers=finance).status_code
        == 404
    )
    dash = client.get(f"{API}/reports/dashboard", headers=finance).json()
    assert dash["units_total"] == 1
    assert [p["project_id"] for p in dash["projects"]] == [str(p1.id)]


def test_unit_floor_must_belong_to_same_building(db: Session) -> None:
    world: dict[str, Any] = make_world(db)
    _, other = _additional_project(db, world["company"], "TST2")
    own: Unit = world["unit"]
    own.floor_id = other.floor_id
    with pytest.raises(IntegrityError, match="fk_units_floor_building"):
        db.flush()
    db.rollback()


def test_portal_request_project_and_idempotency(client: TestClient, db: Session) -> None:
    world: dict[str, Any] = make_world(db)
    other, _ = _additional_project(db, world["company"], "TST2")
    _, headers = _customer(client, db, "replay@example.com")
    unit: Unit = world["unit"]
    project: Project = world["project"]
    body = {"kind": "RESERVATION", "unit_id": str(unit.id), "project_id": str(other.id)}
    path = f"{API}/portal/requests"
    assert client.post(path, headers=headers, json=body).status_code == 404
    body["project_id"] = str(project.id)
    headers["Idempotency-Key"] = "test-reservation-retry"
    created = client.post(path, headers=headers, json=body)
    assert created.status_code == 201, created.text
    assert db.get(Unit, unit.id).status == UnitStatus.AVAILABLE
    replay = client.post(path, headers=headers, json=body)
    assert replay.status_code == 201
    assert created.json()["id"] == replay.json()["id"]
    assert client.post(path, headers=headers, json=body | {"message": "changed"}).status_code == 409


def test_project_finance_and_statement_exports(client: TestClient, db: Session) -> None:
    world: dict[str, Any] = make_world(db)
    p1, u1 = world["project"], world["unit"]
    p2, u2 = _additional_project(db, world["company"], "PRIVATE2")
    c = world["customers"][0]
    today = date.today()
    plan = PlanSpec(Decimal(0), 2, today, 1, PaymentMethod.BANK)
    for unit, value, amount in ((u1, "120000", "4321"), (u2, "97000", "9876")):
        sale = create_sale(
            db,
            unit_id=unit.id,
            customer_id=c.id,
            agent_id=None,
            final_price=Decimal(value),
            plan=plan,
        )
        record_payment(
            db,
            sale_id=sale.id,
            amount=Decimal(amount),
            method=PaymentMethod.BANK,
            received_on=today,
            bank_reference=amount,
            idempotency_key=f"payment-{amount}",
            recorded_by=None,
        )
    finance = _auth(world, Role.FINANCE)
    path = f"{API}/customers/{c.id}/statement"
    total = client.get(path, headers=finance).json()
    scoped = client.get(f"{path}?project_id={p2.id}", headers=finance).json()
    assert Decimal(str(total["totals"]["collected_bank"])) == Decimal("14197")
    assert Decimal(str(scoped["totals"]["collected_bank"])) == Decimal("9876")
    assert [p["project_code"] for p in scoped["properties"]] == ["PRIVATE2"]

    finance_id = world["users"][Role.FINANCE].id
    r = client.put(
        f"{API}/users/{finance_id}/projects",
        headers=_auth(world, Role.ADMIN),
        json={"restricted": True, "project_ids": [str(p1.id)]},
    )
    assert r.status_code == 200
    path = f"{API}/reports/center/actual_collections"
    visible = client.get(path, headers=finance)
    assert visible.status_code == 200, visible.text
    assert visible.json()["count"] == 1
    assert "4321" in visible.text and "9876" not in visible.text and "PRIVATE2" not in visible.text
    for extension in ("csv", "xlsx", "pdf"):
        export = client.get(f"{path}/export.{extension}", headers=finance)
        assert export.status_code == 200, export.text
        if extension == "csv":
            assert "4321" in export.text and "9876" not in export.text
        forbidden = client.get(
            f"{path}/export.{extension}", headers=finance, params={"project_id": str(p2.id)}
        )
        assert forbidden.status_code == 404


def test_master_customer_rejects_normalized_duplicate_id(client: TestClient, db: Session) -> None:
    world: dict[str, Any] = make_world(db)
    admin = _auth(world, Role.ADMIN)
    body = {"first_name": "Fictional", "last_name": "Customer", "id_number": "DEMO-502"}
    path = f"{API}/customers"
    created = client.post(path, headers=admin, json=body)
    assert created.status_code == 201, created.text
    retry = client.post(path, headers=admin, json=body | {"id_number": " demo-502 "})
    assert retry.status_code == 409, retry.text


def _grant(client: TestClient, world: dict[str, Any], role: Role, **grants: list[str]) -> None:
    response = client.put(
        f"{API}/users/{world['users'][role].id}/projects",
        headers=_auth(world, Role.ADMIN),
        json={"restricted": True, **grants},
    )
    assert response.status_code == 200, response.text


def test_unit_grant_does_not_expand_to_siblings_and_revocation_is_immediate(
    client: TestClient,
    db: Session,
) -> None:
    world: dict[str, Any] = make_world(db)
    own: Unit = world["unit"]
    sibling = Unit(
        building_id=own.building_id,
        floor_id=own.floor_id,
        code="SIBLING",
        net_area=Decimal("60"),
        gross_area=Decimal("75"),
    )
    customer = world["customers"][0]
    customer.owner_id = world["users"][Role.SALES_AGENT].id
    db.add(sibling)
    db.commit()
    agent = _auth(world, Role.SALES_AGENT)
    _grant(client, world, Role.SALES_AGENT, unit_ids=[str(own.id)])
    projects = client.get(f"{API}/projects", headers=agent).json()
    assert [p["code"] for p in projects] == ["TST"]
    assert [x["id"] for x in client.get(f"{API}/units", headers=agent).json()] == [str(own.id)]
    assert client.get(f"{API}/units/{sibling.id}", headers=agent).status_code == 404
    plan = client.get(f"{API}/floors/{own.floor_id}/plan-details", headers=agent).json()
    assert [x["id"] for x in plan] == [str(own.id)]
    assert (
        client.get(f"{API}/projects/{projects[0]['id']}/inventory", headers=agent).status_code
        == 403
    )
    request = {"unit_id": str(sibling.id), "customer_id": str(customer.id), "days": 7}
    assert client.post(f"{API}/reservations", headers=agent, json=request).status_code == 404
    request["unit_id"] = str(own.id)
    reserved = client.post(f"{API}/reservations", headers=agent, json=request)
    assert reserved.status_code == 201, reserved.text
    assert client.get(f"{API}/units/{own.id}", headers=agent).json()["status"] == "RESERVED"
    assert client.get(f"{API}/public/units/{own.id}").json()["status"] == "INQUIRY"
    _grant(client, world, Role.SALES_AGENT)
    assert client.get(f"{API}/units/{own.id}", headers=agent).status_code == 404
    assert (
        client.get(f"{API}/reservations/{reserved.json()['id']}", headers=agent).status_code == 404
    )
    assert client.get(f"{API}/projects", headers=agent).json() == []


def test_technical_grants_filter_assets_and_hide_drafts_from_site(
    client: TestClient,
    db: Session,
) -> None:
    world: dict[str, Any] = make_world(db)
    p2, unit2 = _additional_project(db, world["company"], "TST2")
    own: Unit = world["unit"]
    arch = world["users"][Role.ARCHITECT]
    a1 = _facade(client, arch, own)
    a2 = _facade(client, arch, unit2)
    assert len(client.get(f"{API}/studio/assets", headers=_auth(world, Role.ARCHITECT)).json()) == 2
    engineer, site = (_auth(world, r) for r in (Role.ENGINEER, Role.SITE_ARCHITECT))
    assert client.get(f"{API}/studio/assets", headers=engineer).json() == []
    for role in (Role.ENGINEER, Role.SITE_ARCHITECT):
        _grant(client, world, role, project_ids=[str(p2.id)])
    assert [a["id"] for a in client.get(f"{API}/studio/assets", headers=engineer).json()] == [
        a2["id"]
    ]
    assert client.get(f"{API}/architecture/{a1['id']}/file", headers=engineer).status_code == 404
    assert client.get(f"{API}/architecture/{a2['id']}/file", headers=engineer).status_code == 200
    assert client.get(f"{API}/architecture/{a2['id']}/file", headers=site).status_code == 404
    assert client.get(f"{API}/studio/assets", headers=site).json() == []
    assert client.get(f"{API}/units/{unit2.id}", headers=engineer).json()["list_price"] is None
    assert client.get(f"{API}/reports/dashboard", headers=engineer).status_code == 403
    assert client.get(f"{API}/documents", headers=site).status_code == 403
    assert client.get(f"{API}/sales", headers=_auth(world, Role.ARCHITECT)).status_code == 403


def test_receipt_scope_and_installment_integrity(client: TestClient, db: Session) -> None:
    world: dict[str, Any] = make_world(db)
    own: Unit = world["unit"]
    p2, other = _additional_project(db, world["company"], "TST2")
    customer = world["customers"][0]
    today = date.today()
    plan = PlanSpec(Decimal(0), 2, today, 1, PaymentMethod.BANK)
    sales = [
        create_sale(
            db,
            unit_id=unit.id,
            customer_id=customer.id,
            agent_id=None,
            final_price=unit.list_price,
            plan=plan,
        )
        for unit in (own, other)
    ]
    wrong = db.scalar(select(Installment).where(Installment.sale_id == sales[1].id).limit(1))
    assert wrong is not None
    case = {
        "amount": "250",
        "sale_id": str(sales[0].id),
        "method": "BANK",
        "bank_reference": "test",
        "received_on": today.isoformat(),
        "idempotency_key": "payment-test-2026",
    }
    auth = _auth(world, Role.FINANCE)
    _grant(client, world, Role.FINANCE, unit_ids=[str(own.id)])
    path = f"{API}/receipts"
    assert (
        client.post(path, headers=auth, json=case | {"sale_id": str(sales[1].id)}).status_code
        == 404
    )
    assert (
        client.post(path, headers=auth, json=case | {"installment_id": str(wrong.id)}).status_code
        == 404
    )
    receipt = client.post(path, headers=auth, json=case)
    assert receipt.status_code == 201, receipt.text
    repeat = client.post(path, headers=auth, json=case)
    assert repeat.json()["id"] == receipt.json()["id"]
    assert client.post(path, headers=auth, json=case | {"amount": "251"}).status_code == 409
    from uuid import UUID

    from app.models.sales import Receipt

    row = db.get(Receipt, UUID(receipt.json()["id"]))
    assert row is not None
    row.installment_id = wrong.id
    with pytest.raises(IntegrityError, match="fk_receipts_installment_sale"):
        db.flush()
    db.rollback()
    assert (
        client.get(f"{API}/reports/dashboard?project_id={p2.id}", headers=auth).status_code == 404
    )
    dashboard = client.get(f"{API}/reports/dashboard", headers=auth).json()
    assert dashboard["units_total"] == 1
    assert Decimal(dashboard["bank_collected_this_month"]) == Decimal("250")


def test_scoped_document_and_master_customer_relationships(client: TestClient, db: Session) -> None:
    world: dict[str, Any] = make_world(db)
    own: Unit = world["unit"]
    _, other = _additional_project(db, world["company"], "TST2")
    customer = world["customers"][0]
    agent = world["users"][Role.SALES_AGENT]
    plan = PlanSpec(Decimal(0), 2, date.today(), 1, PaymentMethod.BANK)
    sales = [
        create_sale(
            db,
            unit_id=unit.id,
            customer_id=customer.id,
            agent_id=agent.id,
            final_price=unit.list_price,
            plan=plan,
        )
        for unit in (own, other)
    ]
    pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    other_doc = store_document(
        db,
        data=pdf,
        filename="private.pdf",
        doc_type=DocumentType.OTHER,
        uploaded_by=agent.id,
        sale_id=sales[1].id,
    )
    db.commit()
    _grant(client, world, Role.SALES_AGENT, unit_ids=[str(own.id)])
    auth = _auth(world, Role.SALES_AGENT)
    customer_path = f"{API}/customers/{customer.id}"
    body = client.get(customer_path, headers=auth).json()
    assert {d["unit_id"] for d in body["deals"]} == {str(own.id)}
    statement = client.get(f"{customer_path}/statement", headers=auth).json()
    assert {p["unit_id"] for p in statement["properties"]} == {str(own.id)}
    assert client.get(f"{API}/documents/{other_doc.id}/content", headers=auth).status_code == 404
    data = {
        "unit_id": str(own.id),
        "sale_id": str(sales[1].id),
        "doc_type": "OWNERSHIP_CERTIFICATE",
    }
    files = {"file": ("ownership.pdf", pdf, "application/pdf")}
    assert client.post(f"{API}/documents", headers=auth, data=data, files=files).status_code == 409
    data["sale_id"] = str(sales[0].id)
    uploaded = client.post(f"{API}/documents", headers=auth, data=data, files=files)
    assert uploaded.status_code == 201, uploaded.text
    content = client.get(f"{API}/documents/{uploaded.json()['id']}/content", headers=auth)
    assert content.status_code == 200 and content.content == pdf
