"""One floor from its sales album: drop the floor plan and the album pages, link, draw, publish.

The floor is chosen first, so no manifest is needed: each album page names its own apartment
("PLANIMETRIA E AP. 30 … KATI +3") and that number is a unit of the chosen floor (or the file
name is the unit code, "Q2-K3A30.pdf"). A file that names no apartment is the floor plan.
Pages become unit plans (full page with photos), the key plan of a page draws the floor plan's
polygons, and everything stays a draft until "Publish", which keeps the usual coverage checks.
"""

import io
import re
import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Form, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.config import get_settings
from app.core.errors import DomainError, NotFound
from app.models.catalog import ArchitecturalAsset as Asset
from app.models.catalog import Building, Floor, MediaAsset, MediaKind, Unit
from app.models.identity import User
from app.modules.common import Db
from app.modules.design import album, assets

router = APIRouter(tags=["architectural-assets"])

GONE = ("ARCHIVED", "SUPERSEDED")
VIEW = r"^[a-z0-9][a-z0-9-]{0,47}$"  # as assets.ViewKey: "default", "niveli-0-siper" …
View = Annotated[str, Query(pattern=VIEW)]


def _floor(db: Db, floor_id: uuid.UUID, user: User) -> tuple[Floor, Building]:
    floor = db.get(Floor, floor_id)
    if floor is None or floor.is_archived:
        raise NotFound("floor.not_found")
    return floor, assets.scope(db, floor.building_id, user)


def _units(db: Db, floor: Floor) -> dict[str, str]:
    rows = db.execute(
        select(Unit.id, Unit.code).where(Unit.floor_id == floor.id, Unit.is_archived.is_(False))
    )
    return {str(unit_id): code for unit_id, code in rows}


def _norm(text: str) -> str:
    return re.sub(r"[^0-9A-Z]", "", text.upper())


def _by_filename(name: str, units: dict[str, str]) -> str | None:
    """ "Q2-K3A30.pdf" or "K3A30.pdf" -> the unit Q2/K3A30 of this floor."""
    stem = _norm(Path(name).stem)
    for unit_id, code in units.items():
        if stem in (_norm(code), _norm(code.rsplit("/", 1)[-1])):
            return unit_id
    return None


def _drawings(
    db: Db, floor: Floor, kind: MediaKind, view: str | None = "default"
) -> list[tuple[Asset, MediaAsset]]:
    """The floor's live drawings of one kind (whole floor; one view, or all with None)."""
    query = (
        select(Asset, MediaAsset)
        .join(MediaAsset, MediaAsset.id == Asset.id)
        .where(
            Asset.floor_id == floor.id,
            MediaAsset.kind == kind,
            Asset.review_status.not_in(GONE),
        )
        .order_by(Asset.version.desc())
    )
    if kind == MediaKind.FLOOR_PLAN_SVG:
        query = query.where(Asset.entrance_id.is_(None))
        if view is not None:
            query = query.where(Asset.view_key == view)
    return list(db.execute(query).tuples())


def _plan(
    db: Db, floor: Floor, *, draft: bool, view: str = "default"
) -> tuple[Asset, MediaAsset] | None:
    rows = _drawings(db, floor, MediaKind.FLOOR_PLAN_SVG, view)
    editable = [
        r for r in rows if not r[0].published and r[0].review_status in assets.EDITABLE_STATES
    ]
    if draft:
        return editable[0] if editable else None
    pick = editable or rows
    return pick[0] if pick else None


def report(db: Db, floor: Floor, building: Building, view: str = "default") -> dict[str, Any]:
    """What the floor has: one view's floor plan with polygons, each unit's plan and polygon."""
    units = _units(db, floor)
    found = _plan(db, floor, draft=False, view=view)
    plan: dict[str, Any] | None = None
    mapped: set[str] = set()
    ready = False
    if found:
        a, m = found
        coverage = assets.mapping_coverage(db, a, m.kind)
        mapped, ready = set(coverage["mapped"]), coverage["ready"]
        plan = {
            "id": a.id,
            "filename": a.filename,
            "width": a.width,
            "height": a.height,
            "published": a.published,
            "review_status": a.review_status,
            "revision": a.revision,
            "alignment_required": not a.published and a.alignment in assets.ALIGNMENT_CHECK,
            "regions": assets.asset_regions(a),
            "issues": len(coverage["issues"]),
        }
    unit_plans: dict[str, Asset] = {}
    for a, _m in _drawings(db, floor, MediaKind.UNIT_PLAN):
        key = str(a.unit_id)
        # A draft waiting to be published wins over the published one it replaces.
        if key not in unit_plans or (unit_plans[key].published and not a.published):
            unit_plans[key] = a
    rows = [
        {
            "id": unit_id,
            "code": code,
            "polygon": unit_id in mapped,
            "unit_plan": {"id": p.id, "published": p.published}
            if (p := unit_plans.get(unit_id))
            else None,
        }
        for unit_id, code in units.items()
    ]
    rows.sort(key=lambda r: (len(str(r["code"])), str(r["code"])))
    return {
        "floor": {"id": floor.id, "level": floor.level, "label": floor.label},
        "building": {"id": building.id, "code": building.code, "project_id": building.project_id},
        "view": view,
        # Every floor-plan view of the floor (a duplex floor has one per level).
        "views": sorted(
            {a.view_key for a, _m in _drawings(db, floor, MediaKind.FLOOR_PLAN_SVG, None)} | {view},
            key=lambda k: (k != "default", k),
        ),
        "plan": plan,
        "units": rows,
        "ready": ready,
        "drafts": sum(1 for p in unit_plans.values() if not p.published)
        + (1 if plan and not plan["published"] else 0),
    }


