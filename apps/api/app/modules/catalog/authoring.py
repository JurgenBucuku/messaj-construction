"""Manual, step-by-step authoring of the project hierarchy (ADR 0014).

Everything the Excel inventory import can create is also available here one record at a time:
project, building, entrance, floor and unit. Routers stay thin: validation, locking, archive
rules and the commit live in `app/modules/catalog/structure.py`, the same service the import
uses. Every change is audited automatically (before/after values) and listed by `/history`.
"""

import uuid
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, BeforeValidator, Field, StringConstraints

from app.core.context import get_context
from app.core.i18n import issue_text
from app.core.rbac import Permission, has_permission
from app.core.security import require
from app.models.identity import User
from app.modules.catalog import structure
from app.modules.catalog.router import ProjectOut
from app.modules.common import Db

router = APIRouter(tags=["catalog-authoring"])
CanWriteProjects = Annotated[User, Depends(require(Permission.PROJECTS_WRITE))]  # history
CanStructure = Annotated[User, Depends(require(Permission.PROJECT_STRUCTURE))]
CanWriteUnits = Annotated[User, Depends(require(Permission.UNITS_WRITE))]


def _as_text(value: Any) -> Any:
    """Numbers are accepted and kept as exact text; the shared parser validates them."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float | Decimal):
        return format(Decimal(str(value)), "f")
    return value


# The length limit applies to the text only: an empty form field arrives as null and must stay
# valid (a limit on the whole `str | None` makes pydantic raise TypeError, i.e. HTTP 500).
Text = Annotated[
    Annotated[str, StringConstraints(max_length=2000)] | None,
    BeforeValidator(_as_text),
    Field(default=None),
]


def _warnings(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    locale = get_context().locale
    return [i | {"message": issue_text(i, locale)} for i in issues]


# ------------------------------------------------------------------------------ projects
class ProjectFields(BaseModel):
    """Same columns as the import's Projects sheet (project_code is fixed after creation)."""

    name_sq: Text
    name_en: Text
    city: Text
    address: Text
    latitude: Text
    longitude: Text
    status: Text


class ProjectIn(ProjectFields):
    project_code: Text


class ProjectSaved(ProjectOut):
    warnings: list[dict[str, Any]] = Field(default_factory=list)


def _project_out(p: Any, warnings: list[dict[str, Any]]) -> ProjectSaved:
    out = ProjectSaved.model_validate(p)
    out.warnings = _warnings(warnings)
    return out


@router.post("/projects", response_model=ProjectSaved, status_code=201)
def create_project(body: ProjectIn, db: Db, user: CanStructure) -> ProjectSaved:
    """Create a draft (unpublished) project, validated like an import row."""
    p, warnings = structure.create_project(db, user, body.model_dump())
    return _project_out(p, warnings)


@router.patch("/projects/{project_id}", response_model=ProjectSaved)
def update_project(
    project_id: uuid.UUID, body: ProjectFields, db: Db, user: CanStructure
) -> ProjectSaved:
    p, warnings = structure.update_project(db, user, project_id, body.model_dump())
    return _project_out(p, warnings)


@router.get("/projects/{project_id}/structure")
def project_structure(project_id: uuid.UUID, db: Db, user: CanStructure) -> list[dict[str, Any]]:
    """Buildings, entrances, floors and units for the authoring screens (archived included).

    Users without units:write (the Architect) get the hierarchy without listing prices."""
    tree = structure.structure(db, structure.company_project(db, user, project_id))
    if not has_permission(user.role, Permission.UNITS_WRITE):
        for building in tree:
            for floor in building["floors"]:
                for unit in floor["units"]:
                    unit.pop("list_price", None)
    return tree


HistoryType = Literal["projects", "buildings", "entrances", "floors", "units", "documents"]


