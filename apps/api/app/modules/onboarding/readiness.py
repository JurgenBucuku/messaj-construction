# ruff: noqa: E501
"""Project readiness: what has been imported, uploaded, mapped and published, and what is
still missing. A project is only "ready" when every required item is published/ready."""

from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalog import (
    ArchitecturalAsset,
    Building,
    Entrance,
    Floor,
    MediaAsset,
    MediaKind,
    Project,
    Unit,
)
from app.models.onboarding import ContractTemplate, ImportBatch, TemplateStatus

ORDER = [
    "MISSING",
    "REJECTED",
    "UPLOADED",
    "PROCESSING",
    "VALIDATED",
    "MAPPED",
    "READY",
    "PUBLISHED",
]
REQUIRED_TEMPLATES = ("PROMISE", "FINAL")


def _asset_status(assets: list[tuple[ArchitecturalAsset, MediaAsset]], needs_mapping: bool) -> str:
    """Status of the newest version; polygon coverage is reported separately (done/total)."""
    if not assets:
        return "MISSING"
    if any(a.published for a, _m in assets):
        return "PUBLISHED"
    latest = assets[0][0]
    if latest.review_status == "REJECTED":
        return "REJECTED"
    if latest.processing_status != "READY":
        return "PROCESSING"
    if needs_mapping and not latest.polygons:
        return "UPLOADED"
    if latest.review_status == "PENDING_REVIEW":
        return "READY"
    return "MAPPED" if needs_mapping else "VALIDATED"


