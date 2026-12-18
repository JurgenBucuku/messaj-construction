"""P04 architectural validation, publication and version-specific access."""

import json
import re
import zlib
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.rbac import Role
from app.models.catalog import Project, Unit, UnitStatus
from app.models.identity import ProjectGrant, User
from app.modules.design import covers
from app.modules.design.geometry import interior_overlap, ring_problem

from .factories import make_world
from .test_onboarding import _asset
from .test_portal_requests import API, _h

SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
    b'<rect width="100" height="100"/></svg>'
)
PDF = b"%PDF-1.4\n% technical original\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
LEFT = [(0.0, 0.0), (0.5, 0.0), (0.5, 0.5), (0.0, 0.5)]
RIGHT = [(0.5, 0.0), (1.0, 0.0), (1.0, 0.5), (0.5, 0.5)]


def test_polygon_topology_distinguishes_shared_boundaries_and_overlap() -> None:
    assert ring_problem(LEFT) is None
    assert not interior_overlap(LEFT, RIGHT)
    assert not interior_overlap(LEFT, list(reversed(RIGHT)))
    inside = [(0.1, 0.1), (0.2, 0.1), (0.2, 0.2), (0.1, 0.2)]
    assert interior_overlap(LEFT, inside)
    assert interior_overlap(LEFT, list(reversed(LEFT)))
    crossing = [(0.1, 0.1), (0.8, 0.8), (0.1, 0.8), (0.8, 0.1)]
    assert ring_problem(crossing) == "self_intersection"
    assert ring_problem([(0, 0), (1, 0), (1, 0)]) == "duplicate_vertex"


