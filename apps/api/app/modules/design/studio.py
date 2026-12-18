"""Architectural Studio: the Architect's workspace over the authoritative asset tables.

Read-only aggregates (dashboard, asset register, publication queue). Every write still goes
through app.modules.design.assets, so there is one implementation of upload, mapping and
review. Nothing here exposes prices, customers, contracts or accounting data.
"""

import uuid
from collections import Counter
from typing import Annotated, Any

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.core.errors import NotFound
from app.core.security import is_project_restricted, project_grants
from app.models.catalog import ArchitecturalAsset as Asset
from app.models.catalog import Building, Entrance, Floor, MediaAsset, MediaKind, Project, Unit
from app.models.identity import User
from app.modules.common import Db, user_names
from app.modules.design.assets import Viewer, asset_visibility, describe

router = APIRouter(prefix="/studio", tags=["architectural-studio"])

STATES = ("DRAFT", "PENDING_REVIEW", "REJECTED", "PUBLISHED", "SUPERSEDED", "ARCHIVED")


def _rows(db: Db, user: User, *filters: Any) -> list[dict[str, Any]]:
    q = (
        select(Asset, MediaAsset, Project, Building.code, Entrance.code, Floor.level, Unit.code)
        .join(MediaAsset, Asset.id == MediaAsset.id)
        .join(Building, Asset.building_id == Building.id)
        .join(Project, Building.project_id == Project.id)
        .outerjoin(Entrance, Asset.entrance_id == Entrance.id)
        .outerjoin(Floor, Asset.floor_id == Floor.id)
        .outerjoin(Unit, Asset.unit_id == Unit.id)
        .where(
            Project.company_id == user.company_id,
            MediaAsset.project_id == Project.id,
            *asset_visibility(user),
            *filters,
        )
        .order_by(Asset.updated_at.desc())
    )
    rows = db.execute(q.limit(500)).all()
    names = user_names(
        db,
        {a.submitted_by for a, *_ in rows} | {a.reviewed_by for a, *_ in rows} - {None},
    )
    return [
        describe(a, m)
        | {
            "content_type": m.content_type,
            "project_id": p.id,
            "project_code": p.code,
            "project_name": p.name,
            "building": b,
            "entrance": e,
            "floor": f,
            "unit": u,
            "submitted_by_name": names.get(a.submitted_by),
            "reviewed_by_name": names.get(a.reviewed_by),
        }
        for a, m, p, b, e, f, u in rows
    ]


@router.get("/assets")
def assets(
    db: Db,
    user: Viewer,
    project_id: uuid.UUID | None = None,
    kind: Annotated[list[MediaKind] | None, Query()] = None,
    status: Annotated[list[str] | None, Query()] = None,
) -> list[dict[str, Any]]:
    """Asset register across the company's projects (filters: project, kinds, states)."""
    filters: list[Any] = []
    if project_id:
        filters.append(Project.id == project_id)
    if kind:
        filters.append(MediaAsset.kind.in_(kind))
    if status:
        filters.append(Asset.review_status.in_([s for s in status if s in STATES]))
    return _rows(db, user, *filters)


@router.get("/assets/{asset_id}")
def asset(asset_id: uuid.UUID, db: Db, user: Viewer) -> dict[str, Any]:
    rows = _rows(db, user, Asset.id == asset_id)
    if not rows:
        raise NotFound("project.not_found")
    return rows[0]


def _coverage(db: Db, project: Project, live: list[tuple[Asset, MediaAsset]]) -> dict[str, Any]:
    floors = list(
        db.scalars(select(Floor.id).join(Building).where(Building.project_id == project.id))
    )
    units = list(
        db.scalars(select(Unit.id).join(Building).where(Building.project_id == project.id))
    )
    facade = {k for a, m in live if m.kind == MediaKind.RENDER for k in a.polygons}
    planned = {a.floor_id for a, m in live if m.kind == MediaKind.FLOOR_PLAN_SVG}
    mapped = {k for a, m in live if m.kind == MediaKind.FLOOR_PLAN_SVG for k in a.polygons}
    unit_plans = {a.unit_id for a, m in live if m.kind == MediaKind.UNIT_PLAN}
    return {
        "floors": len(floors),
        "floors_on_facade": len({str(f) for f in floors} & facade),
        "floors_with_plan": len(set(floors) & planned),
        "units": len(units),
        "units_mapped": len({str(u) for u in units} & mapped),
        "units_with_plan": len(set(units) & unit_plans),
    }


@router.get("/summary")
def summary(db: Db, user: Viewer) -> dict[str, Any]:
    """Dashboard: workflow counts, publication queue and per-project mapping coverage."""
    rows = db.execute(
        select(Asset, MediaAsset, Project)
        .join(MediaAsset, Asset.id == MediaAsset.id)
        .join(Building, Asset.building_id == Building.id)
        .join(Project, Building.project_id == Project.id)
        .where(
            Project.company_id == user.company_id,
            MediaAsset.project_id == Project.id,
            *asset_visibility(user),
        )
    ).all()
    states = Counter(a.review_status for a, _m, _p in rows)
    project_query = select(Project).where(Project.company_id == user.company_id)
    if is_project_restricted(user):
        # Coverage compares against the whole project, so it requires a project grant.
        project_query = project_query.where(Project.id.in_(project_grants(user)))
    projects = list(db.scalars(project_query.order_by(Project.code)))
    per_project = []
    for p in projects:
        mine = [(a, m) for a, m, pp in rows if pp.id == p.id]
        per_project.append(
            {
                "id": p.id,
                "code": p.code,
                "name": p.name,
                "assets": len(mine),
                "pending": sum(a.review_status == "PENDING_REVIEW" for a, _ in mine),
                "drafts": sum(a.review_status in ("DRAFT", "REJECTED") for a, _ in mine),
                "coverage": _coverage(db, p, [(a, m) for a, m in mine if a.published]),
            }
        )
    return {
        "states": {s: states.get(s, 0) for s in STATES},
        "cad_sources": sum(m.kind == MediaKind.CAD for _a, m, _p in rows),
        "realignment": sum(
            a.alignment in ("SAME_DIMENSIONS", "REALIGNMENT_REQUIRED", "INHERITED")
            and a.review_status in ("DRAFT", "REJECTED")
            for a, _m, _p in rows
        ),
        "mine": sum(a.submitted_by == user.id for a, _m, _p in rows),
        "projects": per_project,
        "pending": _rows(db, user, Asset.review_status == "PENDING_REVIEW")[:10],
    }
