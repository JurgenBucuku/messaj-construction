"""Project cover and gallery shared by the ERP and the public site."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit import AuditEvent
from app.models.catalog import ArchitecturalAsset, MediaAsset, MediaKind, Project
from app.models.identity import User
from app.seed import seed, seed_architecture

from .test_portal_requests import API, _h


def _user(db: Session, email: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    assert user is not None
    return user


def test_erp_cover_matches_public_and_can_be_changed(client: TestClient, db: Session) -> None:
    seed(db)
    seed_architecture(db)
    admin = _user(db, "admin@messaj.demo")
    manager = _user(db, "manager@messaj.demo")
    agent = _user(db, "agent@messaj.demo")

    erp = client.get(f"{API}/projects/covers", headers=_h(agent))
    assert erp.status_code == 200
    public = {p["code"]: p["cover_id"] for p in client.get(f"{API}/public/projects").json()}
    assert {p["code"]: p["cover_id"] for p in erp.json()} == public

    obr = next(p for p in erp.json() if p["code"] == "OBR")
    gallery = client.get(f"{API}/projects/{obr['project_id']}/gallery", headers=_h(agent)).json()
    assert len(gallery) >= 2, "seed must publish more than one gallery image"
    assert gallery[0]["id"] == obr["cover_id"] and gallery[0]["cover"]
    old_order = [g["id"] for g in gallery]
    new_cover = old_order[-1]

    # Agents can see the gallery but not change the cover.
    r = client.post(f"{API}/architecture/{new_cover}/cover", headers=_h(agent))
    assert r.status_code == 403

    r = client.post(f"{API}/architecture/{new_cover}/cover", headers=_h(manager))
    assert r.status_code == 200, r.text
    gallery = client.get(f"{API}/projects/{obr['project_id']}/gallery", headers=_h(admin)).json()
    # The new cover moves first; the others keep their relative order.
    assert [g["id"] for g in gallery] == [new_cover] + [i for i in old_order if i != new_cover]
    public_obr = next(p for p in client.get(f"{API}/public/projects").json() if p["code"] == "OBR")
    assert public_obr["cover_id"] == new_cover
    assert db.scalar(
        select(AuditEvent.id).where(
            AuditEvent.action == "asset_cover", AuditEvent.entity_id == new_cover
        )
    )

    # Only published gallery images can become the cover.
    plans = client.get(f"{API}/public/projects/obr/architecture").json()
    render = next(a for a in plans if a["kind"] == "RENDER")
    r = client.post(f"{API}/architecture/{render['id']}/cover", headers=_h(admin))
    assert r.status_code == 409


def test_facade_render_is_the_cover_until_a_gallery_exists(client: TestClient, db: Session) -> None:
    seed(db)
    seed_architecture(db)
    obr_id = db.scalar(select(Project.id).where(Project.code == "OBR"))
    rows = db.scalars(
        select(ArchitecturalAsset)
        .join(MediaAsset, MediaAsset.id == ArchitecturalAsset.id)
        .where(MediaAsset.project_id == obr_id, MediaAsset.kind == MediaKind.GALLERY)
    ).all()
    assert rows
    for row in rows:
        row.published = False
    db.commit()
    cover = next(p for p in client.get(f"{API}/public/projects").json() if p["code"] == "OBR")
    renders = {
        a["id"]
        for a in client.get(f"{API}/public/projects/obr/architecture").json()
        if a["kind"] == "RENDER"
    }
    assert cover["cover_id"] in renders
