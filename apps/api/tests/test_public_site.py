"""Public website: CMS settings, statistics, SVG sanitizing and staging architecture seed."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import staging_art as art
from app.core.errors import DomainError
from app.core.rbac import Role
from app.models.catalog import ArchitecturalAsset, Floor, Project, Unit
from app.modules.design.assets import inspect_file
from app.seed import seed, seed_architecture

from .factories import make_world
from .test_portal_requests import API, _h

pytestmark = pytest.mark.db


def test_project_seo_and_contact_live_in_public_meta(client: TestClient, db: Session) -> None:
    world = make_world(db)
    project: Project = world["project"]  # type: ignore[assignment]
    manager = world["users"][Role.SALES_MANAGER]  # type: ignore[index]
    body = {
        "slug": "meta-test",
        "amenities_en": ["Parking"],
        "seo_title_en": "Meta title",
        "seo_description_sq": "Përshkrim SEO",
        "public_contact": "+355 69 000 0000",
    }
    r = client.patch(f"{API}/projects/{project.id}/public", json=body, headers=_h(manager))
    assert r.status_code == 200, r.text
    assert r.json()["amenities"] == {"en": ["Parking"]}  # metadata no longer mixed in
    pub = client.get(f"{API}/public/projects/meta-test").json()
    assert pub["public_meta"] == {
        "seo_title_en": "Meta title",
        "seo_description_sq": "Përshkrim SEO",
        "public_contact": "+355 69 000 0000",
    }
    # Clearing a field removes it.
    client.patch(
        f"{API}/projects/{project.id}/public", json={"public_contact": ""}, headers=_h(manager)
    )
    assert (
        "public_contact" not in client.get(f"{API}/public/projects/meta-test").json()["public_meta"]
    )


def _copy(**over: Any) -> dict[str, Any]:
    lang = {"title": "Jetë mes gjelbërimit", "phone": "+355 4 000 000", "years_experience": 12}
    return {"sq": lang | over, "en": lang | {"title": "Living with green"} | over}


def test_homepage_cms_draft_preview_publish(client: TestClient, db: Session) -> None:
    users = make_world(db)["users"]
    url = f"{API}/website/draft"
    for role in (Role.SALES_AGENT, Role.FINANCE, Role.ARCHITECT, Role.VIEWER):
        assert client.post(url, json=_copy(), headers=_h(users[role])).status_code == 403  # type: ignore[index]
    manager = _h(users[Role.SALES_MANAGER])  # type: ignore[index]
    # Draft only: the public site does not change yet.
    assert client.post(url, json=_copy(), headers=manager).status_code == 200
    assert client.get(f"{API}/public/website").json() == {}
    assert client.get(url, headers=manager).json()["en"]["title"] == "Living with green"
    # Publish.
    assert client.post(url + "?publish=true", json=_copy(), headers=manager).status_code == 200
    published = client.get(f"{API}/public/website").json()
    assert published["sq"]["title"] == "Jetë mes gjelbërimit"
    assert published["en"]["years_experience"] == 12
    # Validation: social links must be https, e-mail must be an address.
    for bad in ({"facebook_url": "http://x.example"}, {"email": "not-an-email"}):
        assert client.post(url, json=_copy(**bad), headers=manager).status_code == 422


def test_public_stats_contain_only_project_aggregates(client: TestClient, db: Session) -> None:
    world = make_world(db)
    project: Project = world["project"]  # type: ignore[assignment]
    stats = client.get(f"{API}/public/stats").json()
    assert stats["active_projects"] == 1 and stats["completed_projects"] == 0
    assert all(
        stats[name] is None
        for name in ("units", "available", "residential_units", "development_area")
    )
    # The legacy toggle cannot enable inventory aggregates.
    project.public_show_availability = False
    db.commit()
    stats = client.get(f"{API}/public/stats").json()
    assert stats["units"] is None and stats["available"] is None
    project.is_published = False
    db.commit()
    assert client.get(f"{API}/public/stats").json()["active_projects"] == 0


SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'


@pytest.mark.parametrize(
    "svg",
    [
        SVG + b"<script>alert(1)</script></svg>",
        SVG + b'<rect onload="x()" width="1"/></svg>',
        SVG + b'<rect fill="url(#a)"/></svg>',
        b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:x="http://www.w3.org/1999/xlink" '
        b'viewBox="0 0 10 10"><image x:href="https://evil.example/a.png"/></svg>',
        b'<!DOCTYPE svg [<!ENTITY a "b">]>'
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>',
    ],
)
def test_unsafe_svg_is_rejected(svg: bytes) -> None:
    with pytest.raises(DomainError):
        inspect_file(svg)


def test_labelled_svg_is_accepted() -> None:
    data, mime, w, h = inspect_file(
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50">'
        b'<text x="5" y="20" font-size="12" text-anchor="start">A-1.01</text></svg>'
    )
    assert mime == "image/svg+xml" and (w, h) == (100, 50) and b"A-1.01" in data


def test_facade_polygons_follow_the_drawn_floors() -> None:
    svg, polys, w, h = art.facade([-1, 0, 1, 2, 3], art.palette("GPK"))
    assert set(polys) == {0, 1, 2, 3}  # basements are not on a facade
    inspect_file(svg)  # the generated drawing passes the upload sanitizer
    tops = []
    for pts in polys.values():
        assert len(pts) == 6 and all(0 <= x <= 1 and 0 <= y <= 1 for x, y in pts)
        tops.append(min(y for _x, y in pts))
    # Higher floors sit higher on the image, bands do not overlap.
    assert tops == sorted(tops, reverse=True)


def test_floor_plan_has_one_closed_polygon_per_unit() -> None:
    units = [
        art.UnitSpec(f"u{i}", f"{e}-2.0{n}", "2+1", "APARTMENT", e)
        for i, (e, n) in enumerate((e, n) for e in "AB" for n in range(1, 5))
    ]
    svg, polys, _w, _h = art.floor_plan(units, art.palette("OBR"), "Floor 2")
    inspect_file(svg)
    assert set(polys) == {u.key for u in units}
    boxes = [(p[0][0], p[0][1], p[2][0], p[2][1]) for p in polys.values()]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            overlap_x = min(a[2], b[2]) - max(a[0], b[0])
            overlap_y = min(a[3], b[3]) - max(a[1], b[1])
            assert overlap_x <= 1e-6 or overlap_y <= 1e-6
    for u in units:
        assert u.code.encode() in svg


def test_staging_architecture_seed_is_published_illustrative_and_idempotent(
    client: TestClient, db: Session
) -> None:
    seed(db)
    seed_architecture(db)
    total = db.scalar(select(func.count()).select_from(ArchitecturalAsset))
    assert (
        total
        and db.scalar(select(func.count()).where(ArchitecturalAsset.illustrative.is_(False))) == 0
    )
    seed_architecture(db)  # second run adds nothing
    assert db.scalar(select(func.count()).select_from(ArchitecturalAsset)) == total

    projects = client.get(f"{API}/public/projects").json()
    assert {p["code"] for p in projects} == {"OBR", "GPK", "CTG"}
    assert all(p["cover_id"] and p["cover_illustrative"] for p in projects)
    covers = {p["cover_id"] for p in projects}
    assert len(covers) == 3  # project-specific galleries

    assets = client.get(f"{API}/public/projects/obr/architecture").json()
    kinds = {a["kind"] for a in assets}
    assert {"GALLERY", "RENDER", "FLOOR_PLAN_SVG", "UNIT_PLAN"} <= kinds
    assert all(a["illustrative"] for a in assets)
    facade = next(a for a in assets if a["kind"] == "RENDER" and a["building"] == "B1")
    obr_detail = client.get(f"{API}/public/projects/obr").json()
    b1_levels = next(b["floors"] for b in obr_detail["buildings"] if b["code"] == "B1")
    assert set(map(int, facade["polygons"])) == {lv for lv in b1_levels if lv >= 0}
    plan = next(a for a in assets if a["kind"] == "FLOOR_PLAN_SVG" and a["floor"] == 3)
    floor_units = client.get(f"{API}/public/projects/obr/floors/3?building=B1").json()
    assert set(plan["polygons"]) == {u["id"] for u in floor_units}
    # Every unit of that floor has its own plan, and the file is served.
    unit_plans = {a["unit_id"]: a for a in assets if a["kind"] == "UNIT_PLAN"}
    assert {u["id"] for u in floor_units} <= set(unit_plans)
    one = floor_units[0]
    r = client.get(f"{API}/public/architecture/{unit_plans[one['id']]['id']}/file")
    assert r.status_code == 200 and r.headers["content-type"] == "image/svg+xml"
    assert one["code"].encode() in r.content and b"STAGING ILLUSTRATION" in r.content
    # Unit plans are distinct per unit (never one generic plan for all).
    other = floor_units[1]
    r2 = client.get(f"{API}/public/architecture/{unit_plans[other['id']]['id']}/file")
    assert r2.content != r.content

    # Unpublishing the project hides all its architecture immediately.
    obr = db.scalar(select(Project).where(Project.code == "OBR"))
    assert obr is not None
    obr.is_published = False
    db.commit()
    assert client.get(f"{API}/public/projects/obr/architecture").status_code == 404
    assert client.get(f"{API}/public/architecture/{facade['id']}/file").status_code == 404
    # Facade polygons were keyed by real floor ids before being mapped to levels.
    stored = db.get(ArchitecturalAsset, facade["id"])
    assert stored is not None
    floor_ids = set(
        map(str, db.scalars(select(Floor.id).where(Floor.building_id == stored.building_id)))
    )
    assert set(stored.polygons) <= floor_ids
    assert db.scalar(select(func.count()).select_from(Unit)) > 0
