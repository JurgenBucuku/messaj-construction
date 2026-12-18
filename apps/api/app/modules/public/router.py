"""Published project discovery and inquiries with status-neutral unit presentation."""

import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core import ratelimit
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import DomainError, NotFound
from app.models.catalog import (
    Building,
    Entrance,
    Floor,
    Project,
    ProjectStatus,
    Unit,
    UnitStatus,
    UnitType,
    WebsiteContent,
)
from app.models.requests import RequestKind
from app.modules.admin.router import SiteCopy
from app.modules.catalog.router import META_KEYS
from app.modules.design.covers import project_covers
from app.modules.requests import service as requests

router = APIRouter(prefix="/public", tags=["public"])
Db = Annotated[Session, Depends(get_db)]

PublicStatus = Literal["INQUIRY"]
_VISIBLE_PROJECTS = (ProjectStatus.PLANNING, ProjectStatus.IN_SALES, ProjectStatus.COMPLETED)


def _enabled() -> None:
    if not get_settings().public_site_enabled:
        raise NotFound("public.disabled")


Enabled = Depends(_enabled)


@router.get("/website", dependencies=[Enabled])
def website(db: Db) -> dict[str, Any]:
    published = db.get(WebsiteContent, "published")
    return SiteCopy.model_validate(published.content).model_dump() if published else {}


class PublicProject(BaseModel):
    cover_id: uuid.UUID | None = None
    # True when the cover is a fictional staging illustration (development/staging seed).
    cover_illustrative: bool = False
    # CMS: SEO title/description per language and the public project contact.
    public_meta: dict[str, str] | None = None
    code: str
    slug: str
    name: dict[str, Any]
    description: dict[str, Any] | None
    status: ProjectStatus
    city: str | None
    address: str | None
    latitude: Decimal | None
    longitude: Decimal | None
    completion_label: str | None
    video_url: str | None
    amenities: dict[str, Any] | None
    is_featured: bool
    floors: list[int]
    unit_types: list[UnitType]
    # None when the company chose not to publish availability for this project.
    counts: None = None


class PublicFloor(BaseModel):
    level: int
    counts: None = None


class PublicBuilding(BaseModel):
    code: str
    name: dict[str, Any]
    entrances: list[str]
    floors: list[int]
    # Availability per floor of this building (None per floor when availability is hidden).
    floor_counts: list[PublicFloor] = []
    # Floor names as entered in the inventory ({level: {"sq": ..., "en": ...}}), e.g. "Kati 6''".
    floor_labels: dict[int, dict[str, Any]] = {}


class PublicProjectDetail(PublicProject):
    floor_counts: list[PublicFloor]
    buildings: list[PublicBuilding]
    show_prices: bool


class PublicUnit(BaseModel):
    id: uuid.UUID
    code: str
    project_code: str
    project_slug: str
    project_name: dict[str, Any]
    building: str
    entrance: str | None
    floor: int
    # The floor's own name ({"sq", "en"}, e.g. "Kati 6''"); None when it has none.
    floor_label: dict[str, Any] | None = None
    unit_type: UnitType
    typology: str | None
    net_area: Decimal
    gross_area: Decimal
    orientation: str | None
    status: PublicStatus
    price: Decimal | None
    price_per_m2: Decimal | None


class UnitSearch(BaseModel):
    total: int
    items: list[PublicUnit]
    show_prices: bool


Row = tuple[Unit, int, str, Project, str | None, dict[str, Any] | None]
Q = Select[Unit, int, str, Project, str | None, dict[str, Any] | None]


def _base() -> Q:
    return (
        select(Unit, Floor.level, Building.code, Project, Entrance.code, Floor.label)
        .join(Floor, Unit.floor_id == Floor.id)
        .join(Building, Unit.building_id == Building.id)
        .join(Project, Building.project_id == Project.id)
        .outerjoin(Entrance, Unit.entrance_id == Entrance.id)
        .where(
            Project.status.in_(_VISIBLE_PROJECTS),
            Project.is_published.is_(True),
            Unit.status != UnitStatus.BLOCKED,
            Unit.is_archived.is_(False),
            Floor.is_archived.is_(False),
            Building.is_archived.is_(False),
        )
    )


