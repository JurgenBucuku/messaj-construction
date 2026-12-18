"""Catalog & inventory: Company -> Project -> Building -> Entrance/Floor -> Unit, plus media."""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Area, Base, I18nText, Timestamps, UUIDPk, str_enum


class ProjectStatus(StrEnum):
    PLANNING = "PLANNING"
    IN_SALES = "IN_SALES"
    COMPLETED = "COMPLETED"
    ARCHIVED = "ARCHIVED"


class UnitStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    RESERVED = "RESERVED"
    CONTRACTED = "CONTRACTED"
    SOLD = "SOLD"
    BLOCKED = "BLOCKED"  # withheld by management, not for sale
    CLEARING = "CLEARING"  # allocated to a partner through a clearing/compensation agreement


class UnitType(StrEnum):
    APARTMENT = "APARTMENT"
    COMMERCIAL = "COMMERCIAL"
    PARKING = "PARKING"
    GARAGE = "GARAGE"
    STORAGE = "STORAGE"
    OTHER = "OTHER"


class MediaKind(StrEnum):
    RENDER = "RENDER"
    SECTION = "SECTION"
    GALLERY = "GALLERY"
    VIDEO = "VIDEO"
    FACADE_SVG = "FACADE_SVG"
    FLOOR_PLAN_SVG = "FLOOR_PLAN_SVG"
    UNIT_PLAN = "UNIT_PLAN"
    CAD = "CAD"
    CONTRACT = "CONTRACT"
    ATTACHMENT = "ATTACHMENT"


class Project(UUIDPk, Timestamps, Base):
    __tablename__ = "projects"
    __audited__ = True
    __table_args__ = (UniqueConstraint("company_id", "code"),)

    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    code: Mapped[str] = mapped_column(String(16))
    name: Mapped[I18nText]
    description: Mapped[I18nText | None]
    status: Mapped[ProjectStatus] = mapped_column(
        str_enum(ProjectStatus), default=ProjectStatus.PLANNING
    )
    city: Mapped[str | None] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(String(300))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    completion_label: Mapped[str | None] = mapped_column(String(32))  # e.g. "Q4 2027"
    video_url: Mapped[str | None] = mapped_column(String(500))
    # Public website (content managed in the ERP; draft projects are never published).
    slug: Mapped[str | None] = mapped_column(String(80), unique=True, default=None)
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    public_show_availability: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true")
    )
    public_price_total: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true")
    )
    public_price_per_m2: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true")
    )
    public_map: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    featured_order: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    amenities: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    # SEO titles/descriptions per language and the public project contact (CMS).
    public_meta: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)

    buildings: Mapped[list["Building"]] = relationship(back_populates="project")


class WebsiteContent(Timestamps, Base):
    __tablename__ = "website_content"
    __audited__ = True

    id: Mapped[str] = mapped_column(String(10), primary_key=True)
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Building(UUIDPk, Timestamps, Base):
    __tablename__ = "buildings"
    __audited__ = True
    __table_args__ = (UniqueConstraint("project_id", "code"),)

    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    code: Mapped[str] = mapped_column(String(16))
    name: Mapped[I18nText]
    floor_count: Mapped[int] = mapped_column(Integer, default=0)
    # Master data is never deleted: archived structure is hidden from listings and sales.
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    facade_media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("media_assets.id"))

    project: Mapped[Project] = relationship(back_populates="buildings")


class Entrance(UUIDPk, Timestamps, Base):
    __tablename__ = "entrances"
    __audited__ = True
    __table_args__ = (
        UniqueConstraint("building_id", "code"),
        UniqueConstraint("id", "building_id"),
    )

    building_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("buildings.id"), index=True)
    code: Mapped[str] = mapped_column(String(8))
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class Floor(UUIDPk, Timestamps, Base):
    __tablename__ = "floors"
    __audited__ = True
    __table_args__ = (
        UniqueConstraint("building_id", "level"),
        UniqueConstraint("id", "building_id"),
    )

    building_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("buildings.id"), index=True)
    level: Mapped[int] = mapped_column(Integer)  # 0 = ground, negative = basement
    label: Mapped[I18nText | None]
    plan_media_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("media_assets.id"))
    # Polygon id in the facade SVG used by the interactive selector.
    facade_shape_id: Mapped[str | None] = mapped_column(String(64))
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class Unit(UUIDPk, Timestamps, Base):
    __tablename__ = "units"
    __audited__ = True
    __table_args__ = (
        UniqueConstraint("building_id", "code"),
        ForeignKeyConstraint(
            ["floor_id", "building_id"],
            ["floors.id", "floors.building_id"],
            name="fk_units_floor_building",
        ),
        ForeignKeyConstraint(
            ["entrance_id", "building_id"],
            ["entrances.id", "entrances.building_id"],
            name="fk_units_entrance_building",
        ),
    )

    building_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("buildings.id"), index=True)
    floor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("floors.id"), index=True)
    entrance_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("entrances.id"))
    code: Mapped[str] = mapped_column(String(32))  # unique within building, e.g. "A-3.04"
    unit_type: Mapped[UnitType] = mapped_column(str_enum(UnitType), default=UnitType.APARTMENT)
    typology: Mapped[str | None] = mapped_column(String(16))  # "1+1", "2+1", ...
    net_area: Mapped[Decimal] = mapped_column(Area)
    gross_area: Mapped[Decimal] = mapped_column(Area)
    # Contractual / billable area used for pricing (FR-014). NULL -> gross_area.
    contract_area: Mapped[Decimal | None] = mapped_column(Area)
    orientation: Mapped[str | None] = mapped_column(String(16))
    list_price: Mapped[Decimal | None]
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    status: Mapped[UnitStatus] = mapped_column(
        str_enum(UnitStatus), default=UnitStatus.AVAILABLE, index=True
    )
    # Polygon id in the floor-plan SVG; links the SVG overlay to this row.
    plan_shape_id: Mapped[str | None] = mapped_column(String(64))
    notes: Mapped[str | None] = mapped_column(Text, default=None)  # imported inventory notes
    # Removal is an archive (only for units without commercial history), never a delete.
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # Set on the archived source units of a merge: the unit they were combined into.
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("units.id"), index=True, default=None
    )
    # Optimistic-lock counter, bumped on every change (see version_id_col).
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    __mapper_args__ = {"version_id_col": version}

    @property
    def billable_area(self) -> Decimal:
        return self.contract_area if self.contract_area is not None else self.gross_area