@router.get("/floors/{floor_id}/album")
def floor_album(
    floor_id: uuid.UUID, db: Db, user: assets.Viewer, view: View = "default"
) -> dict[str, Any]:
    floor, building = _floor(db, floor_id, user)
    return report(db, floor, building, view)


def _upload(
    db: Db, user: User, building: Building, floor: Floor, data: bytes, name: str, **kw: Any
) -> dict[str, Any]:
    return assets.upload(
        db,
        user,
        UploadFile(file=io.BytesIO(data), filename=name),
        building_id=building.id,
        floor_id=floor.id,
        **kw,
    )


@router.post("/floors/{floor_id}/album/files")
def add_file(
    floor_id: uuid.UUID,
    db: Db,
    user: assets.Uploader,
    file: UploadFile,
    as_floor_plan: Annotated[bool, Form()] = False,
    ignore_level: Annotated[bool, Form()] = False,
    view_key: Annotated[str, Form(pattern=VIEW)] = "default",
) -> dict[str, Any]:
    """One dropped file: the floor plan, one album page or a whole album (one page per unit)."""
    floor, building = _floor(db, floor_id, user)
    limit = get_settings().asset_max_bytes["ATTACHMENT"]
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise DomainError("document.too_large", 413)
    name = Path(file.filename or "file").name[:200]

    def floor_plan() -> dict[str, Any]:
        result = _upload(
            db, user, building, floor, data, name, kind="FLOOR_PLAN_SVG", view_key=view_key
        )
        return {"filename": name, "status": "floor_plan", "asset_id": result["id"]}

    if as_floor_plan or not data.startswith(b"%PDF-"):
        return {"items": [floor_plan()]}
    try:
        pages = album.split_pages(data)
    except album.AlbumError as exc:
        raise DomainError("document.invalid_type", 415) from exc
    units = _units(db, floor)
    targets = album.unit_targets(units)
    named = _by_filename(name, units) if len(pages) == 1 else None
    items: list[dict[str, Any]] = []
    for i, page in enumerate(pages, start=1):
        item: dict[str, Any] = {"filename": name, "page": i if len(pages) > 1 else None}
        try:
            own = album.page_unit(page)
        except album.AlbumError:
            own = album.PageUnit(None, None)
        unit_id = named
        if unit_id is None and own.number:
            ids = targets.get(own.number, [])
            unit_id = ids[0] if ids else None
        if unit_id is None:
            if own.number is None and len(pages) == 1:
                items.append(floor_plan())
            else:
                items.append(item | {"status": "no_unit", "number": own.number})
            continue
        if not named and not ignore_level and own.level is not None and own.level != floor.level:
            # An album page of another floor: never linked to the same number on this one.
            items.append(item | {"status": "other_floor", "number": own.number, "level": own.level})
            continue
        page_name = name if len(pages) == 1 else f"{Path(name).stem[:150]}-{units[unit_id]}.pdf"
        result = _upload(
            db,
            user,
            building,
            floor,
            page,
            page_name.replace("/", "-"),
            kind="UNIT_PLAN",
            unit_id=uuid.UUID(unit_id),
        )
        items.append(
            item
            | {
                "status": "unit_plan",
                "unit_id": unit_id,
                "unit_code": units[unit_id],
                "asset_id": result["id"],
            }
        )
    return {"items": items}


@router.post("/floors/{floor_id}/album/map")
def map_floor(
    floor_id: uuid.UUID, db: Db, user: assets.Mapper, view: View = "default"
) -> dict[str, Any]:
    """Draw the floor plan's unit polygons from the album pages' key plan (draft, audited)."""
    floor, building = _floor(db, floor_id, user)
    found = _plan(db, floor, draft=True, view=view)
    if found is None:
        raise DomainError("asset.album_floor_plan", 422)
    status, extra = assets.map_from_album(db, *found)
    db.commit()
    extra = {"status": status, "unmatched": extra.get("unmatched", [])}
    return report(db, floor, building, view) | extra


class PublishIn(BaseModel):
    # A new floor plan over a published one: the person confirms the polygons were checked.
    confirm_alignment: bool = False
    view: Annotated[str, Field(pattern=VIEW)] = "default"


@router.post("/floors/{floor_id}/album/publish")
def publish_floor(
    floor_id: uuid.UUID, db: Db, user: assets.DirectPublisher, body: PublishIn | None = None
) -> dict[str, Any]:
    """Publish the floor's draft floor plan (complete coverage required) and unit plans."""
    floor, building = _floor(db, floor_id, user)
    body = body or PublishIn()
    plan = _plan(db, floor, draft=True, view=body.view)
    published = 0
    if plan is not None:
        assets._publish(
            db,
            plan[0].id,
            user,
            assets.ApproveIn(confirm_alignment=body.confirm_alignment),
            direct=True,
        )
        published += 1
    failed: list[dict[str, Any]] = []
    for a, _m in _drawings(db, floor, MediaKind.UNIT_PLAN):
        if a.published or a.review_status not in assets.EDITABLE_STATES:
            continue
        try:
            assets._publish(db, a.id, user, assets.ApproveIn(), direct=True)
            published += 1
        except DomainError as exc:
            db.rollback()
            failed.append({"asset_id": a.id, "filename": a.filename, "code": exc.code})
    return report(db, floor, building, body.view) | {"published": published, "failed": failed}