@router.get("/projects/{project_id}/history")
def project_history(
    project_id: uuid.UUID,
    db: Db,
    user: CanWriteProjects,
    entity_type: HistoryType | None = None,
    entity_id: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[dict[str, Any]]:
    """Audit trail (who, when, before/after) of the project and everything below it."""
    p = structure.company_project(db, user, project_id)
    return structure.history(db, p, entity_type, entity_id, limit)


# ------------------------------------------------------------------------------ buildings
class BuildingFields(BaseModel):
    name_sq: Annotated[str | None, Field(default=None, max_length=200)]
    name_en: Annotated[str | None, Field(default=None, max_length=200)]


class BuildingIn(BuildingFields):
    building_code: Text


def _building_out(b: Any) -> dict[str, Any]:
    return {
        "id": b.id,
        "project_id": b.project_id,
        "code": b.code,
        "name": b.name,
        "floor_count": b.floor_count,
        "is_archived": b.is_archived,
    }


@router.post("/projects/{project_id}/buildings", status_code=201)
def create_building(
    project_id: uuid.UUID, body: BuildingIn, db: Db, user: CanStructure
) -> dict[str, Any]:
    return _building_out(structure.create_building(db, user, project_id, body.model_dump()))


@router.patch("/buildings/{building_id}")
def update_building(
    building_id: uuid.UUID, body: BuildingFields, db: Db, user: CanStructure
) -> dict[str, Any]:
    return _building_out(structure.update_building(db, user, building_id, body.model_dump()))


# ------------------------------------------------------------------------------ entrances
class EntranceIn(BaseModel):
    entrance_code: Text


@router.post("/buildings/{building_id}/entrances", status_code=201)
def create_entrance(
    building_id: uuid.UUID, body: EntranceIn, db: Db, user: CanStructure
) -> dict[str, Any]:
    e = structure.create_entrance(db, user, building_id, body.model_dump())
    return {"id": e.id, "building_id": e.building_id, "code": e.code, "is_archived": e.is_archived}


# ------------------------------------------------------------------------------ floors
class FloorFields(BaseModel):
    label_sq: Annotated[str | None, Field(default=None, max_length=100)]
    label_en: Annotated[str | None, Field(default=None, max_length=100)]


class FloorIn(FloorFields):
    floor_level: Text


def _floor_out(f: Any) -> dict[str, Any]:
    return {
        "id": f.id,
        "building_id": f.building_id,
        "level": f.level,
        "label": f.label,
        "is_archived": f.is_archived,
    }


@router.post("/buildings/{building_id}/floors", status_code=201)
def create_floor(
    building_id: uuid.UUID, body: FloorIn, db: Db, user: CanStructure
) -> dict[str, Any]:
    return _floor_out(structure.create_floor(db, user, building_id, body.model_dump()))


@router.patch("/floors/{floor_id}")
def update_floor(
    floor_id: uuid.UUID, body: FloorFields, db: Db, user: CanStructure
) -> dict[str, Any]:
    return _floor_out(structure.update_floor(db, user, floor_id, body.model_dump()))


# ------------------------------------------------------------------------------ units
class UnitFields(BaseModel):
    """Same columns as the import's Units sheet. The unit code and status are not editable."""

    entrance_code: Text
    property_type: Text
    typology: Text
    net_area: Text
    gross_area: Text
    contract_area: Text
    orientation: Text
    currency: Text
    pricing_method: Text
    price_per_m2: Text
    fixed_price: Text
    notes: Text


class UnitIn(UnitFields):
    unit_code: Text
    status: Text


class UnitUpdate(UnitFields):
    version: int
    floor_id: uuid.UUID | None = None  # move to another floor of the same building
    reason: Annotated[str | None, Field(default=None, max_length=500)]


def _unit_out(u: Any, warnings: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": u.id,
        "building_id": u.building_id,
        "floor_id": u.floor_id,
        "entrance_id": u.entrance_id,
        "code": u.code,
        "unit_type": u.unit_type,
        "typology": u.typology,
        "net_area": str(u.net_area),
        "gross_area": str(u.gross_area),
        "contract_area": None if u.contract_area is None else str(u.contract_area),
        "orientation": u.orientation,
        "currency": u.currency,
        "list_price": None if u.list_price is None else str(u.list_price),
        "status": u.status,
        "notes": u.notes,
        "version": u.version,
        "is_archived": u.is_archived,
        "warnings": _warnings(warnings),
    }


@router.post("/floors/{floor_id}/units", status_code=201)
def create_unit(floor_id: uuid.UUID, body: UnitIn, db: Db, user: CanWriteUnits) -> dict[str, Any]:
    """New unit on a floor (AVAILABLE or BLOCKED only), validated like an import row."""
    building_id = structure.floor_building(db, user, floor_id)
    u, warnings = structure.create_unit(db, user, building_id, floor_id, body.model_dump())
    return _unit_out(u, warnings)


@router.patch("/units/{unit_id}")
def update_unit(
    unit_id: uuid.UUID, body: UnitUpdate, db: Db, user: CanWriteUnits
) -> dict[str, Any]:
    """Edit a unit. Reserved/contracted/sold/clearing units are locked; status never changes."""
    data = body.model_dump(exclude={"version", "reason"})
    reason = (body.reason or "").strip() or None
    u, warnings = structure.update_unit(db, user, unit_id, body.version, data, reason)
    return _unit_out(u, warnings)


class UnitCodeIn(BaseModel):
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
    version: int
    reason: str = Field(min_length=3, max_length=500)


@router.post("/units/{unit_id}/code")
def rename_unit(
    unit_id: uuid.UUID, body: UnitCodeIn, db: Db, user: CanWriteUnits
) -> dict[str, Any]:
    """Change a unit's code (e.g. studios to "Q2/BK1A1"); audited, unique in the building."""
    u = structure.rename_unit(db, user, unit_id, body.version, body.code, body.reason.strip())
    return _unit_out(u, [])


# ------------------------------------------------------------------------------ archive
class ArchiveIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


def _archive(
    kind: str, obj_id: uuid.UUID, archived: bool, body: ArchiveIn, db: Db, user: User
) -> dict[str, Any]:
    obj = structure.set_archived(db, user, kind, obj_id, archived, body.reason.strip())
    return {"id": obj.id, "is_archived": obj.is_archived}


def _structural_routes(kind: str) -> None:
    """POST /{kind}/{id}/archive|restore for buildings, entrances and floors."""

    def archive(obj_id: uuid.UUID, body: ArchiveIn, db: Db, user: CanStructure) -> dict[str, Any]:
        return _archive(kind, obj_id, True, body, db, user)

    def restore(obj_id: uuid.UUID, body: ArchiveIn, db: Db, user: CanStructure) -> dict[str, Any]:
        return _archive(kind, obj_id, False, body, db, user)

    router.add_api_route(
        f"/{kind}/{{obj_id}}/archive",
        archive,
        methods=["POST"],
        name=f"archive_{kind}",
        summary=f"Archive {kind[:-1]} (only without active units; never deleted)",
    )
    router.add_api_route(
        f"/{kind}/{{obj_id}}/restore", restore, methods=["POST"], name=f"restore_{kind}"
    )


for _kind in ("buildings", "entrances", "floors"):
    _structural_routes(_kind)


@router.post("/units/{unit_id}/archive")
def archive_unit(
    unit_id: uuid.UUID, body: ArchiveIn, db: Db, user: CanWriteUnits
) -> dict[str, Any]:
    """Archive a unit that never had a reservation, sale or clearing allocation."""
    return _archive("units", unit_id, True, body, db, user)


@router.post("/units/{unit_id}/restore")
def restore_unit(
    unit_id: uuid.UUID, body: ArchiveIn, db: Db, user: CanWriteUnits
) -> dict[str, Any]:
    return _archive("units", unit_id, False, body, db, user)


# ------------------------------------------------------------------------------ merge / split
class MergeIn(BaseModel):
    unit_ids: list[uuid.UUID] = Field(min_length=2, max_length=20)
    code: Annotated[str, StringConstraints(min_length=1, max_length=32)]
    typology: Text
    unit_type: Text
    orientation: Text
    notes: Text
    reason: str = Field(min_length=3, max_length=500)


@router.post("/units/merge", status_code=201)
def merge_units(body: MergeIn, db: Db, user: CanWriteUnits) -> dict[str, Any]:
    """Combine free units of one floor into a new unit (areas summed, sources archived).

    Published floor plans keep working; their regions of the sources move to the new unit in
    drafts that the architect reviews and submits.
    """
    data = body.model_dump(exclude={"unit_ids", "reason"})
    u, warnings, regions = structure.merge_units(db, user, body.unit_ids, data, body.reason.strip())
    return _unit_out(u, warnings) | {"plan_regions_moved": regions}


@router.post("/units/{unit_id}/unmerge")
def unmerge_unit(
    unit_id: uuid.UUID, body: ArchiveIn, db: Db, user: CanWriteUnits
) -> dict[str, Any]:
    """Undo a merge while the merged unit is free: it is archived and its sources return."""
    sources = structure.unmerge_unit(db, user, unit_id, body.reason.strip())
    return {"restored": [{"id": u.id, "code": u.code} for u in sources]}