def compute(db: Session, project: Project) -> dict[str, Any]:
    buildings = list(
        db.scalars(
            select(Building).where(Building.project_id == project.id).order_by(Building.code)
        )
    )
    bids = [b.id for b in buildings]
    floors = (
        list(db.scalars(select(Floor).where(Floor.building_id.in_(bids)).order_by(Floor.level)))
        if bids
        else []
    )
    units = list(db.scalars(select(Unit).where(Unit.building_id.in_(bids)))) if bids else []
    entrances = (
        db.scalar(select(func.count()).select_from(Entrance).where(Entrance.building_id.in_(bids)))
        if bids
        else 0
    )
    rows = list(
        db.execute(
            select(ArchitecturalAsset, MediaAsset)
            .join(MediaAsset, MediaAsset.id == ArchitecturalAsset.id)
            .where(MediaAsset.project_id == project.id)
            .order_by(ArchitecturalAsset.version.desc(), ArchitecturalAsset.created_at.desc())
        )
    )
    by_kind: dict[MediaKind, list[tuple[ArchitecturalAsset, MediaAsset]]] = {}
    for a, m in rows:
        by_kind.setdefault(m.kind, []).append((a, m))
    units_by_floor: dict[Any, set[str]] = {}
    for u in units:
        units_by_floor.setdefault(u.floor_id, set()).add(str(u.id))

    items: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []

    def item(
        key: str,
        status: str,
        done: int | None = None,
        total: int | None = None,
        required: bool = True,
        **params: Any,
    ) -> None:
        entry = {
            "key": key,
            "status": status,
            "done": done,
            "total": total,
            "required": required,
            "params": params,
        }
        items.append(entry)
        if required and status not in ("PUBLISHED", "READY", "VALIDATED"):
            missing.append(entry)

    info_fields = {
        "name_sq": bool(project.name.get("sq")),
        "name_en": bool(project.name.get("en")),
        "city": bool(project.city),
        "address": bool(project.address),
        "coordinates": project.latitude is not None and project.longitude is not None,
        "description_sq": bool((project.description or {}).get("sq")),
        "description_en": bool((project.description or {}).get("en")),
    }
    done_info = sum(info_fields.values())
    item(
        "project_info",
        "VALIDATED" if done_info == len(info_fields) else "MISSING",
        done_info,
        len(info_fields),
        missing_fields=[k for k, v in info_fields.items() if not v],
    )
    item(
        "buildings",
        "VALIDATED" if buildings else "MISSING",
        len(buildings),
        None,
        entrances=entrances,
    )
    item("floors", "VALIDATED" if floors else "MISSING", len(floors), None)
    item("units", "VALIDATED" if units else "MISSING", len(units), None)
    complete = sum(1 for u in units if u.net_area and u.gross_area and u.contract_area)
    item(
        "unit_areas",
        "VALIDATED"
        if units and complete == len(units)
        else ("MISSING" if not units else "UPLOADED"),
        complete,
        len(units),
        required=False,
    )

    for b in buildings:
        facades = [(a, m) for a, m in by_kind.get(MediaKind.RENDER, []) if a.building_id == b.id]
        expected = {str(f.id) for f in floors if f.building_id == b.id and f.level >= 0}
        status = _asset_status(facades, True)
        covered = len(expected & set(facades[0][0].polygons)) if facades else 0
        published_cov = next(
            (len(expected & set(a.polygons)) for a, _m in facades if a.published), None
        )
        item(
            "facade",
            status,
            published_cov if published_cov is not None else covered,
            len(expected),
            building=b.code,
        )

    plans = by_kind.get(MediaKind.FLOOR_PLAN_SVG, [])
    floor_status: Counter[str] = Counter()
    mapped_floors = 0
    floors_with_units = [f for f in floors if units_by_floor.get(f.id)]
    for f in floors_with_units:
        fa = [(a, m) for a, m in plans if a.floor_id == f.id]
        floor_status[_asset_status(fa, True)] += 1
        best = next((a for a, _m in fa if a.published), fa[0][0] if fa else None)
        if best is not None and units_by_floor[f.id] <= set(best.polygons):
            mapped_floors += 1
    total_f = len(floors_with_units)
    agg = (
        "PUBLISHED"
        if total_f and floor_status["PUBLISHED"] == total_f
        else ("MISSING" if floor_status["MISSING"] == total_f else "UPLOADED")
    )
    item("floor_plans", agg, floor_status["PUBLISHED"], total_f, by_status=dict(floor_status))
    item(
        "floor_polygons",
        "PUBLISHED"
        if total_f and mapped_floors == total_f
        else ("MISSING" if not mapped_floors else "MAPPED"),
        mapped_floors,
        total_f,
    )

    unit_plans = {
        str(a.unit_id)
        for a, _m in by_kind.get(MediaKind.UNIT_PLAN, [])
        if a.unit_id and a.published
    }
    item(
        "unit_plans",
        "PUBLISHED"
        if units and len(unit_plans) >= len(units)
        else ("MISSING" if not unit_plans else "UPLOADED"),
        len(unit_plans),
        len(units),
        required=False,
    )
    gallery = [a for a, _m in by_kind.get(MediaKind.GALLERY, [])]
    item(
        "gallery",
        "PUBLISHED"
        if any(a.published for a in gallery)
        else ("UPLOADED" if gallery else "MISSING"),
        sum(a.published for a in gallery),
        len(gallery),
    )
    sources = len(by_kind.get(MediaKind.CAD, [])) + len(
        [1 for a, m in by_kind.get(MediaKind.ATTACHMENT, []) if m.content_type == "application/pdf"]
    )
    item("source_documents", "VALIDATED" if sources else "MISSING", sources, None, required=False)

    active = set(
        db.scalars(
            select(ContractTemplate.contract_type).where(
                ContractTemplate.company_id == project.company_id,
                ContractTemplate.status == TemplateStatus.ACTIVE,
            )
        )
    )
    have = [t for t in REQUIRED_TEMPLATES if t in active]
    item(
        "contract_templates",
        "READY" if len(have) == len(REQUIRED_TEMPLATES) else "MISSING",
        len(have),
        len(REQUIRED_TEMPLATES),
        types=sorted(active),
    )

    last = db.scalar(
        select(ImportBatch)
        .where(ImportBatch.project_id == project.id)
        .order_by(ImportBatch.created_at.desc())
        .limit(1)
    )
    errors = int((last.summary or {}).get("errors", 0)) if last else 0
    item(
        "validation_errors",
        "VALIDATED" if not errors else "REJECTED",
        errors,
        None,
        required=bool(errors),
    )
    drafts = sum(1 for a, _m in rows if not a.published and a.review_status not in ("SUPERSEDED",))
    published = sum(1 for a, _m in rows if a.published)
    item(
        "publication",
        "PUBLISHED" if project.is_published else "READY",
        published,
        published + drafts,
        required=False,
        drafts=drafts,
        published=published,
        project_published=project.is_published,
    )
    return {
        "project_id": str(project.id),
        "ready": not missing,
        "items": items,
        "missing": [m["key"] for m in missing],
    }