@pytest.mark.db
def test_configuration_reconciles_and_creates_reviewable_drafts(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    architect, manager, agent = (
        world["users"][role] for role in (Role.ARCHITECT, Role.SALES_MANAGER, Role.SALES_AGENT)
    )  # type: ignore[index]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    project = world["project"]
    draft = _asset(
        client,
        architect,
        unit.building_id,
        "FLOOR_PLAN_SVG",
        "plan.svg",
        SVG,
        floor_id=str(unit.floor_id),
    ).json()
    aid = f"{API}/architecture/{draft['id']}"
    assert (
        client.put(
            aid, headers=_h(architect), json={"revision": 1, "polygons": {str(unit.id): LEFT}}
        ).status_code
        == 200
    )
    assert client.post(f"{aid}/submit", headers=_h(architect)).status_code == 200
    assert client.post(f"{aid}/approve", headers=_h(manager)).status_code == 200
    url = f"{API}/architecture-configuration/{project.id}"  # type: ignore[attr-defined]
    assert client.get(url, headers=_h(agent)).status_code == 403
    assert (
        client.get(url.replace(str(project.id), str(uuid4())), headers=_h(architect)).status_code
        == 404
    )  # type: ignore[attr-defined]
    download = client.get(url, headers=_h(architect))
    exported = download.json()
    assert exported["schema_version"] == 1
    view = exported["views"][0]
    assert view["asset_id"] == draft["id"] and view["navigation"] == "unit"
    assert next(iter(view["regions"].values()))["entity_code"] == unit.code
    assert "storage_key" not in download.text and "http" not in download.text

    def preview(data: dict):
        return client.post(
            f"{url}/preview",
            headers=_h(architect),
            files={"file": ("architecture.json", json.dumps(data), "application/json")},
        )

    assert preview({**exported, "schema_version": 2}).status_code == 422
    duplicate = preview({**exported, "views": [view, view]}).json()
    assert duplicate["issues"] == [{"view": 2, "problem": "duplicate_view"}]
    invalid = client.post(
        f"{url}/{duplicate['batch_id']}/apply",
        headers=_h(architect),
        json={"sha256": duplicate["sha256"]},
    )
    assert invalid.status_code == 409
    batch = preview(exported).json()
    assert not batch["issues"] and batch["views"] == 1
    assert client.get(f"{API}/imports/{batch['batch_id']}", headers=_h(manager)).status_code == 404
    apply = f"{url}/{batch['batch_id']}/apply"
    assert client.post(
        apply, headers=_h(manager), json={"sha256": batch["sha256"]}
    ).status_code in (403, 404)
    confirm = client.post(apply, headers=_h(architect), json={"sha256": batch["sha256"]})
    assert confirm.status_code == 200
    result = confirm.json()
    assert not result["replayed"]
    register = client.get(
        url.replace("architecture-configuration", "architecture"), headers=_h(architect)
    )
    states = {a["id"]: a["review_status"] for a in register.json()}
    assert states[result["drafts"][0]] == "DRAFT" and states[draft["id"]] == "PUBLISHED"
    replay = client.post(apply, headers=_h(architect), json={"sha256": batch["sha256"]}).json()
    assert replay == {"drafts": result["drafts"], "replayed": True}


@pytest.mark.db
def test_public_apartment_presentation_is_localized_and_never_quotes_private_fields(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    unit: Unit = world["unit"]  # type: ignore[assignment]
    architect, manager = (world["users"][role] for role in (Role.ARCHITECT, Role.SALES_MANAGER))  # type: ignore[index]
    draft = _asset(
        client,
        architect,
        unit.building_id,
        "UNIT_PLAN",
        "apartment.svg",
        SVG,
        floor_id=str(unit.floor_id),
        unit_id=str(unit.id),
    ).json()
    aid = f"{API}/architecture/{draft['id']}"
    assert client.post(f"{aid}/submit", headers=_h(architect)).status_code == 200
    assert client.post(f"{aid}/approve", headers=_h(manager)).status_code == 200
    url = f"{API}/public/units/{unit.id}/presentation.pdf"
    for lang, label in (("en", b"Marketing presentation"), ("sq", b"Prezantim tregtar")):
        response = client.get(url, headers={"Accept-Language": lang})
        assert response.status_code == 200
        assert response.headers["content-language"] == lang
        assert response.headers["cache-control"] == "no-store"
        assert response.content.startswith(b"%PDF-")
        contents = zlib.decompress(
            re.search(rb"stream\n(.*?)\nendstream", response.content, re.S)[1]
        )  # type: ignore[index]
        assert label in contents and unit.code.encode() in contents
        assert b"price" not in contents.lower() and b"customer" not in contents.lower()
    unit.status = UnitStatus.BLOCKED
    db.commit()
    assert client.get(url).status_code == 404


@pytest.mark.db
def test_construction_access_requires_engineer_decision_and_named_release(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    architect, manager, engineer, site, admin = (
        world["users"][role]
        for role in (
            Role.ARCHITECT,
            Role.SALES_MANAGER,
            Role.ENGINEER,
            Role.SITE_ARCHITECT,
            Role.ADMIN,
        )
    )  # type: ignore[index]
    project: Project = world["project"]  # type: ignore[assignment]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    site_peer = User(
        company_id=project.company_id,
        full_name="Other Site Architect",
        email="peer@t.test",
        role=Role.SITE_ARCHITECT,
        password_hash=site.password_hash,
    )
    db.add(site_peer)
    db.flush()
    db.add_all(
        ProjectGrant(user_id=user.id, project_id=project.id) for user in (engineer, site, site_peer)
    )
    db.commit()
    first_id = first_file = ""
    for version in (1, 2):
        raw = PDF.replace(b"technical original", f"construction version {version}".encode())
        draft = _asset(
            client,
            architect,
            unit.building_id,
            "ATTACHMENT",
            "construction.pdf",
            raw,
            document_purpose="CONSTRUCTION",
            view_key="site-east",
        ).json()
        aid = f"{API}/architecture/{draft['id']}"
        assert client.post(f"{aid}/submit", headers=_h(architect)).status_code == 422
        submission = client.post(
            f"{aid}/submit", headers=_h(architect), json={"technical_reviewer_id": str(engineer.id)}
        )
        assert submission.status_code == 200
        revision = submission.json()["revision"]
        attempt = {"revision": revision, "approved": True, "comment": "Synthetic technical check"}
        assert client.post(f"{aid}/approve", headers=_h(manager)).status_code == 409
        assert (
            client.post(f"{aid}/technical-decision", headers=_h(admin), json=attempt).status_code
            == 403
        )
        if version == 2:
            assert client.get(first_file, headers=_h(site)).status_code == 200
            assert (
                client.post(
                    f"{aid}/technical-decision",
                    headers=_h(engineer),
                    json={**attempt, "revision": revision - 1},
                ).status_code
                == 409
            )
        assert (
            client.post(f"{aid}/technical-decision", headers=_h(engineer), json=attempt).status_code
            == 200
        )
        assert client.post(f"{aid}/approve", headers=_h(manager)).status_code == 200
        assert client.get(f"{aid}/file", headers=_h(site)).status_code == 404
        issue = client.post(
            f"{aid}/construction-release",
            headers=_h(manager),
            json={"recipient_id": str(site.id), "note": "Fictional construction issue"},
        )
        assert issue.status_code == 201
        release = issue.json()
        assert release["technical_revision"] == revision
        assert client.get(f"{aid}/file", headers=_h(site)).content == raw
        assert client.get(f"{aid}/file", headers=_h(site_peer)).status_code == 404
        assert client.get(f"{API}/public/architecture/{draft['id']}/file").status_code == 404
        ack = f"{API}/architecture-construction/{release['id']}/acknowledge"
        assert client.post(ack, headers=_h(site_peer)).status_code == 404
        receipt = client.post(ack, headers=_h(site)).json()
        assert receipt["acknowledged_at"]
        assert (
            client.post(ack, headers=_h(site)).json()["acknowledged_at"]
            == receipt["acknowledged_at"]
        )
        if version == 1:
            first_id = release["id"]
            first_file = f"{aid}/file"
        else:
            history = client.get(
                f"{API}/architecture-construction/{project.id}", headers=_h(site)
            ).json()
            first = next(item for item in history if item["id"] == first_id)
            assert first["superseded_by_id"] == release["id"] and not first["active"]
            assert client.get(first_file, headers=_h(site)).status_code == 404
    db.query(ProjectGrant).filter_by(project_id=project.id, user_id=site.id).delete()
    db.commit()
    assert client.get(f"{aid}/file", headers=_h(site)).status_code == 404


@pytest.mark.db
def test_design_revision_requires_fresh_decisions_and_restoration_creates_draft(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    architect, manager, engineer = (
        world["users"][role] for role in (Role.ARCHITECT, Role.SALES_MANAGER, Role.ENGINEER)
    )  # type: ignore[index]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    project: Project = world["project"]  # type: ignore[assignment]
    db.add(ProjectGrant(user_id=engineer.id, project_id=project.id))
    db.commit()

    def plan(name: str, raw: bytes) -> str:
        response = _asset(
            client,
            architect,
            unit.building_id,
            "UNIT_PLAN",
            name,
            raw,
            floor_id=str(unit.floor_id),
            unit_id=str(unit.id),
        )
        assert response.status_code == 201
        return response.json()["id"]

    old = plan("plan-v1.svg", SVG)
    assert client.post(f"{API}/architecture/{old}/submit", headers=_h(architect)).status_code == 200
    assert client.post(f"{API}/architecture/{old}/approve", headers=_h(manager)).status_code == 200
    change = client.post(
        f"{API}/design-requests",
        headers=_h(manager),
        json={
            "unit_id": str(unit.id),
            "title": "Pilot revision",
            "description": "Fictional request",
        },
    )
    assert change.status_code == 201
    link = f"{API}/design-requests/{change.json()['id']}/architecture"
    proposed = plan("plan-v2.svg", SVG.replace(b"<rect", b'<rect fill="red"'))
    assert (
        client.put(
            link,
            headers=_h(architect),
            json={"original_asset_id": old, "proposed_asset_id": str(uuid4())},
        ).status_code
        == 422
    )
    assert (
        client.put(
            link,
            headers=_h(architect),
            json={"original_asset_id": old, "proposed_asset_id": proposed},
        ).status_code
        == 200
    )
    path = f"{API}/architecture/{proposed}"
    assert client.post(f"{path}/submit", headers=_h(architect)).status_code == 422
    reviewer = {"technical_reviewer_id": str(engineer.id)}
    prior = client.post(f"{path}/submit", headers=_h(architect), json=reviewer).json()["revision"]
    assert (
        client.post(
            f"{path}/technical-decision",
            headers=_h(engineer),
            json={"revision": prior, "approved": False, "comment": "Revise the drawing"},
        ).status_code
        == 200
    )
    second = client.post(f"{path}/submit", headers=_h(architect), json=reviewer).json()["revision"]
    assert second > prior
    assert client.post(f"{path}/approve", headers=_h(manager)).status_code == 409
    assert client.get(f"{API}/public/architecture/{old}/file").status_code == 200
    assert (
        client.post(
            f"{path}/technical-decision",
            headers=_h(engineer),
            json={"revision": second, "approved": True, "comment": "Approved revision"},
        ).status_code
        == 200
    )
    assert client.post(f"{path}/approve", headers=_h(manager)).status_code == 200
    assert client.get(link, headers=_h(architect)).json()["approved_asset_id"] == proposed
    assert client.get(f"{API}/public/architecture/{old}/file").status_code == 404
    restore = client.post(
        f"{API}/architecture/{old}/restore",
        headers=_h(manager),
        json={"reason": "Compare historical geometry"},
    )
    assert restore.status_code == 201 and restore.json()["review_status"] == "DRAFT"
    assert restore.json()["version"] == 3 and restore.json()["approved_technical_revision"] is None
    retry = client.post(
        f"{API}/architecture/{old}/restore",
        headers=_h(manager),
        json={"reason": "Compare historical geometry"},
    )
    assert retry.status_code == 201 and retry.json()["id"] == restore.json()["id"]
    assert client.get(f"{API}/public/architecture/{restore.json()['id']}/file").status_code == 404
    assert client.get(f"{API}/public/architecture/{proposed}/file").status_code == 200


@pytest.mark.db
def test_svg_import_and_perspectives_preserve_multiple_regions(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    architect, manager = (world["users"][role] for role in (Role.ARCHITECT, Role.SALES_MANAGER))  # type: ignore[index]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    project = world["project"]
    raw = (
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="10 20 100 100">'
        b'<g transform="translate(10 20)"><polygon id="floor-1" points="0,0 40,0 40,40 0,40"/>'
        b'<path id="annex" d="M 60 0 H 100 V 40 H 60 Z"/>'
        b'<path id="missing" d="M 1 2 C 4 5 6 7 8 9 Z"/>'
        b'<polygon id="duplicate" points="0,0 10,0 10,10"/>'
        b'<polygon id="duplicate" points="0,0 10,0 10,10"/></g></svg>'
    )
    ids = []
    for view in ("north", "south"):
        uploaded = _asset(
            client, architect, unit.building_id, "RENDER", "facade.svg", raw, view_key=view
        )
        assert uploaded.status_code == 201 and uploaded.json()["version"] == 1
        asset_id = uploaded.json()["id"]
        asset = f"{API}/architecture/{asset_id}"
        preview = client.get(f"{asset}/svg-import", headers=_h(architect)).json()["proposals"]
        assert [p["status"] for p in preview] == [
            "matched",
            "unmatched",
            "unsupported_geometry",
            "duplicate_id",
            "duplicate_id",
        ]
        assert preview[0]["target_id"] == str(unit.floor_id)
        assert preview[0]["points"][2] == [0.4, 0.4]
        regions = {
            str(uuid4()): {"target_id": str(unit.floor_id), "points": p["points"]}
            for p in preview[:2]
        }
        next(iter(regions.values()))["tooltip_mode"] = "CODE_ONLY"
        saved = client.put(asset, headers=_h(architect), json={"revision": 1, "regions": regions})
        assert saved.status_code == 200 and len(saved.json()["regions"]) == 2
        assert client.post(f"{asset}/submit", headers=_h(architect)).status_code == 200
        assert client.post(f"{asset}/approve", headers=_h(manager)).status_code == 200
        ids.append(asset_id)

    active = client.get(f"{API}/public/projects/{project.code}/architecture").json()  # type: ignore[attr-defined]
    assert {a["id"] for a in active} == set(ids)
    assert {a["view_key"] for a in active} == {"north", "south"}
    for drawing in active:
        assert len(drawing["regions"]) == 2
        assert {r["target_id"] for r in drawing["regions"].values()} == {"1"}
        assert any(r.get("tooltip_mode") == "CODE_ONLY" for r in drawing["regions"].values())


@pytest.mark.db
def test_dusk_and_night_renders_are_pictures_beside_the_day_facade(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    architect, manager = (world["users"][role] for role in (Role.ARCHITECT, Role.SALES_MANAGER))  # type: ignore[index]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    project = world["project"]
    day = _asset(client, architect, unit.building_id, "RENDER", "day.svg", SVG).json()
    regions = {str(uuid4()): {"target_id": str(unit.floor_id), "points": LEFT}}
    url = f"{API}/architecture/{day['id']}"
    assert (
        client.put(url, headers=_h(architect), json={"revision": 1, "regions": regions}).status_code
        == 200
    )
    # Only facade renders have a lighting variant.
    refused = _asset(
        client,
        architect,
        unit.building_id,
        "FLOOR_PLAN_SVG",
        "plan.svg",
        SVG,
        floor_id=str(unit.floor_id),
        lighting="NIGHT",
    )
    assert refused.status_code == 422
    assert (
        _asset(
            client, architect, unit.building_id, "RENDER", "x.svg", SVG, lighting="NOON"
        ).status_code
        == 422
    )
    ids = {"DAY": day["id"]}
    for lighting in ("DUSK", "NIGHT"):
        variant = _asset(
            client, architect, unit.building_id, "RENDER", f"{lighting}.svg", SVG, lighting=lighting
        )
        # Its own lineage: not a new version of the day picture.
        assert variant.status_code == 201 and variant.json()["version"] == 1
        ids[lighting] = variant.json()["id"]
        asset = f"{API}/architecture/{ids[lighting]}"
        # A picture only: no floor zones of its own, and nothing is missing without them.
        assert client.get(f"{asset}/coverage", headers=_h(manager)).json()["ready"] is True
        zoned = client.put(asset, headers=_h(architect), json={"revision": 1, "regions": regions})
        assert zoned.status_code == 422
    for asset_id in ids.values():
        asset = f"{API}/architecture/{asset_id}"
        assert client.post(f"{asset}/submit", headers=_h(architect)).status_code == 200
        assert client.post(f"{asset}/approve", headers=_h(manager)).status_code == 200
    public = client.get(f"{API}/public/projects/{project.code}/architecture").json()  # type: ignore[attr-defined]
    by_lighting = {a["lighting"]: a for a in public}
    assert {k: v["id"] for k, v in by_lighting.items()} == ids
    assert len(by_lighting["DAY"]["regions"]) == 1
    assert not by_lighting["NIGHT"]["regions"]


@pytest.mark.db
def test_gallery_picture_is_named_for_the_street_view(client: TestClient, db: Session) -> None:
    world = make_world(db)
    architect, manager = (world["users"][role] for role in (Role.ARCHITECT, Role.SALES_MANAGER))  # type: ignore[index]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    project = world["project"]
    photo = _asset(
        client, architect, unit.building_id, "GALLERY", "walk.svg", SVG, view_key="street-1"
    ).json()
    url = f"{API}/architecture/{photo['id']}"
    assert client.post(f"{url}/submit", headers=_h(architect)).status_code == 200
    approved = client.post(f"{url}/approve", headers=_h(manager))
    assert approved.status_code == 200
    live = approved.json()
    words = {
        "title": {"sq": " Promenada ", "en": "Promenade"},
        "caption": {"sq": "Rruga me palma", "en": "Palm walk"},
    }
    # Both languages are needed.
    half = {"revision": live["revision"], "title": {"sq": "Promenada"}}
    assert client.patch(f"{url}/caption", headers=_h(manager), json=half).status_code == 422
    # Named while published, with no new version.
    done = client.patch(
        f"{url}/caption", headers=_h(manager), json={"revision": live["revision"], **words}
    )
    assert done.status_code == 200, done.text
    assert done.json()["title"] == {"sq": "Promenada", "en": "Promenade"}
    assert done.json()["version"] == live["version"]
    # A stale revision is refused.
    stale = {"revision": live["revision"], **words}
    assert client.patch(f"{url}/caption", headers=_h(manager), json=stale).status_code == 409
    public = client.get(f"{API}/public/projects/{project.code}/architecture").json()  # type: ignore[attr-defined]
    street = next(a for a in public if a["view_key"] == "street-1")
    assert street["title"]["en"] == "Promenade"
    assert street["caption"] == {"sq": "Rruga me palma", "en": "Palm walk"}
    # The same camera at night: published beside it, never in the gallery or as the cover.
    night = _asset(
        client,
        architect,
        unit.building_id,
        "GALLERY",
        "walk-night.svg",
        SVG,
        view_key="street-1",
        lighting="NIGHT",
    ).json()
    night_url = f"{API}/architecture/{night['id']}"
    assert client.post(f"{night_url}/submit", headers=_h(architect)).status_code == 200
    assert client.post(f"{night_url}/approve", headers=_h(manager)).status_code == 200
    public = client.get(f"{API}/public/projects/{project.code}/architecture").json()  # type: ignore[attr-defined]
    lights = sorted(a["lighting"] for a in public if a["view_key"] == "street-1")
    assert lights == ["DAY", "NIGHT"]
    gallery = [g["id"] for g in covers.project_gallery(db, project.id)]  # type: ignore[attr-defined]
    assert UUID(photo["id"]) in gallery and UUID(night["id"]) not in gallery
    assert client.post(f"{night_url}/cover", headers=_h(manager)).status_code == 409
    # Only gallery pictures have one.
    render = _asset(client, architect, unit.building_id, "RENDER", "f.svg", SVG).json()
    body = {"revision": 1, **words}
    assert (
        client.patch(
            f"{API}/architecture/{render['id']}/caption", headers=_h(manager), json=body
        ).status_code
        == 422
    )


@pytest.mark.db
def test_facade_style_is_saved_validated_and_published(client: TestClient, db: Session) -> None:
    world = make_world(db)
    architect, manager = (world["users"][role] for role in (Role.ARCHITECT, Role.SALES_MANAGER))  # type: ignore[index]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    project = world["project"]
    facade = _asset(client, architect, unit.building_id, "RENDER", "facade.svg", SVG).json()
    asset = f"{API}/architecture/{facade['id']}"
    regions = {str(uuid4()): {"target_id": str(unit.floor_id), "points": LEFT}}
    style = {"color": "#f59e0b", "effect": "GLOW"}
    for bad in (
        {"color": "red", "effect": "GLOW"},
        {"color": "#f59e0b", "effect": "RAINBOW"},
        {"color": "#f59e0b", "effect": "GLOW", "opacity": 1},
    ):
        rejected = client.put(
            asset, headers=_h(architect), json={"revision": 1, "regions": regions, "style": bad}
        )
        assert rejected.status_code == 422
    saved = client.put(
        asset, headers=_h(architect), json={"revision": 1, "regions": regions, "style": style}
    )
    assert saved.status_code == 200 and saved.json()["style"] == style
    # Saving again without a style keeps the chosen look.
    again = client.put(asset, headers=_h(architect), json={"revision": 2, "regions": regions})
    assert again.status_code == 200 and again.json()["style"] == style
    assert client.post(f"{asset}/submit", headers=_h(architect)).status_code == 200
    assert client.post(f"{asset}/approve", headers=_h(manager)).status_code == 200
    (public,) = client.get(f"{API}/public/projects/{project.code}/architecture").json()  # type: ignore[attr-defined]
    assert public["style"] == style

    # A live facade keeps its geometry, but its look can still be changed (not by sales agents).
    live = client.get(f"{API}/architecture/{project.id}", headers=_h(manager)).json()  # type: ignore[attr-defined]
    revision = next(item["revision"] for item in live if item["id"] == facade["id"])
    restyled = {"color": "#3b82f6", "effect": "OUTLINE"}
    agent = world["users"][Role.SALES_AGENT]  # type: ignore[index]
    assert (
        client.patch(
            f"{asset}/style", headers=_h(agent), json={"revision": revision, "style": restyled}
        ).status_code
        == 403
    )
    stale = client.patch(
        f"{asset}/style", headers=_h(architect), json={"revision": revision - 1, "style": restyled}
    )
    assert stale.status_code == 409
    changed = client.patch(
        f"{asset}/style", headers=_h(architect), json={"revision": revision, "style": restyled}
    )
    assert changed.status_code == 200 and changed.json()["style"] == restyled
    (public,) = client.get(f"{API}/public/projects/{project.code}/architecture").json()  # type: ignore[attr-defined]
    assert public["style"] == restyled and len(public["regions"]) == 1

    plan = _asset(
        client,
        architect,
        unit.building_id,
        "FLOOR_PLAN_SVG",
        "plan.svg",
        SVG,
        floor_id=str(unit.floor_id),
    ).json()
    refused = client.put(
        f"{API}/architecture/{plan['id']}",
        headers=_h(architect),
        json={"revision": 1, "polygons": {}, "style": style},
    )
    assert refused.status_code == 422


@pytest.mark.db
def test_published_drawing_can_be_edited_without_uploading_again(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    architect, manager = (world["users"][role] for role in (Role.ARCHITECT, Role.SALES_MANAGER))  # type: ignore[index]
    agent = world["users"][Role.SALES_AGENT]  # type: ignore[index]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    facade = _asset(client, architect, unit.building_id, "RENDER", "facade.svg", SVG).json()
    asset = f"{API}/architecture/{facade['id']}"
    regions = {str(uuid4()): {"target_id": str(unit.floor_id), "points": LEFT}}
    style = {"color": "#f59e0b", "effect": "GLOW"}
    assert (
        client.put(
            asset, headers=_h(architect), json={"revision": 1, "regions": regions, "style": style}
        ).status_code
        == 200
    )
    # A drawing that is still a draft is edited directly.
    assert (
        client.post(
            f"{API}/architecture-configuration/{facade['id']}/edit-copy", headers=_h(architect)
        ).status_code
        == 409
    )
    assert client.post(f"{asset}/submit", headers=_h(architect)).status_code == 200
    assert client.post(f"{asset}/approve", headers=_h(manager)).status_code == 200

    url = f"{API}/architecture-configuration/{facade['id']}/edit-copy"
    assert client.post(url, headers=_h(agent)).status_code == 403
    made = client.post(url, headers=_h(architect))
    assert made.status_code == 201 and made.json()["reused"] is False
    again = client.post(url, headers=_h(architect))
    assert again.status_code == 201 and again.json() == {**made.json(), "reused": True}

    project = world["project"]
    items = client.get(f"{API}/architecture/{project.id}", headers=_h(architect)).json()  # type: ignore[attr-defined]
    draft = next(item for item in items if item["id"] == str(made.json()["id"]))
    assert draft["published"] is False and draft["review_status"] == "DRAFT"
    assert draft["version"] == 2 and draft["alignment"] == "INHERITED"
    assert draft["regions"] == items[[i["id"] for i in items].index(facade["id"])]["regions"]
    assert draft["style"] == style
    # The live version is untouched and still the public one.
    (public,) = client.get(f"{API}/public/projects/{project.code}/architecture").json()  # type: ignore[attr-defined]
    assert public["id"] == facade["id"]
    # The copy has its own file, so it can be fetched and edited.
    assert (
        client.get(
            f"{API}/architecture/{made.json()['id']}/file", headers=_h(architect)
        ).status_code
        == 200
    )
    moved = {str(uuid4()): {"target_id": str(unit.floor_id), "points": LEFT}}
    saved = client.put(
        f"{API}/architecture/{made.json()['id']}",
        headers=_h(architect),
        json={"revision": draft["revision"], "regions": moved},
    )
    assert saved.status_code == 200


@pytest.mark.db
def test_coverage_self_approval_and_versioned_pdf_authorization(
    client: TestClient, db: Session
) -> None:
    world = make_world(db)
    admin, manager, agent = (
        world["users"][role] for role in (Role.ADMIN, Role.SALES_MANAGER, Role.SALES_AGENT)
    )  # type: ignore[index]
    unit: Unit = world["unit"]  # type: ignore[assignment]
    other = Unit(
        building_id=unit.building_id,
        floor_id=unit.floor_id,
        code="P04-02",
        net_area=40,
        gross_area=45,
    )
    db.add(other)
    db.commit()
    upload = _asset(
        client,
        admin,
        unit.building_id,
        "FLOOR_PLAN_SVG",
        "p04.svg",
        SVG,
        floor_id=str(unit.floor_id),
    )
    asset = f"{API}/architecture/{upload.json()['id']}"
    public = asset.replace("/architecture/", "/public/architecture/")
    auth = _h(admin)
    reviewer = _h(manager)

    response = client.put(
        asset,
        headers=auth,
        json={"revision": 1, "polygons": {str(unit.id): LEFT, str(other.id): LEFT}},
    )
    assert (
        response.status_code == 422
        and response.json()["details"]["issues"][0]["problem"] == "overlap"
    )
    assert (
        client.put(
            asset, headers=auth, json={"revision": 1, "polygons": {str(unit.id): LEFT}}
        ).status_code
        == 200
    )
    assert client.post(f"{asset}/submit", headers=auth).status_code == 200
    assert client.post(f"{asset}/approve", headers=auth).status_code == 403
    assert client.post(f"{asset}/approve", headers=reviewer).json()["details"]["missing"] == [
        str(other.id)
    ]
    assert (
        client.post(
            f"{asset}/approve",
            headers=reviewer,
            json={"exclusions": {str(other.id): "Separate pilot package"}},
        ).status_code
        == 200
    )

    def approve_pdf(purpose: str, linked: bool) -> str:
        context = (
            {"document_for_id": upload.json()["id"]} if linked else {"floor_id": str(unit.floor_id)}
        )
        result = _asset(
            client,
            admin,
            unit.building_id,
            "ATTACHMENT",
            "annex.pdf",
            PDF,
            document_purpose=purpose,
            **context,
        )
        attachment = f"{API}/architecture/{result.json()['id']}"
        assert client.post(f"{attachment}/submit", headers=auth).status_code == 200
        assert client.post(f"{attachment}/approve", headers=reviewer).status_code == 200
        return attachment

    technical = approve_pdf("TECHNICAL", False)
    assert client.get(f"{technical}/file", headers=auth).content == PDF
    assert client.get(f"{technical}/file", headers=_h(agent)).status_code == 404
    derived = client.get(f"{public}/pdf")
    assert derived.status_code == 200 and derived.content != PDF
    public_pdf = approve_pdf("PUBLIC", True)
    assert (
        client.get(
            f"{public_pdf.replace('/architecture/', '/public/architecture/')}/file"
        ).status_code
        == 404
    )
    assert client.get(f"{public}/pdf").content == PDF
    assert (
        client.post(
            f"{public_pdf}/archive", headers=reviewer, json={"note": "Withdraw PDF"}
        ).status_code
        == 200
    )
    assert client.get(f"{public}/pdf").content == derived.content
    assert (
        client.post(
            f"{asset}/archive", headers=reviewer, json={"note": "Withdraw drawing"}
        ).status_code
        == 200
    )
    withdrawn = client.get(f"{public}/pdf")
    assert withdrawn.status_code == 404 and withdrawn.headers["cache-control"] == "no-store"