class MediaAsset(UUIDPk, Timestamps, Base):
    __tablename__ = "media_assets"

    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("projects.id"), index=True)
    kind: Mapped[MediaKind] = mapped_column(str_enum(MediaKind))
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    title: Mapped[I18nText | None]
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class ArchitecturalAsset(Timestamps, Base):
    __tablename__ = "architectural_assets"
    __audited__ = True
    __table_args__ = (CheckConstraint("lighting IN ('DAY','DUSK','NIGHT')", name="lighting"),)

    id: Mapped[uuid.UUID] = mapped_column(ForeignKey("media_assets.id"), primary_key=True)
    building_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("buildings.id"), index=True)
    entrance_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("entrances.id"))
    floor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("floors.id"))
    unit_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("units.id"))
    filename: Mapped[str] = mapped_column(String(200))
    width: Mapped[int | None]
    height: Mapped[int | None]
    version: Mapped[int]
    revision: Mapped[int]
    published: Mapped[bool]
    position: Mapped[int]
    polygons: Mapped[dict[str, Any]] = mapped_column(JSONB)
    page_count: Mapped[int | None] = mapped_column(Integer, default=None)
    # Web derivative -> its unchanged source document (e.g. SVG made from the architect's DWG/PDF).
    source_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("architectural_assets.id"), default=None
    )
    # DRAFT -> PENDING_REVIEW (architect submits) -> PUBLISHED | REJECTED; a published
    # version becomes SUPERSEDED when its approved replacement is published; ARCHIVED is a
    # controlled withdrawal (nothing is deleted).
    review_status: Mapped[str] = mapped_column(
        String(16), default="DRAFT", server_default=text("'DRAFT'")
    )
    review_note: Mapped[str | None] = mapped_column(String(500), default=None)
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), default=None)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), default=None)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Replacement of a published drawing: INHERITED (same dimensions, geometry copied),
    # REALIGNMENT_REQUIRED (dimensions changed) -> CONFIRMED by the architect on submit.
    alignment: Mapped[str | None] = mapped_column(String(24), default=None)
    # READY | CONVERSION_UNAVAILABLE | NEEDS_DERIVATIVE (source CAD kept unchanged).
    processing_status: Mapped[str] = mapped_column(
        String(24), default="READY", server_default=text("'READY'")
    )
    # Fictional staging drawing (seed), never presented as a verified architectural asset.
    illustrative: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # Document intent is distinct from the workflow's published/approved state.
    document_purpose: Mapped[str | None] = mapped_column(String(24))
    document_for_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("architectural_assets.id"), index=True
    )
    common_entrances: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    mapping_exclusions: Mapped[dict[str, str]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    view_key: Mapped[str] = mapped_column(String(48), default="default", server_default="default")
    # Facade renders only: the same camera at dusk or at night. Such a variant is a picture
    # only; the public site uses the floor zones of the DAY render of the same view.
    lighting: Mapped[str] = mapped_column(String(8), default="DAY", server_default="DAY")
    # Region UUIDs are independent of inventory UUIDs. Legacy polygons remain readable.
    regions: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    # Facade hover look chosen by the architect ({"color": "#rrggbb", "effect": ...}).
    # Null means the default look.
    style: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    # Line under a gallery picture's title on the public site ({"sq": ..., "en": ...});
    # the title itself is the media asset's title.
    caption: Mapped[I18nText | None]
    svg_original_sha256: Mapped[str | None] = mapped_column(String(64))
    technical_reviewer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_technical_revision: Mapped[int | None] = mapped_column(Integer)
