"""Projects, buildings and units (R01-R03, R12 inventory figures)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.db import get_db
from app.core.errors import Conflict, Forbidden, NotFound
from app.core.rbac import ROLE_PERMISSIONS, TECHNICAL_ROLES, Permission, Role
from app.core.security import (
    is_project_restricted,
    navigation_projects,
    project_grants,
    require,
    require_unit,
    visible_units,
)
from app.models.catalog import (
    Building,
    Entrance,
    Floor,
    Project,
    ProjectStatus,
    Unit,
    UnitStatus,
    UnitType,
)
from app.models.crm import Customer
from app.models.identity import ProjectGrant, User
from app.models.notes import EntityNote, NoteEntity
from app.models.sales import Contract, Reservation, ReservationStatus, Sale, SaleStatus
from app.modules.common import customer_name
from app.modules.design import covers

router = APIRouter(tags=["catalog"])
Db = Annotated[Session, Depends(get_db)]
CanRead = Annotated[User, Depends(require(Permission.PROJECTS_READ, project_scoped=True))]


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    name: dict[str, Any]
    description: dict[str, Any] | None
    status: ProjectStatus
    city: str | None
    address: str | None
    latitude: Decimal | None
    longitude: Decimal | None
    completion_label: str | None
    video_url: str | None = None
    slug: str | None = None
    is_published: bool = True
    is_featured: bool = False
    public_price_total: bool = True
    public_price_per_m2: bool = True
    public_map: bool = True
    featured_order: int = 0
    public_show_availability: bool = True
    amenities: dict[str, Any] | None = None
    public_meta: dict[str, Any] | None = None


class UnitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    building_id: uuid.UUID
    building_code: str | None = None
    floor_id: uuid.UUID
    code: str
    unit_type: UnitType = UnitType.APARTMENT
    typology: str | None
    net_area: Decimal
    gross_area: Decimal
    contract_area: Decimal | None = None
    orientation: str | None
    list_price: Decimal | None
    currency: str
    status: UnitStatus
    plan_shape_id: str | None
    version: int
    is_archived: bool = False
    notes: str | None = None
    floor_level: int | None = None
    # The floor's own name ({"sq", "en"}, e.g. "Kati 6''"), shown instead of the bare level.
    floor_label: dict[str, Any] | None = None
    entrance_code: str | None = None
    project_id: uuid.UUID | None = None
    project_code: str | None = None


class FloorOut(BaseModel):
    id: uuid.UUID
    level: int
    label: dict[str, Any] | None
    units: int
    available: int


class BuildingOut(BaseModel):
    id: uuid.UUID
    code: str
    name: dict[str, Any]
    floor_count: int
    entrances: list[str]
    floors: list[FloorOut]


class StatusBucket(BaseModel):
    status: UnitStatus
    units: int
    gross_area: Decimal


class InventorySummary(BaseModel):
    project_id: uuid.UUID
    total_units: int
    by_status: list[StatusBucket]
    unsold_area: Decimal  # AVAILABLE + RESERVED, gross m²


class UnitDeal(BaseModel):
    kind: str  # reservation | sale
    id: uuid.UUID
    status: str
    customer_id: uuid.UUID | None
    customer_name: str | None
    expires_at: datetime | None = None
    final_price: Decimal | None = None


class UnitLink(BaseModel):
    id: uuid.UUID
    code: str


class UnitDetail(UnitOut):
    project_name: dict[str, Any] | None = None
    # Merge lineage: the unit this one was merged into, or the units merged into this one.
    merged_into: UnitLink | None = None
    merged_from: list[UnitLink] = Field(default_factory=list)
    reservation_history: list[UnitDeal] = Field(default_factory=list)
    sales_history: list[UnitDeal] = Field(default_factory=list)
    reservation: UnitDeal | None = None
    sale: UnitDeal | None = None


class PriceIn(BaseModel):
    list_price: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    version: int
    reason: str = Field(min_length=3, max_length=500)


class BlockIn(BaseModel):
    version: int
    reason: str = Field(min_length=3, max_length=500)


def _unit_query() -> Any:
    return (
        select(
            Unit, Floor.level, Entrance.code, Project.id, Project.code, Building.code, Floor.label
        )
        .join(Building, Building.id == Unit.building_id)
        .join(Project, Project.id == Building.project_id)
        .join(Floor, Floor.id == Unit.floor_id)
        .outerjoin(Entrance, Entrance.id == Unit.entrance_id)
    )


def _unit_out(row: Any, cls: type[UnitOut] = UnitOut) -> Any:
    unit, level, entrance, pid, pcode, building_code, floor_label = row
    out = cls.model_validate(unit)
    out.floor_level, out.entrance_code, out.project_id, out.project_code = (
        level,
        entrance,
        pid,
        pcode,
    )
    out.floor_label = floor_label or None
    out.building_code = building_code
    return out


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(db: Db, user: CanRead) -> list[Project]:
    query = select(Project).order_by(Project.code)
    if is_project_restricted(user):
        query = query.where(Project.id.in_(navigation_projects(user)))
    return list(db.scalars(query))


class ProjectCoverOut(BaseModel):
    project_id: uuid.UUID
    code: str
    cover_id: uuid.UUID | None
    cover_illustrative: bool = False


class GalleryImageOut(BaseModel):
    id: uuid.UUID
    illustrative: bool
    cover: bool


@router.get("/projects/covers", response_model=list[ProjectCoverOut])
def list_project_covers(db: Db, user: CanRead) -> list[ProjectCoverOut]:
    """Cover image of every readable project: the first published gallery image, or none."""
    query = select(Project.id, Project.code).order_by(Project.code)
    if is_project_restricted(user):
        query = query.where(Project.id.in_(navigation_projects(user)))
    projects = db.execute(query).all()
    found = covers.project_covers(db, [pid for pid, _ in projects])
    return [
        ProjectCoverOut(
            project_id=pid,
            code=code,
            cover_id=found.get(pid, {}).get("cover_id"),
            cover_illustrative=bool(found.get(pid, {}).get("cover_illustrative")),
        )
        for pid, code in projects
    ]


@router.get("/projects/{project_id}/gallery", response_model=list[GalleryImageOut])
def project_gallery(project_id: uuid.UUID, db: Db, user: CanRead) -> list[dict[str, Any]]:
    """Published gallery of a project in display order; the first image is the cover."""
    get_project(project_id, db, user)
    return covers.project_gallery(db, project_id)


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: uuid.UUID, db: Db, user: CanRead) -> Project:
    query = select(Project).where(Project.id == project_id)
    if is_project_restricted(user):
        query = query.where(Project.id.in_(navigation_projects(user)))
    project = db.scalar(query)
    if project is None:
        raise NotFound("project.not_found")
    return project


Amenity = Annotated[str, Field(min_length=1, max_length=80)]
META_KEYS = (
    "seo_title_sq",
    "seo_title_en",
    "seo_description_sq",
    "seo_description_en",
    "public_contact",
)


class ProjectPublicIn(BaseModel):
    """Public website content of a project (CMS). Omitted fields are left unchanged."""

    is_published: bool | None = None
    is_featured: bool | None = None
    public_price_total: bool | None = None
    public_price_per_m2: bool | None = None
    public_map: bool | None = None
    featured_order: int | None = Field(default=None, ge=0, le=10000)
    address: str | None = Field(default=None, max_length=300)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    public_show_availability: bool | None = None
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9](?:[a-z0-9-]{0,78}[a-z0-9])?$")
    seo_title_sq: str | None = Field(default=None, max_length=160)
    seo_title_en: str | None = Field(default=None, max_length=160)
    seo_description_sq: str | None = Field(default=None, max_length=320)
    seo_description_en: str | None = Field(default=None, max_length=320)
    public_contact: str | None = Field(default=None, max_length=500)
    construction_status: ProjectStatus | None = None
    description_sq: str | None = Field(default=None, max_length=4000)
    description_en: str | None = Field(default=None, max_length=4000)
    video_url: str | None = Field(default=None, max_length=500, pattern=r"^(https://\S+)?$")
    amenities_sq: list[Amenity] | None = Field(default=None, max_length=20)
    amenities_en: list[Amenity] | None = Field(default=None, max_length=20)


@router.patch("/projects/{project_id}/public", response_model=ProjectOut)
def update_public(
    project_id: uuid.UUID,
    body: ProjectPublicIn,
    db: Db,
    _: Annotated[User, Depends(require(Permission.PUBLIC_CONTENT_MANAGE))],
) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise NotFound("project.not_found")
    data = body.model_dump(exclude_unset=True)
    if "slug" in data and data["slug"] != project.slug:
        taken = db.scalar(select(Project.id).where(Project.slug == data["slug"]))
        if taken is not None:
            raise Conflict("project.slug_taken")
        project.slug = data["slug"]
    for key in ("address", "latitude", "longitude"):
        if key in data:
            setattr(project, key, data[key])
    for flag in (
        "featured_order",
        "public_price_total",
        "public_price_per_m2",
        "public_map",
        "is_published",
        "is_featured",
        "public_show_availability",
    ):
        if data.get(flag) is not None:
            setattr(project, flag, data[flag])
    if body.construction_status is not None:
        project.status = body.construction_status
    meta = dict(project.public_meta or {})
    for key in META_KEYS:
        if key in data:
            value = (data[key] or "").strip()
            if value:
                meta[key] = value
            else:
                meta.pop(key, None)
    project.public_meta = meta or None
    if "video_url" in data:
        project.video_url = data["video_url"] or None
    if "description_sq" in data or "description_en" in data:
        desc = dict(project.description or {})
        for lang in ("sq", "en"):
            if f"description_{lang}" in data:
                desc[lang] = (data[f"description_{lang}"] or "").strip()
        project.description = {k: v for k, v in desc.items() if v} or None
    if "amenities_sq" in data or "amenities_en" in data:
        am = dict(project.amenities or {})
        for lang in ("sq", "en"):
            if f"amenities_{lang}" in data:
                am[lang] = [a.strip() for a in data[f"amenities_{lang}"] or [] if a.strip()]
        project.amenities = am if any(am.values()) else None
    db.commit()
    return project


@router.get("/projects/{project_id}/buildings", response_model=list[BuildingOut])
def project_buildings(project_id: uuid.UUID, db: Db, user: CanRead) -> list[BuildingOut]:
    get_project(project_id, db, user)
    full_project = (
        not is_project_restricted(user)
        or db.scalar(project_grants(user).where(ProjectGrant.project_id == project_id)) is not None
    )
    building_query = select(Building).where(
        Building.project_id == project_id, Building.is_archived.is_(False)
    )
    if not full_project:
        building_query = building_query.where(
            Building.id.in_(select(Unit.building_id).where(Unit.id.in_(visible_units(user))))
        )
    out: list[BuildingOut] = []
    for b in db.scalars(building_query.order_by(Building.code)):
        if not full_project:
            units = list(
                db.scalars(
                    select(Unit).where(
                        Unit.building_id == b.id,
                        Unit.id.in_(visible_units(user)),
                        Unit.is_archived.is_(False),
                    )
                )
            )
            visible_floors = list(
                db.scalars(
                    select(Floor)
                    .where(Floor.id.in_({u.floor_id for u in units}), Floor.is_archived.is_(False))
                    .order_by(Floor.level.desc())
                )
            )
            codes = list(
                db.scalars(
                    select(Entrance.code)
                    .where(Entrance.id.in_({u.entrance_id for u in units if u.entrance_id}))
                    .order_by(Entrance.code)
                )
            )
            out.append(
                BuildingOut(
                    id=b.id,
                    code=b.code,
                    name=b.name,
                    floor_count=len(visible_floors),
                    entrances=codes,
                    floors=[
                        FloorOut(id=f.id, level=f.level, label=f.label, units=0, available=0)
                        for f in visible_floors
                    ],
                )
            )
            continue
        entrances = list(
            db.scalars(
                select(Entrance.code)
                .where(Entrance.building_id == b.id, Entrance.is_archived.is_(False))
                .order_by(Entrance.code)
            )
        )
        counts = {
            fid: (total, avail)
            for fid, total, avail in db.execute(
                select(
                    Unit.floor_id,
                    func.count(),
                    func.count().filter(Unit.status == UnitStatus.AVAILABLE),
                )
                .where(Unit.building_id == b.id, Unit.is_archived.is_(False))
                .group_by(Unit.floor_id)
            ).all()
        }
        floors = [
            FloorOut(
                id=f.id,
                level=f.level,
                label=f.label,
                units=counts.get(f.id, (0, 0))[0],
                available=counts.get(f.id, (0, 0))[1],
            )
            for f in db.scalars(
                select(Floor)
                .where(Floor.building_id == b.id, Floor.is_archived.is_(False))
                .order_by(Floor.level.desc())
            )
        ]
        out.append(
            BuildingOut(
                id=b.id,
                code=b.code,
                name=b.name,
                floor_count=b.floor_count,
                entrances=entrances,
                floors=floors,
            )
        )
    return out


@router.get("/projects/{project_id}/inventory", response_model=InventorySummary)
def project_inventory(project_id: uuid.UUID, db: Db, user: CanRead) -> InventorySummary:
    if is_project_restricted(user):
        raise Forbidden("auth.forbidden")
    rows = db.execute(
        select(Unit.status, func.count(), func.coalesce(func.sum(Unit.gross_area), 0))
        .join(Building, Building.id == Unit.building_id)
        .where(Building.project_id == project_id, Unit.is_archived.is_(False))
        .group_by(Unit.status)
    ).all()
    buckets = [StatusBucket(status=s, units=n, gross_area=a) for s, n, a in rows]
    unsold = sum(
        (b.gross_area for b in buckets if b.status in (UnitStatus.AVAILABLE, UnitStatus.RESERVED)),
        Decimal(0),
    )
    return InventorySummary(
        project_id=project_id,
        total_units=sum(b.units for b in buckets),
        by_status=buckets,
        unsold_area=unsold,
    )


@router.get("/units", response_model=list[UnitOut])
def list_units(
    db: Db,
    user: Annotated[User, Depends(require(Permission.UNITS_READ, project_scoped=True))],
    project_id: uuid.UUID | None = None,
    building_id: uuid.UUID | None = None,
    floor_level: int | None = None,
    entrance: str | None = None,
    typology: str | None = None,
    q: Annotated[str | None, Query(max_length=32)] = None,
    status: Annotated[list[UnitStatus] | None, Query()] = None,
    include_archived: bool = False,
) -> list[UnitOut]:
    query = _unit_query()
    if not include_archived:
        query = query.where(Unit.is_archived.is_(False))
    if is_project_restricted(user):
        query = query.where(Unit.id.in_(visible_units(user)))
    if project_id:
        query = query.where(Building.project_id == project_id)
    if building_id:
        query = query.where(Unit.building_id == building_id)
    if floor_level is not None:
        query = query.where(Floor.level == floor_level)
    if entrance:
        query = query.where(Entrance.code == entrance)
    if typology:
        query = query.where(Unit.typology == typology)
    if q:
        query = query.where(Unit.code.ilike(f"%{q.strip()}%"))
    if status:
        query = query.where(Unit.status.in_(status))
    rows = db.execute(query.order_by(Project.code, Floor.level, Unit.code)).all()
    items = [_unit_out(r) for r in rows]
    if is_project_restricted(user) or user.role in TECHNICAL_ROLES:
        for item in items:
            item.list_price = None
    return items


def _get_unit_row(db: Session, unit_id: uuid.UUID) -> Any:
    row = db.execute(_unit_query().where(Unit.id == unit_id)).first()
    if row is None:
        raise NotFound("unit.not_found")
    return row


@router.get("/units/{unit_id}", response_model=UnitDetail)
def get_unit(
    unit_id: uuid.UUID,
    db: Db,
    user: Annotated[User, Depends(require(Permission.UNITS_READ, project_scoped=True))],
) -> UnitDetail:
    row = _get_unit_row(db, unit_id)
    require_unit(db, user, unit_id)
    out: UnitDetail = _unit_out(row, UnitDetail)
    out.project_name = db.scalar(select(Project.name).where(Project.id == row[3]))
    unit = row[0]
    if unit.merged_into_id:
        merged = db.get(Unit, unit.merged_into_id)
        if merged is not None:
            out.merged_into = UnitLink(id=merged.id, code=merged.code)
    out.merged_from = [
        UnitLink(id=uid, code=code)
        for uid, code in db.execute(
            select(Unit.id, Unit.code).where(Unit.merged_into_id == unit.id).order_by(Unit.code)
        )
    ]
    if is_project_restricted(user) or user.role in TECHNICAL_ROLES:
        out.list_price = None
    if user.role in TECHNICAL_ROLES:
        return out
    perms = ROLE_PERMISSIONS[user.role]
    show_customer = Permission.CUSTOMERS_READ in perms
    if Permission.RESERVATIONS_READ in perms:
        reservation_query = select(Reservation).where(Reservation.unit_id == unit_id)
        if user.role == Role.SALES_AGENT:
            reservation_query = reservation_query.where(Reservation.agent_id == user.id)
        for res in db.scalars(reservation_query.order_by(Reservation.reserved_at.desc())):
            deal = UnitDeal(
                kind="reservation",
                id=res.id,
                status=res.status,
                customer_id=res.customer_id if show_customer else None,
                customer_name=customer_name(db.get(Customer, res.customer_id))
                if show_customer
                else None,
                expires_at=res.expires_at,
            )
            out.reservation_history.append(deal)
            if res.status == ReservationStatus.ACTIVE:
                out.reservation = deal
    if Permission.SALES_READ in perms:
        sale_query = select(Sale).where(Sale.unit_id == unit_id)
        if user.role == Role.SALES_AGENT:
            sale_query = sale_query.where(Sale.agent_id == user.id)
        for sale in db.scalars(sale_query.order_by(Sale.created_at.desc())):
            deal = UnitDeal(
                kind="sale",
                id=sale.id,
                status=sale.status,
                customer_id=sale.customer_id if show_customer else None,
                customer_name=customer_name(db.get(Customer, sale.customer_id))
                if show_customer
                else None,
                final_price=sale.final_price,
            )
            out.sales_history.append(deal)
            if out.sale is None and sale.status not in (SaleStatus.CANCELLED, SaleStatus.REVOKED):
                out.sale = deal
    return out


class PlanUnit(BaseModel):
    """One unit of a floor plan as the ERP shows it; optional fields depend on permissions."""

    id: uuid.UUID
    code: str
    unit_type: UnitType
    typology: str | None
    net_area: Decimal
    gross_area: Decimal
    contract_area: Decimal | None
    orientation: str | None
    status: UnitStatus
    list_price: Decimal | None
    list_price_per_m2: Decimal | None
    release_date: datetime | None = None
    agent_name: str | None = None
    negotiated_price_per_m2: Decimal | None = None
    agreement_total: Decimal | None = None
    contract_status: str | None = None
    contract_type: str | None = None
    customer_name: str | None = None
    latest_note: str | None = None


@router.get("/floors/{floor_id}/plan-details", response_model=list[PlanUnit])
def floor_plan_details(
    floor_id: uuid.UUID,
    db: Db,
    user: Annotated[User, Depends(require(Permission.UNITS_READ, project_scoped=True))],
) -> list[PlanUnit]:
    floor = db.get(Floor, floor_id)
    building = db.get(Building, floor.building_id) if floor else None
    project = db.get(Project, building.project_id) if building else None
    if not project or project.company_id != user.company_id:
        raise NotFound("project.not_found")
    perms = set(ROLE_PERMISSIONS.get(user.role, frozenset()))
    commercial = not is_project_restricted(user) and bool(
        perms & {Permission.SALES_READ, Permission.RESERVATIONS_READ}
    )
    out: list[PlanUnit] = []
    query = select(Unit).where(Unit.floor_id == floor_id, Unit.is_archived.is_(False))
    if is_project_restricted(user):
        query = query.where(Unit.id.in_(visible_units(user)))
    for u in db.scalars(query.order_by(Unit.code)):
        area = u.contract_area or u.gross_area
        row = PlanUnit(
            id=u.id,
            code=u.code,
            unit_type=u.unit_type,
            typology=u.typology,
            net_area=u.net_area,
            gross_area=u.gross_area,
            contract_area=u.contract_area,
            orientation=u.orientation,
            status=u.status,
            list_price=u.list_price if commercial else None,
            list_price_per_m2=(u.list_price / area).quantize(Decimal("0.01"))
            if commercial and u.list_price and area
            else None,
        )
        if commercial:
            res = db.scalar(
                select(Reservation).where(
                    Reservation.unit_id == u.id, Reservation.status == ReservationStatus.ACTIVE
                )
            )
            sale = db.scalar(
                select(Sale).where(Sale.unit_id == u.id, Sale.status != SaleStatus.CANCELLED)
            )
            deal = sale or res
            if res is not None:
                row.release_date = res.expires_at
            if deal is not None:
                agent = db.get(User, deal.agent_id) if deal.agent_id else None
                row.agent_name = agent.full_name if agent else None
                row.negotiated_price_per_m2 = deal.negotiated_price_per_m2
                row.agreement_total = (
                    sale.final_price if sale is not None else (res.agreement_total if res else None)
                )
                if Permission.CUSTOMERS_READ in perms:
                    row.customer_name = customer_name(db.get(Customer, deal.customer_id))
            if sale is not None:
                contract = db.scalar(
                    select(Contract)
                    .where(Contract.sale_id == sale.id)
                    .order_by(Contract.created_at.desc())
                    .limit(1)
                )
                if contract is not None:
                    row.contract_status = contract.status
                    row.contract_type = contract.contract_type
            if Permission.NOTES_READ in perms and deal is not None:
                note = db.scalar(
                    select(EntityNote.body)
                    .where(
                        EntityNote.entity_type
                        == (NoteEntity.SALE if sale is not None else NoteEntity.RESERVATION),
                        EntityNote.entity_id == deal.id,
                    )
                    .order_by(EntityNote.created_at.desc())
                    .limit(1)
                )
                row.latest_note = note[:240] if note else None
        out.append(row)
    return out


def _lock_versioned(db: Session, unit_id: uuid.UUID, version: int) -> Unit:
    unit = db.scalar(select(Unit).where(Unit.id == unit_id).with_for_update())
    if unit is None:
        raise NotFound("unit.not_found")
    if unit.version != version:
        raise Conflict("unit.stale")
    return unit


@router.patch("/units/{unit_id}/price", response_model=UnitOut)
def change_price(
    unit_id: uuid.UUID,
    body: PriceIn,
    db: Db,
    _: Annotated[User, Depends(require(Permission.PRICES_WRITE))],
) -> UnitOut:
    """Price change with optimistic lock and a mandatory, audited reason."""
    unit = _lock_versioned(db, unit_id, body.version)
    db.info["audit_reason"] = body.reason.strip()
    unit.list_price = body.list_price
    db.commit()
    db.info.pop("audit_reason", None)
    return _unit_out(_get_unit_row(db, unit_id))


@router.post("/units/{unit_id}/block", response_model=UnitOut)
def block_unit(
    unit_id: uuid.UUID,
    body: BlockIn,
    db: Db,
    _: Annotated[User, Depends(require(Permission.UNITS_BLOCK))],
) -> UnitOut:
    unit = _lock_versioned(db, unit_id, body.version)
    if unit.status != UnitStatus.AVAILABLE:
        raise Conflict("unit.not_blockable")
    unit.status = UnitStatus.BLOCKED
    audit.record(db, "block", unit, reason=body.reason.strip())
    db.commit()
    return _unit_out(_get_unit_row(db, unit_id))


@router.post("/units/{unit_id}/unblock", response_model=UnitOut)
def unblock_unit(
    unit_id: uuid.UUID,
    body: BlockIn,
    db: Db,
    _: Annotated[User, Depends(require(Permission.UNITS_BLOCK))],
) -> UnitOut:
    unit = _lock_versioned(db, unit_id, body.version)
    if unit.status != UnitStatus.BLOCKED:
        raise Conflict("unit.not_blocked")
    unit.status = UnitStatus.AVAILABLE
    audit.record(db, "unblock", unit, reason=body.reason.strip())
    db.commit()
    return _unit_out(_get_unit_row(db, unit_id))