def _rows(db: Session, q: Q) -> list[Row]:
    return [(r[0], r[1], r[2], r[3], r[4], r[5]) for r in db.execute(q).all()]


def _unit_out(r: Row) -> PublicUnit:
    u, level, building, p, entrance, floor_label = r
    show = get_settings().public_show_prices and u.list_price is not None
    ppm2 = None
    if show and p.public_price_per_m2 and u.list_price and u.gross_area:
        ppm2 = (u.list_price / u.gross_area).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return PublicUnit(
        id=u.id,
        code=u.code,
        project_code=p.code,
        project_slug=p.slug or p.code.lower(),
        project_name=p.name,
        building=building,
        entrance=entrance,
        floor=level,
        floor_label=floor_label or None,
        unit_type=u.unit_type,
        typology=u.typology,
        net_area=u.net_area,
        gross_area=u.gross_area,
        orientation=u.orientation,
        status="INQUIRY",
        price=u.list_price if show and p.public_price_total else None,
        price_per_m2=ppm2,
    )


def _project_out(p: Project, floors: set[int], types: set[UnitType]) -> dict[str, Any]:
    return {
        "code": p.code,
        "slug": p.slug or p.code.lower(),
        "name": p.name,
        "description": p.description,
        "status": p.status,
        "city": p.city,
        "address": p.address,
        "latitude": p.latitude if p.public_map else None,
        "longitude": p.longitude if p.public_map else None,
        "completion_label": p.completion_label,
        "video_url": p.video_url,
        "amenities": {
            key: [item for item in value if isinstance(item, str)]
            for key, value in (p.amenities or {}).items()
            if key in ("sq", "en") and isinstance(value, list)
        },
        "public_meta": {
            key: value
            for key, value in (p.public_meta or {}).items()
            if key in META_KEYS and isinstance(value, str)
        },
        "is_featured": p.is_featured,
        "floors": sorted(floors, reverse=True),
        "unit_types": sorted(types),
    }


@router.get("/projects", response_model=list[PublicProject], dependencies=[Enabled])
def projects(db: Db) -> list[dict[str, Any]]:
    floors: dict[str, set[int]] = {}
    types: dict[str, set[UnitType]] = {}
    by_code: dict[str, Project] = {}
    for p in db.scalars(
        select(Project).where(Project.status.in_(_VISIBLE_PROJECTS), Project.is_published.is_(True))
    ):
        by_code[p.code] = p
        floors[p.code], types[p.code] = set(), set()
    for u, level, _b, p, _e, _fl in _rows(db, _base()):
        floors[p.code].add(level)
        types[p.code].add(u.unit_type)
    order = sorted(
        by_code, key=lambda c: (not by_code[c].is_featured, by_code[c].featured_order, c)
    )
    covers = project_covers(db)
    return [
        _project_out(by_code[c], floors[c], types[c]) | covers.get(by_code[c].id, {}) for c in order
    ]


class PublicStats(BaseModel):
    """Company statistics computed only from published, publicly visible inventory."""

    active_projects: int
    completed_projects: int
    # None when at least one project hides its availability (counts would leak it).
    units: int | None
    available: int | None
    residential_units: int | None
    development_area: Decimal | None


@router.get("/stats", response_model=PublicStats, dependencies=[Enabled])
def stats(db: Db) -> PublicStats:
    projects = list(
        db.scalars(
            select(Project).where(
                Project.status.in_(_VISIBLE_PROJECTS), Project.is_published.is_(True)
            )
        )
    )
    return PublicStats(
        active_projects=sum(p.status != ProjectStatus.COMPLETED for p in projects),
        completed_projects=sum(p.status == ProjectStatus.COMPLETED for p in projects),
        units=None,
        available=None,
        residential_units=None,
        development_area=None,
    )


def _project(db: Session, key: str) -> Project:
    p = db.scalar(
        select(Project).where(
            or_(Project.code == key.upper(), Project.slug == key.lower()),
            Project.status.in_(_VISIBLE_PROJECTS),
            Project.is_published.is_(True),
        )
    )
    if p is None:
        raise NotFound("project.not_found")
    return p


