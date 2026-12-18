"""Public-site content management (CMS) and sharing documents with the Customer Portal."""

from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import storage
from app.core.rbac import Role
from app.models.catalog import Project
from app.models.documents import Document, DocumentStatus, DocumentType
from app.models.sales import Contract, PaymentMethod
from app.modules.sales import service as sales

from .factories import make_world
from .test_portal_requests import API, _customer, _h

pytestmark = pytest.mark.db


def test_project_public_content_is_managed_by_authorized_roles(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    users = world["users"]
    project: Project = world["project"]  # type: ignore[assignment]
    url = f"{API}/projects/{project.id}/public"
    body = {
        "slug": "oborri-residence",
        "is_featured": True,
        "description_sq": "Përshkrim publik",
        "description_en": "Public description",
        "amenities_sq": ["Parkim", " "],
        "amenities_en": ["Parking"],
        "video_url": "https://example.com/v.mp4",
    }
    # Only roles with public:manage (manager, admin) edit the website.
    for role in (Role.SALES_AGENT, Role.FINANCE, Role.ARCHITECT, Role.VIEWER):
        assert client.patch(url, json=body, headers=_h(users[role])).status_code == 403  # type: ignore[index]
    r = client.patch(url, json=body, headers=_h(users[Role.SALES_MANAGER]))  # type: ignore[index]
    assert r.status_code == 200, r.text
    assert r.json()["slug"] == "oborri-residence" and r.json()["is_featured"] is True
    assert r.json()["amenities"] == {"sq": ["Parkim"], "en": ["Parking"]}

    pub = client.get(f"{API}/public/projects/oborri-residence")
    assert pub.status_code == 200
    assert pub.json()["description"]["en"] == "Public description"

    # Validation: bad slug, non-https video.
    for bad in ({"slug": "Not A Slug"}, {"video_url": "http://insecure.example"}):
        assert client.patch(url, json=bad, headers=_h(users[Role.ADMIN])).status_code == 422  # type: ignore[index]

    # Unpublishing removes the project from the public site immediately.
    r = client.patch(url, json={"is_published": False}, headers=_h(users[Role.ADMIN]))  # type: ignore[index]
    assert r.status_code == 200 and r.json()["description"]["sq"] == "Përshkrim publik"
    assert client.get(f"{API}/public/projects/oborri-residence").status_code == 404
    assert all(p["code"] != project.code for p in client.get(f"{API}/public/projects").json())


def test_slug_must_be_unique(client: TestClient, db: Session) -> None:
    world = make_world(db)
    admin = world["users"][Role.ADMIN]  # type: ignore[index]
    project: Project = world["project"]  # type: ignore[assignment]
    other = Project(company_id=project.company_id, code="OTH", name={"sq": "Tjetër"}, slug="taken")
    db.add(other)
    db.commit()
    r = client.patch(
        f"{API}/projects/{project.id}/public", json={"slug": "taken"}, headers=_h(admin)
    )
    assert r.status_code == 409


def _doc(db: Session, name: str, **owner: object) -> Document:
    key = f"test/{name}"
    storage.put_object(key, b"%PDF-1.4 demo", "application/pdf")
    d = Document(
        doc_type=DocumentType.OTHER,
        status=DocumentStatus.AVAILABLE,
        original_filename=name,
        mime_type="application/pdf",
        size_bytes=13,
        sha256="0" * 64,
        storage_key=key,
        **owner,
    )
    db.add(d)
    db.commit()
    return d


def test_documents_reach_the_portal_only_when_explicitly_shared(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    users = world["users"]
    manager, agent = users[Role.SALES_MANAGER], users[Role.SALES_AGENT]  # type: ignore[index]
    cust, h = _customer(client, db, "owner@example.com")
    plan = sales.PlanSpec(
        down_payment=Decimal("30000"),
        installments=2,
        first_due=date(2027, 1, 31),
        interval_months=1,
        method=PaymentMethod.BANK,
    )
    sale = sales.create_sale(
        db,
        unit_id=world["unit"].id,  # type: ignore[attr-defined]
        customer_id=cust.customer_id,
        final_price=Decimal("100000"),
        plan=plan,
        agent_id=None,
    )
    contract = Contract(sale_id=sale.id, number="T-0001", template_code="promise_sq")
    db.add(contract)
    db.commit()
    via_contract = _doc(db, "contract.pdf", contract_id=contract.id)
    stranger = _doc(db, "other-customer.pdf", customer_id=world["customers"][0].id)  # type: ignore[index]
    no_owner = _doc(db, "loose.pdf", unit_id=world["unit"].id)  # type: ignore[attr-defined]

    def portal_titles() -> list[str]:
        return [
            d["title"] for d in client.get(f"{API}/portal/overview", headers=h).json()["documents"]
        ]

    # Private by default; agents cannot share.
    assert portal_titles() == []
    share = f"{API}/documents/{via_contract.id}/share"
    assert client.post(share, json={"customer_visible": True}, headers=_h(agent)).status_code == 403
    r = client.post(share, json={"customer_visible": True}, headers=_h(manager))
    assert r.status_code == 200 and r.json()["customer_visible"] is True
    assert portal_titles() == ["contract.pdf"]
    dl = client.get(f"{API}/portal/documents/{via_contract.id}/download", headers=h)
    assert dl.status_code == 200 and dl.content.startswith(b"%PDF")

    # Sharing another customer's document never exposes it to this customer.
    client.post(
        f"{API}/documents/{stranger.id}/share", json={"customer_visible": True}, headers=_h(manager)
    )
    assert portal_titles() == ["contract.pdf"]
    assert (
        client.get(f"{API}/portal/documents/{stranger.id}/download", headers=h).status_code == 404
    )

    # A document without a customer owner cannot be shared at all.
    r = client.post(
        f"{API}/documents/{no_owner.id}/share", json={"customer_visible": True}, headers=_h(manager)
    )
    assert r.status_code == 409

    # Unsharing hides it again; both actions are in the access history.
    client.post(share, json={"customer_visible": False}, headers=_h(manager))
    assert portal_titles() == []
    assert (
        client.get(f"{API}/portal/documents/{via_contract.id}/download", headers=h).status_code
        == 404
    )
    log = client.get(f"{API}/documents/{via_contract.id}/access", headers=_h(manager)).json()
    assert {"share", "unshare", "download"} <= {e["action"] for e in log}