@router.get("/projects/{key}", response_model=PublicProjectDetail, dependencies=[Enabled])
def project_detail(key: str, db: Db) -> dict[str, Any]:
    p = _project(db, key)
    per_building: dict[str, set[int]] = {}
    types: set[UnitType] = set()
    for u, level, bcode, _p, _e, _fl in _rows(db, _base().where(Project.id == p.id)):
        per_building.setdefault(bcode, set()).add(level)
        types.add(u.unit_type)
    levels_with_units = set().union(*per_building.values())
    out = _project_out(p, levels_with_units, types)
    out["floor_counts"] = [PublicFloor(level=lv) for lv in sorted(levels_with_units, reverse=True)]
    buildings = []
    for b in db.scalars(
        select(Building)
        .where(Building.project_id == p.id, Building.is_archived.is_(False))
        .order_by(Building.code)
    ):
        entrances = db.scalars(
            select(Entrance.code)
            .where(Entrance.building_id == b.id, Entrance.is_archived.is_(False))
            .order_by(Entrance.code)
        )
        labels = {
            level: label or {}
            for level, label in db.execute(
                select(Floor.level, Floor.label).where(
                    Floor.building_id == b.id, Floor.is_archived.is_(False)
                )
            )
        }
        levels = list(labels)
        buildings.append(
            PublicBuilding(
                code=b.code,
                name=b.name,
                entrances=list(entrances),
                floors=sorted(levels, reverse=True),
                floor_labels=labels,
                floor_counts=[
                    PublicFloor(level=lv)
                    for lv in sorted(per_building.get(b.code, set()), reverse=True)
                ],
            )
        )
    out["buildings"] = buildings
    out["show_prices"] = get_settings().public_show_prices and (
        p.public_price_total or p.public_price_per_m2
    )
    return out | project_covers(db, [p.id]).get(p.id, {})


@router.get(
    "/projects/{key}/floors/{level}", response_model=list[PublicUnit], dependencies=[Enabled]
)
def floor_units(key: str, level: int, db: Db, building: str | None = None) -> list[PublicUnit]:
    p = _project(db, key)
    q = _base().where(Project.id == p.id, Floor.level == level)
    if building:
        q = q.where(Building.code == building)
    return [_unit_out(r) for r in _rows(db, q.order_by(Building.code, Unit.code))]


@router.get("/units/{unit_id}", response_model=PublicUnit, dependencies=[Enabled])
def unit_detail(unit_id: uuid.UUID, db: Db) -> PublicUnit:
    rows = _rows(db, _base().where(Unit.id == unit_id))
    if not rows:
        raise NotFound("unit.not_found")
    return _unit_out(rows[0])


def _parse_ids(raw: list[str] | None) -> list[uuid.UUID]:
    out: list[uuid.UUID] = []
    for part in ",".join(raw or []).split(","):
        try:
            out.append(uuid.UUID(part.strip()))
        except ValueError:
            continue
    return out[:12]


@router.get("/units", response_model=UnitSearch, dependencies=[Enabled])
def search_units(
    db: Db,
    project: str | None = None,
    building: str | None = None,
    unit_type: UnitType | None = None,
    typology: str | None = None,
    floor: int | None = None,
    orientation: str | None = None,
    entrance: str | None = None,
    sort: Literal["area_asc", "area_desc", "price_asc", "price_desc"] | None = None,
    availability: Literal["available", "all"] | None = None,
    min_price: Annotated[Decimal | None, Query(ge=0)] = None,
    max_price: Annotated[Decimal | None, Query(ge=0)] = None,
    min_area: Annotated[Decimal | None, Query(ge=0)] = None,
    max_area: Annotated[Decimal | None, Query(ge=0)] = None,
    ids: Annotated[list[str] | None, Query(max_length=12)] = None,
    limit: Annotated[int, Query(ge=1, le=48)] = 12,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> UnitSearch:
    """Search the presentation catalog. Legacy available/all filters are status-neutral."""
    show = get_settings().public_show_prices
    q = _base()
    # ids: repeated (?ids=a&ids=b) or comma-separated (?ids=a,b), at most 12, UUIDs only.
    wanted = _parse_ids(ids)
    if wanted:
        q = q.where(Unit.id.in_(wanted))
    if project:
        q = q.where(or_(Project.code == project.upper(), Project.slug == project.lower()))
    if building:
        q = q.where(Building.code == building)
    if entrance:
        q = q.where(Entrance.code == entrance)
    if unit_type:
        q = q.where(Unit.unit_type == unit_type)
    if typology:
        q = q.where(Unit.typology == typology)
    if floor is not None:
        q = q.where(Floor.level == floor)
    if orientation:
        q = q.where(Unit.orientation == orientation)
    if show and (min_price is not None or max_price is not None):
        q = q.where(
            Project.public_price_total.is_(True),
            Unit.list_price.is_not(None),
        )
        if min_price is not None:
            q = q.where(Unit.list_price >= min_price)
        if max_price is not None:
            q = q.where(Unit.list_price <= max_price)
    if min_area is not None:
        q = q.where(Unit.gross_area >= min_area)
    if max_area is not None:
        q = q.where(Unit.gross_area <= max_area)
    order: list[Any] = []
    if sort in ("area_asc", "area_desc"):
        order.append(Unit.gross_area.asc() if sort == "area_asc" else Unit.gross_area.desc())
    if show and sort in ("price_asc", "price_desc"):
        q = q.where(Project.public_price_total.is_(True))
        order.append(
            Unit.list_price.asc().nulls_last()
            if sort == "price_asc"
            else Unit.list_price.desc().nulls_last()
        )
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    page = q.order_by(*order, Project.code, Floor.level, Unit.code).offset(offset).limit(limit)
    return UnitSearch(total=total, items=[_unit_out(r) for r in _rows(db, page)], show_prices=show)


class FinderOptions(BaseModel):
    typologies: list[str]
    orientations: list[str]


@router.get("/finder-options", response_model=FinderOptions, dependencies=[Enabled])
def finder_options(db: Db) -> FinderOptions:
    sub = (
        select(Unit.typology, Unit.orientation)
        .join(Building, Unit.building_id == Building.id)
        .join(Project, Building.project_id == Project.id)
        .where(
            Project.is_published.is_(True),
            Project.status.in_(_VISIBLE_PROJECTS),
            Unit.status != UnitStatus.BLOCKED,
            Unit.is_archived.is_(False),
        )
        .subquery()
    )
    typ = db.scalars(select(func.distinct(sub.c.typology)).where(sub.c.typology.is_not(None)))
    ori = db.scalars(select(func.distinct(sub.c.orientation)).where(sub.c.orientation.is_not(None)))
    return FinderOptions(typologies=sorted(typ), orientations=sorted(ori))


# ---------------------------------------------------------------------- inquiries


class InquiryIn(BaseModel):
    kind: Literal["INFORMATION", "VISIT", "CONTACT"]
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=32)
    message: str | None = Field(default=None, max_length=4000)
    unit_id: uuid.UUID | None = None
    project: str | None = Field(default=None, max_length=80)
    preferred_date: date | None = None
    preferred_slot: Literal["morning", "afternoon", "evening"] | None = None
    locale: Literal["sq", "en"] = "sq"
    consent: bool
    website: str | None = None  # honeypot


class InquiryOut(BaseModel):
    reference: str | None


@router.post(
    "/inquiries",
    response_model=InquiryOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Enabled],
)
def inquiry(body: InquiryIn, db: Db, request: Request) -> InquiryOut:
    """Anonymous contact / information / visit request -> Customer Requests module."""
    ratelimit.check(request, "inquiry")
    if body.website:
        return InquiryOut(reference=None)  # bot: accept silently, store nothing
    if not body.consent:
        raise DomainError("request.consent_required", status_code=422)
    if body.kind == "VISIT" and body.preferred_date is None:
        raise DomainError("request.date_required", status_code=422)
    project_id = _project(db, body.project).id if body.project else None
    req = requests.create(
        db,
        kind=RequestKind(body.kind),
        customer_id=None,
        actor_id=None,
        unit_id=body.unit_id,
        project_id=project_id,
        message=body.message,
        preferred_date=body.preferred_date,
        preferred_slot=body.preferred_slot,
        contact_name=body.name.strip(),
        contact_email=body.email,
        contact_phone=body.phone,
        consent=True,
        locale=body.locale,
    )
    return InquiryOut(reference=req.reference)
