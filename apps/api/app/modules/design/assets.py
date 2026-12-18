"""Versioned architectural media and approved public geometry."""

import hashlib
import io
import math
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import quote
from xml.etree import ElementTree as ET

from botocore.exceptions import ClientError
from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from fastapi import APIRouter, Depends, Form, Request, UploadFile
from fastapi.responses import Response
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator
from sqlalchemy import ColumnElement, or_, select

from app.core import ratelimit, storage
from app.core.audit import record
from app.core.config import get_settings
from app.core.context import get_context
from app.core.errors import Conflict, DomainError, Forbidden, NotFound
from app.core.rbac import ROLE_PERMISSIONS, Permission, Role, has_permission
from app.core.security import (
    is_project_restricted,
    project_grants,
    require,
    require_project,
    require_unit,
    visible_units,
)
from app.models.audit import AuditEvent
from app.models.catalog import ArchitecturalAsset as Asset
from app.models.catalog import (
    Building,
    Entrance,
    Floor,
    MediaAsset,
    MediaKind,
    Project,
    Unit,
    UnitStatus,
)
from app.models.design import DesignRequest
from app.models.identity import ProjectGrant, User
from app.models.sales import Notification, NotificationChannel
from app.modules.common import Db
from app.modules.design import album, covers, geometry, pdf, pdf_render, svg_import, technical
from app.modules.documents.scanner import scan
from app.modules.public.router import Enabled, _project, unit_detail

# Serialize sanitized SVG with the default namespace (no "ns0:" prefixes).
ET.register_namespace("", "http://www.w3.org/2000/svg")

router = APIRouter(tags=["architectural-assets"])
Kind = Literal[
    "RENDER", "SECTION", "FLOOR_PLAN_SVG", "UNIT_PLAN", "GALLERY", "ATTACHMENT", "CAD", "VIDEO"
]
ViewKey = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,47}$")]
DocumentPurpose = Literal["TECHNICAL", "CONSTRUCTION", "CUSTOMER_RESTRICTED", "PUBLIC"]
TooltipMode = Literal["STANDARD", "CODE_ONLY"]
FacadeEffect = Literal["SPOTLIGHT", "GLOW", "FILL", "OUTLINE"]
DRAWING_KINDS = (MediaKind.RENDER, MediaKind.SECTION, MediaKind.FLOOR_PLAN_SVG, MediaKind.UNIT_PLAN)
PUBLIC_KINDS = (
    MediaKind.RENDER,
    MediaKind.SECTION,
    MediaKind.GALLERY,
    MediaKind.FLOOR_PLAN_SVG,
    MediaKind.UNIT_PLAN,
    MediaKind.VIDEO,
)
VIDEO_CODECS = (b"avc1", b"avc3", b"av01", b"vp09", b"hvc1")
TAGS = {
    "svg",
    "g",
    "path",
    "polygon",
    "polyline",
    "circle",
    "ellipse",
    "rect",
    "line",
    "title",
    "desc",
    # Labels (unit identifiers, rooms). Text content is inert: drawings are only ever shown
    # through <img>/<image>, never inlined, and no attribute may reference a URL.
    "text",
    "tspan",
}
ATTRS = set(
    (
        "viewBox width height x y x1 y1 x2 y2 cx cy r rx ry points d fill stroke "
        "stroke-width opacity fill-opacity stroke-opacity transform fill-rule "
        "stroke-dasharray stroke-linecap stroke-linejoin font-size font-family font-weight "
        "font-style text-anchor dominant-baseline letter-spacing"
    ).split()
)


def inspect_source(data: bytes, filename: str) -> tuple[bytes, str, int | None, int | None]:
    """Architectural source documents and video: stored byte-for-byte, never rendered."""
    name = filename.lower()
    if scan(data, "application/octet-stream").clean is False:
        raise DomainError("document.infected", 422)
    if name.endswith(".dwg") and re.fullmatch(rb"AC10\d\d", data[:6]):
        return data, "image/vnd.dwg", None, None
    if name.endswith(".dxf"):
        if data.startswith(b"AutoCAD Binary DXF"):
            return data, "image/vnd.dxf", None, None
        head = data[:4096].decode("ascii", errors="replace").split()
        if len(head) >= 2 and head[0] == "0" and head[1] == "SECTION":
            return data, "image/vnd.dxf", None, None
    if name.endswith(".mp4") and data[4:8] == b"ftyp":
        if not any(codec in data for codec in VIDEO_CODECS):
            raise DomainError("asset.video_codec", 415)
        return data, "video/mp4", None, None
    raise DomainError("document.invalid_type", 415)


def inspect_file(data: bytes) -> tuple[bytes, str, int | None, int | None]:
    try:
        if data.startswith(b"%PDF-"):
            if not scan(data, "application/pdf").clean:
                raise ValueError
            return data, "application/pdf", None, None
        if data.lstrip().startswith(b"<"):
            root = fromstring(data, forbid_dtd=True)
            ns = "{http://www.w3.org/2000/svg}"
            if root.tag != ns + "svg":
                raise ValueError
            for node in root.iter():
                if node.tag.removeprefix(ns) not in TAGS or node.tag not in {ns + t for t in TAGS}:
                    raise ValueError
                for key, value in node.attrib.items():
                    if key == "id" and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}", value):
                        continue
                    if (
                        key not in ATTRS
                        or not re.fullmatch(r"[a-zA-Z0-9.,# +%()-]+", value)
                        or "url" in value.lower()
                    ):
                        raise ValueError
            vx, vy, w, h = map(float, root.attrib["viewBox"].replace(",", " ").split())
            if not (math.isfinite(vx) and math.isfinite(vy) and 0 < w <= 32768 and 0 < h <= 32768):
                raise ValueError
            root.attrib.update(width=str(w), height=str(h))
            return ET.tostring(root), "image/svg+xml", max(1, round(w)), max(1, round(h))
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as im:
            w, h = im.size
            if w * h > 24000000:
                raise ValueError
            fmt = str(im.format)
            im.load()
            out = io.BytesIO()
            im.save(out, fmt)
            return out.getvalue(), Image.MIME[fmt], w, h
    except (
        DefusedXmlException,
        ValueError,
        OSError,
        KeyError,
        ET.ParseError,
        Image.DecompressionBombError,
    ) as exc:
        raise DomainError("document.invalid_type", 415) from exc


# Granular Architectural Studio permissions (app/core/rbac.py). The Architect owns assets and
# geometry; Sales Managers/Administrators with `publish` approve publication.
Viewer = Annotated[User, Depends(require(Permission.ASSETS_VIEW, project_scoped=True))]
Uploader = Annotated[User, Depends(require(Permission.ASSETS_UPLOAD, project_scoped=True))]
Mapper = Annotated[User, Depends(require(Permission.ASSETS_MAP, project_scoped=True))]
Submitter = Annotated[User, Depends(require(Permission.ASSETS_SUBMIT, project_scoped=True))]
Publisher = Annotated[User, Depends(require(Permission.ASSETS_PUBLISH, project_scoped=True))]
DirectPublisher = Annotated[
    User, Depends(require(Permission.ASSETS_PUBLISH_OWN, project_scoped=True))
]
Archiver = Annotated[User, Depends(require(Permission.ASSETS_ARCHIVE, project_scoped=True))]
FLOOR_TARGET_KINDS = (MediaKind.RENDER, MediaKind.SECTION)
MAPPED_KINDS = (*FLOOR_TARGET_KINDS, MediaKind.FLOOR_PLAN_SVG)
Lighting = Literal["DAY", "DUSK", "NIGHT"]


def lighting_variant(a: Asset) -> bool:
    """A dusk/night picture of a facade camera: it uses the zones of the DAY render."""
    return (a.lighting or "DAY") != "DAY"


def needs_zones(a: Asset, kind: MediaKind) -> bool:
    """A mapped drawing is published with its zones; a lighting variant has none of its own."""
    return kind in MAPPED_KINDS and not lighting_variant(a)


# A replacement of a published mapped drawing must have its geometry re-validated.
ALIGNMENT_CHECK = ("SAME_DIMENSIONS", "INHERITED", "REALIGNMENT_REQUIRED")
EDITABLE_STATES = ("DRAFT", "REJECTED", "PENDING_REVIEW")
# Photos and plans the Architect may publish in one step. Technical documents, CAD sources,
# construction documents and design-request revisions always go through a separate review.
DIRECT_PUBLISH_KINDS = (
    MediaKind.RENDER,
    MediaKind.SECTION,
    MediaKind.GALLERY,
    MediaKind.FLOOR_PLAN_SVG,
    MediaKind.UNIT_PLAN,
)


def scope(db: Db, building_id: uuid.UUID, user: User) -> Building:
    b = db.scalar(
        select(Building)
        .join(Project, Building.project_id == Project.id)
        .where(Building.id == building_id, Project.company_id == user.company_id)
        .with_for_update(of=Building)
    )
    if not b:
        raise NotFound("project.not_found")
    require_project(db, user, b.project_id)
    return b


@router.get("/architecture-permissions/publish")
def may_publish(user: Viewer) -> bool:
    return has_permission(user.role, Permission.ASSETS_PUBLISH)


def _published_predecessor(db: Db, asset: Asset, kind: MediaKind) -> Asset | None:
    live = [v for v in versions(db, asset, kind) if v.published and v.id != asset.id]
    return max(live, key=lambda v: v.version) if live else None


def _notify(
    db: Db, recipients: set[uuid.UUID], kind: str, asset: Asset, m: MediaAsset, **extra: Any
) -> None:
    project = db.get(Project, m.project_id) if m.project_id else None
    for uid in recipients:
        db.add(
            Notification(
                user_id=uid,
                channel=NotificationChannel.IN_APP,
                kind=kind,
                dedupe_key=f"{kind}:{asset.id}:{asset.revision}:{uid}"[:200],
                payload={
                    "asset_id": str(asset.id),
                    "filename": asset.filename,
                    "asset_kind": m.kind.value,
                    "version": asset.version,
                    "project_id": str(m.project_id) if m.project_id else None,
                    "project_code": project.code if project else None,
                    **extra,
                },
            )
        )


def _publishers(db: Db, company_id: uuid.UUID, project_id: uuid.UUID) -> set[uuid.UUID]:
    roles = [r for r, perms in ROLE_PERMISSIONS.items() if Permission.ASSETS_PUBLISH in perms]
    users = db.scalars(
        select(User).where(
            User.company_id == company_id, User.role.in_(roles), User.is_active.is_(True)
        )
    )
    return {
        user.id
        for user in users
        if not is_project_restricted(user)
        or db.scalar(project_grants(user).where(ProjectGrant.project_id == project_id)) is not None
    }


def versions(db: Db, asset: Asset, kind: MediaKind) -> list[Asset]:
    query = (
        select(Asset)
        .join(MediaAsset)
        .where(
            Asset.building_id == asset.building_id,
            Asset.entrance_id == asset.entrance_id,
            Asset.floor_id == asset.floor_id,
            Asset.unit_id == asset.unit_id,
            Asset.view_key == asset.view_key,
            Asset.lighting == asset.lighting,
            MediaAsset.kind == kind,
        )
    )
    if kind == MediaKind.ATTACHMENT:
        query = query.where(
            Asset.document_for_id == asset.document_for_id,
            Asset.document_purpose == asset.document_purpose,
        )
    return list(db.scalars(query))


@router.post("/architecture", status_code=201)
def upload(
    db: Db,
    user: Uploader,
    file: UploadFile,
    building_id: Annotated[uuid.UUID, Form()],
    kind: Annotated[Kind, Form()],
    entrance: Annotated[str, Form()] = "",
    floor_id: Annotated[uuid.UUID | None, Form()] = None,
    unit_id: Annotated[uuid.UUID | None, Form()] = None,
    source_asset_id: Annotated[uuid.UUID | None, Form()] = None,
    document_purpose: Annotated[DocumentPurpose | None, Form()] = None,
    document_for_id: Annotated[uuid.UUID | None, Form()] = None,
    common_entrances: Annotated[bool, Form()] = False,
    view_key: Annotated[str, Form(pattern=r"^[a-z0-9][a-z0-9-]{0,47}$")] = "default",
    lighting: Annotated[Lighting, Form()] = "DAY",
) -> dict[str, Any]:
    b = scope(db, building_id, user)
    ent = (
        db.scalar(select(Entrance).where(Entrance.building_id == b.id, Entrance.code == entrance))
        if entrance
        else None
    )
    floor = db.get(Floor, floor_id) if floor_id else None
    unit = db.get(Unit, unit_id) if unit_id else None
    if document_for_id is not None:
        target, target_media = _asset(db, document_for_id)
        if (
            kind != MediaKind.ATTACHMENT
            or target.building_id != b.id
            or target_media.kind not in DRAWING_KINDS
            or (floor_id is not None and target.floor_id != floor_id)
            or (unit_id is not None and target.unit_id != unit_id)
            or (entrance and (ent is None or ent.id != target.entrance_id))
        ):
            raise DomainError("asset.mapping", 422)
        floor_id, unit_id = target.floor_id, target.unit_id
        floor = db.get(Floor, floor_id) if floor_id else None
        unit = db.get(Unit, unit_id) if unit_id else None
        ent = db.get(Entrance, target.entrance_id) if target.entrance_id else None
    if kind == MediaKind.UNIT_PLAN and not entrance and unit and unit.entrance_id:
        ent = db.get(Entrance, unit.entrance_id)
    if (
        (entrance and not ent)
        or b.is_archived
        or (ent is not None and ent.is_archived)
        or (floor is not None and floor.is_archived)
        or (unit is not None and unit.is_archived)
        or (floor_id and (not floor or floor.building_id != b.id))
        or (
            unit_id
            and (
                not unit
                or unit.building_id != b.id
                or unit.floor_id != floor_id
                or (ent and unit.entrance_id != ent.id)
            )
        )
        or (kind == "UNIT_PLAN" and not unit_id)
        or (unit_id and kind not in ("UNIT_PLAN", "ATTACHMENT"))
        or (kind in ("FLOOR_PLAN_SVG", "UNIT_PLAN") and not floor_id)
        or (kind in ("RENDER", "SECTION", "GALLERY", "VIDEO") and (floor_id or unit_id))
        or (common_entrances and (ent is not None or kind not in MAPPED_KINDS))
        # Dusk/night: the same camera as a facade render or a gallery picture (street view),
        # never a drawing to map.
        or (lighting != "DAY" and kind not in (MediaKind.RENDER, MediaKind.GALLERY))
    ):
        raise DomainError("asset.mapping", 422)
    source = db.get(Asset, source_asset_id) if source_asset_id else None
    if source_asset_id and (
        not source
        or source.building_id != b.id
        or (source.entrance_id is not None and (ent is None or source.entrance_id != ent.id))
        or (source.floor_id is not None and source.floor_id != floor_id)
        or (source.unit_id is not None and source.unit_id != unit_id)
    ):
        raise DomainError("asset.mapping", 422)
    settings = get_settings()
    limit = settings.asset_max_bytes.get(kind, settings.document_max_bytes)
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise DomainError("document.too_large", 413)
    name = Path(file.filename or "asset").name[:200]
    original = data
    converted_pdf: bytes | None = None  # the album/plot PDF behind an image drawing
    if kind in ("CAD", "VIDEO"):
        data, mime, w, h = inspect_source(data, name)
    else:
        if kind in (MediaKind.UNIT_PLAN, MediaKind.FLOOR_PLAN_SVG) and data.startswith(b"%PDF-"):
            converted_pdf = data
            # A sales-album page or a plotted plan: kept as an image, photos included (an SVG
            # with embedded photos stays refused). The PDF passes the document scan first.
            inspect_file(data)
            try:
                data = pdf_render.drawing_image(data, crop=kind == MediaKind.FLOOR_PLAN_SVG)
            except pdf_render.PdfRenderError as exc:
                raise DomainError("document.invalid_type", 415) from exc
            name = f"{Path(name).stem[:190]}.webp"
        data, mime, w, h = inspect_file(data)
    if kind == MediaKind.ATTACHMENT or mime == "application/pdf":
        document_purpose = document_purpose or "TECHNICAL"
        if document_purpose == "PUBLIC" and (
            mime != "application/pdf" or (kind == MediaKind.ATTACHMENT and document_for_id is None)
        ):
            raise DomainError("asset.document_purpose", 422)
        if document_purpose == "CUSTOMER_RESTRICTED" and unit_id is None:
            raise DomainError("asset.document_purpose", 422)
    elif document_purpose is not None and kind not in DRAWING_KINDS:
        raise DomainError("asset.document_purpose", 422)
    else:
        document_purpose = None
    if not w and kind not in ("ATTACHMENT", "UNIT_PLAN", "CAD", "VIDEO"):
        raise DomainError("document.invalid_type", 415)
    uid = uuid.uuid4()
    # Separate namespaces: unchanged architectural sources vs web-compatible media.
    space = "architecture-source" if kind in ("CAD", "ATTACHMENT") else "architecture"
    key = f"{space}/{b.project_id}/{uid}"
    media = MediaAsset(
        id=uid,
        project_id=b.project_id,
        kind=MediaKind(kind),
        storage_key=key,
        content_type=mime,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        uploaded_by=user.id,
    )
    asset = Asset(
        id=uid,
        building_id=b.id,
        entrance_id=ent.id if ent else None,
        floor_id=floor_id,
        unit_id=unit_id,
        filename=name,
        width=w,
        height=h,
        polygons={},
        revision=1,
        published=False,
        position=0,
        page_count=pdf.page_count(data) if mime == "application/pdf" else None,
        source_asset_id=source.id if source else None,
        document_purpose=document_purpose,
        document_for_id=document_for_id,
        common_entrances=common_entrances,
        view_key=view_key,
        lighting=lighting,
        svg_original_sha256=hashlib.sha256(original).hexdigest()
        if mime == "image/svg+xml"
        else None,
        review_status="DRAFT",
        # No CAD converter is configured: keep the source and ask for an SVG/PDF derivative.
        processing_status="CONVERSION_UNAVAILABLE" if kind == "CAD" else "READY",
    )
    lineage = versions(db, asset, media.kind)
    for previous in lineage:
        if (
            previous.review_status == "DRAFT"
            and previous.filename == name
            and previous.source_asset_id == asset.source_asset_id
            and previous.common_entrances == common_entrances
            and (prior_media := db.get(MediaAsset, previous.id)) is not None
            and prior_media.sha256 == media.sha256
        ):
            return describe(previous, prior_media)
    asset.version = 1 + max((v.version for v in lineage), default=0)
    if needs_zones(asset, media.kind):
        # Coordinates are never reused silently: same dimensions may inherit the published
        # geometry explicitly; changed dimensions require the polygons to be redrawn.
        live = _published_predecessor(db, asset, media.kind)
        if live:
            same = (live.width, live.height) == (w, h)
            asset.alignment = "SAME_DIMENSIONS" if same else "REALIGNMENT_REQUIRED"
    storage.put_object(key, data, mime)
    if asset.svg_original_sha256:
        storage.put_object(svg_original_key(b.project_id, uid), original, "image/svg+xml")
    if converted_pdf is not None:
        # Kept privately: the vector page is the source of the album key plan (auto-mapping).
        storage.put_object(pdf_original_key(b.project_id, uid), converted_pdf, "application/pdf")
    db.add(media)
    db.flush()
    db.add(asset)
    db.commit()
    return {
        "id": uid,
        "version": asset.version,
        "processing_status": asset.processing_status,
        "content_type": mime,
        "alignment": asset.alignment,
    }


def svg_original_key(project_id: uuid.UUID, asset_id: uuid.UUID) -> str:
    return f"architecture-source/{project_id}/{asset_id}.original.svg"


def pdf_original_key(project_id: uuid.UUID, asset_id: uuid.UUID) -> str:
    return f"architecture-source/{project_id}/{asset_id}.original.pdf"


def describe(a: Asset, m: MediaAsset) -> dict[str, Any]:
    return dict(
        id=a.id,
        kind=m.kind,
        building_id=a.building_id,
        entrance_id=a.entrance_id,
        floor_id=a.floor_id,
        unit_id=a.unit_id,
        filename=a.filename,
        width=a.width,
        height=a.height,
        version=a.version,
        revision=a.revision,
        published=a.published,
        position=a.position,
        polygons=a.polygons,
        regions=a.regions,
        style=a.style,
        view_key=a.view_key,
        lighting=a.lighting,
        title=m.title,
        caption=a.caption,
        illustrative=a.illustrative,
        review_status=a.review_status,
        review_note=a.review_note,
        submitted_by=a.submitted_by,
        submitted_at=a.submitted_at,
        reviewed_by=a.reviewed_by,
        reviewed_at=a.reviewed_at,
        alignment=a.alignment,
        processing_status=a.processing_status,
        page_count=a.page_count,
        source_asset_id=a.source_asset_id,
        document_purpose=a.document_purpose,
        document_for_id=a.document_for_id,
        common_entrances=a.common_entrances,
        mapping_exclusions=a.mapping_exclusions,
        technical_reviewer_id=a.technical_reviewer_id,
        approved_technical_revision=a.approved_technical_revision,
        svg_original_sha256=a.svg_original_sha256,
        size_bytes=m.size_bytes,
        sha256=m.sha256,
        uploaded_by=m.uploaded_by,
        created_at=a.created_at,
    )


@router.get("/architecture/{project_id}")
def drafts(project_id: uuid.UUID, db: Db, user: Viewer) -> list[dict[str, Any]]:
    if user.role == Role.SITE_ARCHITECT:
        raise NotFound("project.not_found")
    require_project(db, user, project_id)
    rows = db.execute(
        select(Asset, MediaAsset)
        .join(MediaAsset)
        .join(Project)
        .where(Project.id == project_id, Project.company_id == user.company_id)
        .order_by(Asset.created_at.desc())
    )
    return [
        describe(a, m)
        | {
            "entrance_code": db.scalar(select(Entrance.code).where(Entrance.id == a.entrance_id))
            if a.entrance_id
            else None
        }
        for a, m in rows
    ]


_PUBLIC_POINTS: TypeAdapter[geometry.Ring] = TypeAdapter(geometry.Points)


class Region(BaseModel):
    target_id: uuid.UUID | None
    points: geometry.Points
    tooltip_mode: TooltipMode | None = None


class FacadeStyle(BaseModel):
    """How a hovered facade floor looks: colour plus effect (spotlight, glow, fill, outline)."""

    model_config = ConfigDict(extra="forbid")
    color: Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
    effect: FacadeEffect = "SPOTLIGHT"


class Geometry(BaseModel):
    revision: int
    polygons: dict[uuid.UUID, geometry.Points] | None = Field(default=None, max_length=500)
    regions: dict[uuid.UUID, Region] | None = Field(default=None, max_length=500)
    position: int = Field(default=0, ge=0, le=10000)
    publish: bool = False
    style: FacadeStyle | None = None  # facade views only; omitted = unchanged

    @model_validator(mode="after")
    def single_representation(self) -> "Geometry":
        if (self.regions is None) == (self.polygons is None):
            raise ValueError("Supply regions or legacy polygons")
        return self

    def records(self) -> dict[str, Any]:
        if self.regions is not None:
            return {
                str(key): region.model_dump(mode="json", exclude_unset=True)
                for key, region in self.regions.items()
            }
        return legacy_regions({str(key): points for key, points in (self.polygons or {}).items()})


def legacy_regions(polygons: dict[str, Any]) -> dict[str, Any]:
    return {key: {"target_id": key, "points": points} for key, points in polygons.items()}


def asset_regions(a: Asset) -> dict[str, Any]:
    return a.regions if isinstance(a.regions, dict) else legacy_regions(a.polygons or {})


def project_regions(regions: dict[str, Any]) -> dict[str, Any]:
    polygons: dict[str, Any] = {}
    for entry in regions.values():
        if entry["target_id"] is not None:
            polygons.setdefault(entry["target_id"], entry["points"])
    return polygons


def _geometry_target(db: Db, asset: Asset, kind: MediaKind, key: uuid.UUID) -> Floor | Unit | None:
    if kind not in MAPPED_KINDS:
        return None
    target = db.get(Floor, key) if kind in FLOOR_TARGET_KINDS else db.get(Unit, key)
    if not target or target.building_id != asset.building_id or target.is_archived:
        return None
    if isinstance(target, Unit) and (
        target.floor_id != asset.floor_id
        or (asset.entrance_id and target.entrance_id != asset.entrance_id)
    ):
        return None
    return target


def _geometry_issues(
    db: Db, asset: Asset, kind: MediaKind, regions: dict[str, Any]
) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    if len(regions) > 500:
        return [{"problem": "complexity"}]
    if regions and (kind not in MAPPED_KINDS or lighting_variant(asset)):
        return [{"problem": "target_context"}]
    valid: list[tuple[str, geometry.Ring]] = []
    total_vertices = 0
    for key, entry in regions.items():
        if not isinstance(entry, dict):
            issues.append({"region": key, "problem": "coordinates"})
            continue
        target_id = entry.get("target_id")
        try:
            target = (
                _geometry_target(db, asset, kind, uuid.UUID(target_id))
                if target_id is not None
                else None
            )
            ring = _PUBLIC_POINTS.validate_python(entry.get("points"))
        except (ValueError, TypeError, AttributeError):
            issues.append({"region": key, "problem": "coordinates"})
            continue
        problem = (
            "target_context"
            if target_id is not None and target is None
            else geometry.ring_problem(ring)
        )
        if problem:
            issues.append({"region": key, "problem": problem})
        elif target_id is not None:
            valid.append((key, ring))
        total_vertices += len(ring)
    if total_vertices > geometry.MAX_VERTICES:
        return [*issues, {"problem": "complexity"}]
    for i, (key, ring) in enumerate(valid):
        for other, candidate in valid[i + 1 :]:
            if geometry.interior_overlap(ring, candidate):
                issues.append({"region": key, "other_region": other, "problem": "overlap"})
                if len(issues) >= 50:
                    return issues
    return issues


def check_geometry(db: Db, asset: Asset, kind: MediaKind, regions: dict[str, Any]) -> None:
    issues = _geometry_issues(db, asset, kind, regions)
    if issues:
        raise DomainError(
            "asset.mapping", 422, details={"asset_id": str(asset.id), "issues": issues}
        )


def expected_mapping(db: Db, a: Asset, kind: MediaKind) -> dict[str, str]:
    if lighting_variant(a):
        return {}  # dusk/night pictures reuse the zones of the DAY render
    if kind in FLOOR_TARGET_KINDS:
        q = select(Floor.id, Floor.level).where(Floor.building_id == a.building_id)
        if a.entrance_id:
            q = q.where(
                Floor.id.in_(select(Unit.floor_id).where(Unit.entrance_id == a.entrance_id))
            )
        return {str(key): str(label) for key, label in db.execute(q)}
    if kind == MediaKind.FLOOR_PLAN_SVG:
        unit_query = select(Unit.id, Unit.code).where(
            Unit.building_id == a.building_id,
            Unit.floor_id == a.floor_id,
            Unit.is_archived.is_(False),  # archived (e.g. merged) units need no polygon
        )
        if a.entrance_id:
            unit_query = unit_query.where(Unit.entrance_id == a.entrance_id)
        return {str(key): label for key, label in db.execute(unit_query)}
    return {}


def mapping_coverage(
    db: Db, a: Asset, kind: MediaKind, regions: dict[str, Any] | None = None
) -> dict[str, Any]:
    regions = asset_regions(a) if regions is None else regions
    expected = expected_mapping(db, a, kind)
    issues = _geometry_issues(db, a, kind, regions)
    excluded = a.mapping_exclusions
    mapped = set()
    for key, entry in regions.items():
        target = entry.get("target_id") if isinstance(entry, dict) else None
        if target is None:
            issues.append({"region": key, "problem": "unmapped_region"})
        elif target not in expected:
            issues.append({"region": key, "problem": "outside_view"})
        else:
            mapped.add(target)
    missing = expected.keys() - mapped - excluded.keys()
    return {
        "asset_id": str(a.id),
        "expected": expected,
        "mapped": sorted(mapped),
        "missing": sorted(missing),
        "exclusions": excluded,
        "issues": issues,
        "ready": not missing and not issues,
    }


@router.get("/architecture/{asset_id}/coverage")
def coverage(asset_id: uuid.UUID, db: Db, user: Viewer) -> dict[str, Any]:
    a, m = _asset(db, asset_id)
    project = _read_scope(db, a.building_id, user, unit_id=a.unit_id)
    require_project(db, user, project.id)
    if user.role == Role.SITE_ARCHITECT:
        raise NotFound("project.not_found")
    return mapping_coverage(db, a, m.kind)


@router.post("/architecture/{asset_id}/validate-geometry")
def validate_geometry(asset_id: uuid.UUID, body: Geometry, db: Db, user: Mapper) -> dict[str, Any]:
    a, m = _asset(db, asset_id)
    project = _read_scope(db, a.building_id, user, unit_id=a.unit_id)
    require_project(db, user, project.id)
    if body.revision != a.revision:
        raise Conflict("asset.version")
    return mapping_coverage(db, a, m.kind, body.records())


@router.get("/architecture/{asset_id}/svg-import")
def preview_svg_import(asset_id: uuid.UUID, db: Db, user: Mapper) -> dict[str, Any]:
    a, m = _asset(db, asset_id)
    project = _read_scope(db, a.building_id, user, unit_id=a.unit_id)
    require_project(db, user, project.id)
    if (
        a.published
        or a.review_status not in EDITABLE_STATES
        or m.kind not in MAPPED_KINDS
        or m.content_type != "image/svg+xml"
    ):
        raise DomainError("asset.svg_import", 422)
    return {
        "revision": a.revision,
        "proposals": svg_import.proposals(
            storage.get_object(m.storage_key), expected_mapping(db, a, m.kind)
        ),
    }


def _album_sources(db: Db, a: Asset) -> list[tuple[Asset, str]]:
    """Sales-album pages of the floor's units, as (asset, storage key of the PDF).

    A PDF attachment is read as is; a unit plan converted from a PDF keeps its original PDF.
    """
    rows = db.execute(
        select(Asset, MediaAsset)
        .join(MediaAsset, MediaAsset.id == Asset.id)
        .where(
            Asset.building_id == a.building_id,
            Asset.floor_id == a.floor_id,
            Asset.id != a.id,
            or_(
                MediaAsset.content_type == "application/pdf",
                (MediaAsset.kind == MediaKind.UNIT_PLAN)
                & (MediaAsset.content_type == "image/webp"),
            ),
            Asset.review_status.not_in(("ARCHIVED", "SUPERSEDED")),
        )
        .order_by(Asset.unit_id.is_(None), Asset.filename)
        .limit(20)
    ).tuples()
    building = db.get(Building, a.building_id)
    project_id = building.project_id if building else None
    return [
        (
            asset,
            media.storage_key
            if media.content_type == "application/pdf"
            else pdf_original_key(project_id, asset.id)
            if project_id
            else "",
        )
        for asset, media in rows
    ]


def _album_proposals(
    db: Db, a: Asset, m: MediaAsset, source_id: uuid.UUID | None = None
) -> tuple[Asset, dict[str, Any]] | None:
    """Proposals from the first album page of the floor that has a usable key plan."""
    sources = _album_sources(db, a)
    if source_id is not None:
        sources = [s for s in sources if s[0].id == source_id]
    drawing = storage.get_object(m.storage_key)
    expected = expected_mapping(db, a, m.kind)
    for source, key in sources[:5]:
        try:
            page = storage.get_object(key)
        except (KeyError, ClientError):
            continue  # an image unit plan uploaded as an image: no PDF behind it
        try:
            result = album.proposals(page, drawing, m.content_type, expected)
        except (album.AlbumError, pdf_render.PdfRenderError, pdf.UnsupportedDrawing):
            continue
        return source, result
    return None


@router.get("/architecture/{asset_id}/album-proposals")
def preview_album_proposals(
    asset_id: uuid.UUID, db: Db, user: Mapper, source: uuid.UUID | None = None
) -> dict[str, Any]:
    """Unit polygons proposed from the key plan of the floor's sales-album pages (no save)."""
    a, m = _asset(db, asset_id)
    project = _read_scope(db, a.building_id, user, unit_id=a.unit_id)
    require_project(db, user, project.id)
    if a.published or a.review_status not in EDITABLE_STATES or m.kind != MediaKind.FLOOR_PLAN_SVG:
        raise DomainError("asset.album_source", 422)
    found = _album_proposals(db, a, m, source)
    if found is None:
        raise DomainError("asset.album_source", 422)
    src, result = found
    return {"revision": a.revision, "source": {"id": src.id, "filename": src.filename}} | result


class AutoMapIn(BaseModel):
    overwrite: bool = False  # also replace polygons already drawn on a draft


def _project_plans(db: Db, project_id: uuid.UUID) -> list[tuple[Asset, MediaAsset]]:
    return list(
        db.execute(
            select(Asset, MediaAsset)
            .join(MediaAsset, MediaAsset.id == Asset.id)
            .join(Building, Building.id == Asset.building_id)
            .where(
                Building.project_id == project_id,
                MediaAsset.kind == MediaKind.FLOOR_PLAN_SVG,
                Asset.published.is_(False),
                Asset.review_status.in_(EDITABLE_STATES),
                *_asset_hierarchy(),
            )
            .order_by(Building.code, Asset.floor_id, Asset.view_key)
        ).tuples()
    )


def _plan_row(db: Db, a: Asset, status: str, **extra: Any) -> dict[str, Any]:
    building = db.get(Building, a.building_id)
    floor = db.get(Floor, a.floor_id) if a.floor_id else None
    return {
        "asset_id": a.id,
        "filename": a.filename,
        "building_id": a.building_id,
        "floor_id": a.floor_id,
        "building": building.code if building else None,
        "floor_level": floor.level if floor else None,
        "floor_label": floor.label if floor else None,
        "view_key": a.view_key,
        "status": status,
    } | extra


@router.post("/projects/{project_id}/architecture/auto-map")
def auto_map_project(
    project_id: uuid.UUID, db: Db, user: Mapper, body: AutoMapIn | None = None
) -> dict[str, Any]:
    """Draw the unit polygons of every draft floor plan from the sales-album key plans.

    Saved on the drafts only (revision + 1, audited); the architect reviews and publishes.
    """
    require_project(db, user, project_id)
    body = body or AutoMapIn()
    rows = []
    for a, m in _project_plans(db, project_id):
        scope(db, a.building_id, user)
        if asset_regions(a) and not body.overwrite:
            rows.append(_plan_row(db, a, "has_regions"))
            continue
        status, extra = map_from_album(db, a, m)
        rows.append(_plan_row(db, a, status, **extra))
    db.commit()
    return {"plans": rows}


def map_from_album(db: Db, a: Asset, m: MediaAsset) -> tuple[str, dict[str, Any]]:
    """Save the album polygons on a draft floor plan (no commit): status and report fields."""
    found = _album_proposals(db, a, m)
    if found is None:
        return "no_album", {}
    source, result = found
    regions = {
        str(uuid.uuid4()): {"target_id": p["target_id"], "points": p["points"]}
        for p in result["proposals"]
        if p.get("target_id")
    }
    try:
        check_geometry(db, a, m.kind, regions)
    except DomainError:
        return "invalid", {"source": source.filename}
    a.regions = regions
    a.polygons = project_regions(regions)
    a.revision += 1
    if a.review_status == "PENDING_REVIEW":
        a.review_status = "DRAFT"
    record(db, "asset_auto_map", a, after={"source": str(source.id), "regions": len(regions)})
    coverage = mapping_coverage(db, a, m.kind)
    return "mapped", {
        "source": source.filename,
        "mapped": len(coverage["mapped"]),
        "expected": len(coverage["expected"]),
        "missing": len(coverage["missing"]),
        "ready": coverage["ready"],
        "unmatched": result["unmatched"],
    }


@router.post("/projects/{project_id}/architecture/publish-ready")
def publish_ready_project(project_id: uuid.UUID, db: Db, user: DirectPublisher) -> dict[str, Any]:
    """Publish every draft floor plan whose polygons cover all its units without issues."""
    require_project(db, user, project_id)
    rows = []
    for a, m in _project_plans(db, project_id):
        scope(db, a.building_id, user)
        if not asset_regions(a) or not mapping_coverage(db, a, m.kind)["ready"]:
            rows.append(_plan_row(db, a, "not_ready"))
            continue
        try:
            _publish(db, a.id, user, ApproveIn(), direct=True)
        except DomainError as exc:
            db.rollback()
            rows.append(_plan_row(db, a, "refused", code=exc.code))
            continue
        rows.append(_plan_row(db, a, "published"))
    return {"plans": rows}


@router.put("/architecture/{asset_id}")
def save(asset_id: uuid.UUID, body: Geometry, db: Db, user: Viewer) -> dict[str, Any]:
    """Save draft geometry. Publication only happens through review (submit -> approve)."""
    asset, media = _asset(db, asset_id)
    scope(db, asset.building_id, user)
    db.refresh(asset)
    needed = Permission.ASSETS_MAP if media.kind in MAPPED_KINDS else Permission.ASSETS_EDIT
    if not has_permission(user.role, needed):
        raise Forbidden("auth.forbidden")
    if body.publish:
        raise Forbidden("asset.review_required")
    if (
        asset.revision != body.revision
        or asset.published
        or asset.review_status not in EDITABLE_STATES
    ):
        raise Conflict("asset.version")
    if body.regions is None and asset.regions is not None:
        raise Conflict("asset.version")
    regions = body.records()
    check_geometry(db, asset, media.kind, regions)
    if body.style is not None and media.kind not in FLOOR_TARGET_KINDS:
        raise DomainError("asset.mapping", 422)
    if asset.review_status == "PENDING_REVIEW":
        asset.review_status = "DRAFT"  # changed after submission: withdrawn from review
    asset.regions = regions if body.regions is not None else None
    asset.polygons = project_regions(regions)
    asset.position = body.position
    if body.style is not None:
        asset.style = body.style.model_dump(mode="json")
    asset.revision += 1
    db.commit()
    return describe(asset, media)


class AssetOrder(BaseModel):
    revision: int
    position: int = Field(ge=0, le=10000)


@router.patch("/architecture/{asset_id}/position")
def reorder(asset_id: uuid.UUID, body: AssetOrder, db: Db, user: Publisher) -> dict[str, Any]:
    asset, media = _asset(db, asset_id)
    scope(db, asset.building_id, user)
    if asset.revision != body.revision or media.kind != MediaKind.GALLERY:
        raise Conflict("asset.version")
    asset.position = body.position
    asset.revision += 1
    db.commit()
    return describe(asset, media)


class StyleIn(BaseModel):
    revision: int
    style: FacadeStyle


@router.patch("/architecture/{asset_id}/style")
def restyle(asset_id: uuid.UUID, body: StyleIn, db: Db, user: DirectPublisher) -> dict[str, Any]:
    """Change the hover look of a facade, also while it is published (no new version needed).

    Colour and effect are presentation only, so those who may publish their own photos and
    plans can change them without a second review.
    """
    asset, media = _asset(db, asset_id)
    scope(db, asset.building_id, user)
    db.refresh(asset)
    if media.kind not in FLOOR_TARGET_KINDS:
        raise DomainError("asset.mapping", 422)
    if asset.revision != body.revision or asset.review_status not in (
        *EDITABLE_STATES,
        "PUBLISHED",
    ):
        raise Conflict("asset.version")
    asset.style = body.style.model_dump(mode="json")
    asset.revision += 1
    db.commit()
    return describe(asset, media)


class Words(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    sq: str = Field(min_length=1, max_length=80)
    en: str = Field(min_length=1, max_length=80)


class CaptionIn(BaseModel):
    revision: int
    title: Words | None = None
    caption: Words | None = None


@router.patch("/architecture/{asset_id}/caption")
def recaption(asset_id: uuid.UUID, body: CaptionIn, db: Db, user: Publisher) -> dict[str, Any]:
    """Name a gallery picture for the public street view (title and the line under it), in
    both languages. Like the gallery order, it changes while published, with no new version."""
    asset, media = _asset(db, asset_id)
    scope(db, asset.building_id, user)
    db.refresh(asset)
    if media.kind != MediaKind.GALLERY:
        raise DomainError("asset.mapping", 422)
    if asset.revision != body.revision or asset.review_status not in (
        *EDITABLE_STATES,
        "PUBLISHED",
    ):
        raise Conflict("asset.version")
    media.title = body.title.model_dump() if body.title else None
    asset.caption = body.caption.model_dump() if body.caption else None
    asset.revision += 1
    db.commit()
    return describe(asset, media)


@router.post("/architecture/{asset_id}/cover")
def make_cover(asset_id: uuid.UUID, db: Db, user: Publisher) -> dict[str, Any]:
    """Use a published gallery image as the project cover (ERP and public site)."""
    asset, media = _asset(db, asset_id)
    scope(db, asset.building_id, user)
    covers.set_cover(db, asset, media)
    return describe(asset, media)


def content(m: MediaAsset, a: Asset, *, public: bool = False) -> Response:
    return Response(
        storage.get_object(m.storage_key),
        media_type=m.content_type,
        headers={
            "Content-Disposition": (
                "attachment" if m.content_type == "application/pdf" else "inline"
            )
            + f"; filename*=UTF-8''{quote(a.filename, safe='')}",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            # A withdrawn drawing must be reauthorized on the next request.
            "Cache-Control": "no-store" if public else "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


class ReviewIn(BaseModel):
    note: str = Field(default="", max_length=500)


class SubmitIn(BaseModel):
    note: str = Field(default="", max_length=500)
    technical_reviewer_id: uuid.UUID | None = None
    # Required for a replacement of a published mapped drawing: the architect confirms every
    # polygon was checked against the new source.
    confirm_alignment: bool = False


class ApproveIn(BaseModel):
    revision: int | None = None
    note: str = Field(default="", max_length=500)
    exclusions: dict[uuid.UUID, Annotated[str, Field(min_length=3, max_length=200)]] | None = Field(
        default=None, max_length=500
    )
    confirm_alignment: bool = False  # only used by the one-step publication


@router.post("/architecture/{asset_id}/submit")
def submit_for_review(
    asset_id: uuid.UUID, db: Db, user: Submitter, body: SubmitIn | None = None
) -> dict[str, Any]:
    """Architect hands a draft (with its polygons) to the publishers for review."""
    body = body or SubmitIn()
    a, m = _asset(db, asset_id)
    building = scope(db, a.building_id, user)
    db.refresh(a)
    if a.published or a.review_status not in ("DRAFT", "REJECTED"):
        raise Conflict("asset.version")
    if m.kind == MediaKind.CAD:
        raise DomainError("asset.mapping", 422)  # CAD sources are stored, never published
    if needs_zones(a, m.kind) and not a.polygons:
        raise DomainError("asset.mapping", 422)
    if technical.required(db, a) and body.technical_reviewer_id is None:
        raise DomainError("asset.technical_review", 422)
    if body.technical_reviewer_id is not None:
        eligible = {
            candidate.id
            for candidate in technical.assignments(
                db, user.company_id, building.project_id, Role.ENGINEER, unit_id=a.unit_id
            )
        } - {user.id, m.uploaded_by}
        if body.technical_reviewer_id not in eligible:
            raise DomainError("asset.technical_review", 422)
    if m.kind in MAPPED_KINDS and a.alignment in ALIGNMENT_CHECK:
        if not body.confirm_alignment:
            raise DomainError("asset.alignment", 422)
        a.alignment = "CONFIRMED"
    check_geometry(db, a, m.kind, asset_regions(a))
    a.review_status = "PENDING_REVIEW"
    a.review_note = body.note or None
    a.submitted_by = user.id
    a.submitted_at = datetime.now(UTC)
    a.technical_reviewer_id = body.technical_reviewer_id
    a.reviewed_by = a.reviewed_at = None
    a.revision += 1
    record(
        db,
        "asset_submit",
        a,
        after={
            "version": a.version,
            "alignment": a.alignment,
            "technical_reviewer_id": str(a.technical_reviewer_id)
            if a.technical_reviewer_id
            else None,
        },
    )
    if m.project_id:
        _notify(
            db,
            _publishers(db, user.company_id, m.project_id) - {user.id},
            "asset_review_requested",
            a,
            m,
        )
    db.commit()
    return describe(a, m)


@router.post("/architecture/{asset_id}/approve")
def approve(
    asset_id: uuid.UUID, db: Db, user: Publisher, body: ApproveIn | None = None
) -> dict[str, Any]:
    """Publish a reviewed asset; the previous published version stays live until now."""
    return _publish(db, asset_id, user, body or ApproveIn(), direct=False)


@router.post("/architecture/{asset_id}/publish")
def publish_directly(
    asset_id: uuid.UUID, db: Db, user: DirectPublisher, body: ApproveIn | None = None
) -> dict[str, Any]:
    """The Architect publishes an own photo or plan in one step, without a second reviewer.

    Only for the kinds in DIRECT_PUBLISH_KINDS: technical documents, construction documents
    and design-request revisions keep their separate review. Same validation as submit +
    approve: mapped drawings need polygons, valid geometry and full coverage.
    """
    return _publish(db, asset_id, user, body or ApproveIn(), direct=True)


def _publish(
    db: Db, asset_id: uuid.UUID, user: User, body: ApproveIn, *, direct: bool
) -> dict[str, Any]:
    a, m = _asset(db, asset_id)
    building = scope(db, a.building_id, user)
    db.refresh(a)
    states = EDITABLE_STATES if direct else ("PENDING_REVIEW",)
    if (
        a.published
        or a.review_status not in states
        or (body.revision is not None and body.revision != a.revision)
    ):
        raise Conflict("asset.version")
    if m.kind == MediaKind.CAD or (needs_zones(a, m.kind) and not a.polygons):
        raise DomainError("asset.mapping", 422)
    if direct:
        linked_design = db.scalar(
            select(DesignRequest.id).where(DesignRequest.proposed_asset_id == a.id).limit(1)
        )
        if (
            m.kind not in DIRECT_PUBLISH_KINDS
            or a.document_purpose == "CONSTRUCTION"
            or linked_design is not None
        ):
            raise Forbidden("asset.direct_publish")
        if a.technical_reviewer_id is not None or technical.required(db, a):
            raise DomainError("asset.technical_review", 422)
        if m.kind in MAPPED_KINDS and a.alignment in ALIGNMENT_CHECK:
            if not body.confirm_alignment:
                raise DomainError("asset.alignment", 422)
            a.alignment = "CONFIRMED"
        check_geometry(db, a, m.kind, asset_regions(a))
        a.submitted_by = a.submitted_by or user.id
        a.submitted_at = a.submitted_at or datetime.now(UTC)
    elif user.id in (a.submitted_by, m.uploaded_by):
        raise Forbidden("asset.self_approval")
    if not direct and (a.technical_reviewer_id is not None or technical.required(db, a)):
        reviewers = technical.assignments(
            db, user.company_id, building.project_id, Role.ENGINEER, unit_id=a.unit_id
        )
        if a.technical_reviewer_id not in {
            candidate.id for candidate in reviewers
        } or not technical.approved_for(db, a, a.revision):
            raise Conflict("asset.technical_review")
        a.approved_technical_revision = a.revision
    coverage = mapping_coverage(db, a, m.kind)
    if body.exclusions is not None:
        exclusions = {str(key): reason.strip() for key, reason in body.exclusions.items()}
        if any(
            key not in coverage["expected"] or key in coverage["mapped"] or len(reason) < 3
            for key, reason in exclusions.items()
        ):
            raise DomainError("asset.coverage", 422, details=coverage)
        a.mapping_exclusions = exclusions
        coverage = mapping_coverage(db, a, m.kind)
        record(db, "asset_mapping_exclusions", a, after={"exclusions": exclusions})
    if not coverage["ready"]:
        raise DomainError("asset.coverage", 422, details=coverage)
    if m.kind != MediaKind.GALLERY and (
        m.kind != MediaKind.ATTACHMENT or a.document_purpose == "PUBLIC"
    ):
        for prev in versions(db, a, m.kind):
            if prev.published and prev.id != a.id:
                prev.published = False
                prev.review_status = "SUPERSEDED"
                prev.revision += 1
                record(db, "asset_superseded", prev, after={"replacement_id": str(a.id)})
    a.published = True
    a.review_status = "PUBLISHED"
    a.review_note = body.note or None
    a.reviewed_by = user.id
    a.reviewed_at = datetime.now(UTC)
    a.revision += 1
    record(
        db,
        "asset_publish",
        a,
        after={"version": a.version, "direct": direct},
        reason=body.note or None,
    )
    for request in db.scalars(select(DesignRequest).where(DesignRequest.proposed_asset_id == a.id)):
        request.approved_asset_id = a.id
        record(db, "design_revision_approved", request, after={"asset_id": str(a.id)})
    if a.submitted_by and a.submitted_by != user.id:
        _notify(db, {a.submitted_by}, "asset_published", a, m)
    db.commit()
    return describe(a, m)


@router.post("/architecture/{asset_id}/reject")
def reject_review(asset_id: uuid.UUID, body: ReviewIn, db: Db, user: Publisher) -> dict[str, Any]:
    a, m = _asset(db, asset_id)
    scope(db, a.building_id, user)
    db.refresh(a)
    if a.published or a.review_status != "PENDING_REVIEW":
        raise Conflict("asset.version")
    a.review_status = "REJECTED"
    a.review_note = body.note or None
    a.reviewed_by = user.id
    a.reviewed_at = datetime.now(UTC)
    a.revision += 1
    record(db, "asset_reject", a, reason=body.note or None)
    if a.submitted_by and a.submitted_by != user.id:
        _notify(db, {a.submitted_by}, "asset_rejected", a, m, note=body.note or None)
    db.commit()
    return describe(a, m)


@router.post("/architecture/{asset_id}/archive")
def archive(asset_id: uuid.UUID, body: ReviewIn, db: Db, user: Archiver) -> dict[str, Any]:
    """Controlled withdrawal; nothing is deleted. Withdrawing a live asset needs `publish`."""
    a, m = _asset(db, asset_id)
    scope(db, a.building_id, user)
    db.refresh(a)
    if a.review_status == "ARCHIVED":
        raise Conflict("asset.version")
    if a.published and not has_permission(user.role, Permission.ASSETS_PUBLISH):
        raise Forbidden("auth.forbidden")
    if db.scalar(select(Asset.id).where(Asset.source_asset_id == a.id, Asset.published.is_(True))):
        raise Conflict("asset.in_use")  # the source of a published derivative stays
    a.published = False
    a.review_status = "ARCHIVED"
    a.review_note = body.note or None
    a.revision += 1
    record(db, "asset_archive", a, reason=body.note or None)
    db.commit()
    return describe(a, m)


@router.post("/architecture/{asset_id}/inherit-geometry")
def inherit_geometry(asset_id: uuid.UUID, db: Db, user: Mapper) -> dict[str, Any]:
    """Copy the published version's polygons into a same-size replacement draft.

    Only allowed when the source dimensions are identical; the architect must still confirm
    the alignment on submission. Polygons whose floor/unit no longer fits are dropped.
    """
    a, m = _asset(db, asset_id)
    scope(db, a.building_id, user)
    db.refresh(a)
    live = _published_predecessor(db, a, m.kind) if m.kind in MAPPED_KINDS else None
    if a.published or a.review_status not in EDITABLE_STATES:
        raise Conflict("asset.version")
    if not live or (live.width, live.height) != (a.width, a.height):
        raise DomainError("asset.alignment", 422)
    kept: dict[str, Any] = {}
    for key, region in asset_regions(live).items():
        try:
            check_geometry(db, a, m.kind, {key: region})
        except DomainError:
            continue
        kept[key] = region
    a.regions = kept if live.regions is not None else None
    a.polygons = project_regions(kept)
    a.style = live.style
    a.alignment = "INHERITED"
    a.review_status = "DRAFT"
    a.revision += 1
    db.commit()
    return describe(a, m)


@router.get("/architecture/{asset_id}/history")
def history(asset_id: uuid.UUID, db: Db, user: Viewer) -> list[dict[str, Any]]:
    """Audit trail of one asset: uploads, geometry changes, submissions and approvals."""
    if user.role == Role.SITE_ARCHITECT:
        raise NotFound("project.not_found")
    a, _m = _asset(db, asset_id)
    _read_scope(db, a.building_id, user, unit_id=a.unit_id)
    events = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.entity_type == "architectural_assets", AuditEvent.entity_id == str(a.id))
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .limit(200)
    )
    names = dict(
        db.execute(select(User.id, User.full_name).where(User.company_id == user.company_id))
        .tuples()
        .all()
    )
    return [
        {
            "at": e.occurred_at,
            "action": e.action,
            "actor": names.get(e.actor_id) if e.actor_id else None,
            "role": e.actor_role,
            "fields": sorted(set((e.after or {}).keys()) - {"revision"}),
            "reason": e.reason,
        }
        for e in events
    ]


def _read_scope(
    db: Db, building_id: uuid.UUID, user: User, *, unit_id: uuid.UUID | None
) -> Project:
    """Company check for read access (no row lock)."""
    p = db.scalar(
        select(Project)
        .join(Building, Building.project_id == Project.id)
        .where(Building.id == building_id, Project.company_id == user.company_id)
    )
    if not p:
        raise NotFound("project.not_found")
    if unit_id is not None:
        require_unit(db, user, unit_id)
    else:
        require_project(db, user, p.id)
    return p


def _may_edit(user: User) -> bool:
    """Drafts, pending and archived assets are visible to Architectural Studio users only."""
    return user.role != Role.SITE_ARCHITECT and has_permission(user.role, Permission.ASSETS_VIEW)


def asset_visibility(user: User):
    filters = []
    if is_project_restricted(user):
        filters.append(
            or_(
                Building.project_id.in_(project_grants(user)),
                Asset.unit_id.in_(visible_units(user)),
            )
        )
    if user.role == Role.SITE_ARCHITECT:
        filters.append(
            or_(
                Asset.published.is_(True)
                & MediaAsset.kind.in_(PUBLIC_KINDS)
                & or_(
                    MediaAsset.content_type != "application/pdf", Asset.document_purpose == "PUBLIC"
                ),
                (Asset.document_purpose == "CONSTRUCTION")
                & (Asset.review_status != "ARCHIVED")
                & Building.project_id.in_(project_grants(user))
                & technical.released_to(user),
            )
        )
    return filters


InventoryReader = Annotated[User, Depends(require(Permission.UNITS_READ, project_scoped=True))]


def _public_document(a: Asset, m: MediaAsset) -> bool:
    return m.content_type != "application/pdf" or a.document_purpose == "PUBLIC"


def _can_read_asset(db: Db, user: User, a: Asset, m: MediaAsset) -> bool:
    if user.role == Role.SITE_ARCHITECT:
        if a.document_purpose == "CONSTRUCTION":
            return (
                a.review_status != "ARCHIVED"
                and db.scalar(
                    select(Asset.id)
                    .where(Asset.id == a.id, technical.released_to(user))
                    .join(Building, Building.id == Asset.building_id)
                    .where(Building.project_id.in_(project_grants(user)))
                )
                is not None
            )
        return a.published and m.kind in PUBLIC_KINDS and _public_document(a, m)
    if _may_edit(user):
        return True
    return a.published and m.kind in PUBLIC_KINDS and _public_document(a, m)


@router.get("/architecture/{asset_id}/file")
def private_file(asset_id: uuid.UUID, db: Db, user: InventoryReader) -> Response:
    """ERP access: published drawings for every inventory reader; drafts only for editors."""
    a, m = _asset(db, asset_id)
    _read_scope(db, a.building_id, user, unit_id=a.unit_id)
    if not _can_read_asset(db, user, a, m):
        raise NotFound("project.not_found")
    return content(m, a)


@router.get("/architecture/{project_id}/explorer")
def explorer(
    project_id: uuid.UUID, db: Db, user: InventoryReader, drafts: bool = False
) -> list[dict[str, Any]]:
    """Same assets and polygons as the public explorer, keyed by internal ids for the ERP.

    Polygons stay keyed by floor id (facade) and unit id (floor plan). Drafts are included
    only for editors that ask for them; the public site only ever sees published assets.
    """
    project = db.scalar(
        select(Project).where(Project.id == project_id, Project.company_id == user.company_id)
    )
    if not project:
        raise NotFound("project.not_found")
    q = (
        select(Asset, MediaAsset, Building.code, Entrance.code, Floor.level)
        .join(MediaAsset, Asset.id == MediaAsset.id)
        .join(Building, Asset.building_id == Building.id)
        .outerjoin(Entrance, Asset.entrance_id == Entrance.id)
        .outerjoin(Floor, Asset.floor_id == Floor.id)
        .where(
            MediaAsset.project_id == project.id,
            Building.project_id == project.id,
            *_asset_hierarchy(),
            *asset_visibility(user),
        )
        .order_by(Asset.position, Asset.created_at.desc())
    )
    if not (drafts and _may_edit(user)):
        visible_kinds: tuple[MediaKind, ...] = PUBLIC_KINDS
        if user.role == Role.SITE_ARCHITECT:
            visible_kinds = (*PUBLIC_KINDS, MediaKind.ATTACHMENT)
        q = q.where(Asset.published.is_(True), MediaAsset.kind.in_(visible_kinds))
    else:  # live versions plus work in progress; withdrawn/replaced versions stay out
        q = q.where(Asset.review_status.notin_(("ARCHIVED", "SUPERSEDED")))
    return [
        describe(a, m) | {"building": b, "entrance": e, "floor": f, "content_type": m.content_type}
        for a, m, b, e, f in db.execute(q)
        if _can_read_asset(db, user, a, m)
    ]


def _pdf_meta(db: Db, a: Asset, internal: bool) -> pdf.PdfMeta:
    b = db.get(Building, a.building_id)
    project = db.get(Project, b.project_id) if b else None
    floor = db.get(Floor, a.floor_id) if a.floor_id else None
    unit = db.get(Unit, a.unit_id) if a.unit_id else None
    entrance = db.get(Entrance, a.entrance_id) if a.entrance_id else None
    if unit and not entrance and unit.entrance_id:
        entrance = db.get(Entrance, unit.entrance_id)
    name = (project.name.get("sq") or project.name.get("en") or project.code) if project else ""
    parts = [
        f"Objekti / Building {b.code}" if b else "",
        f"Hyrja / Entrance {entrance.code}" if entrance else "",
        f"Kati / Floor {floor.level}" if floor else "",
        f"Njesia / Unit {unit.code}" if unit else "",
    ]
    published = (a.reviewed_at or a.created_at).date().isoformat()
    return pdf.PdfMeta(
        title=name + (f" · {unit.code}" if unit else ""),
        lines=[
            " · ".join(p for p in parts if p),
            f"Versioni / Version {a.version} · Publikuar / Published {published}"
            if internal
            else "",
        ],
        footer=f"{a.filename} · MESSAJ CONSTRUCTION" if internal else "MESSAJ CONSTRUCTION",
        illustrative=a.illustrative,
        internal=internal,
        created_at=(a.reviewed_at or a.created_at) if internal else None,
    )


def _original_pdf(db: Db, a: Asset, m: MediaAsset) -> bytes | None:
    """Only an expressly public PDF approved for this exact drawing release."""
    row = db.execute(
        select(MediaAsset)
        .join(Asset, Asset.id == MediaAsset.id)
        .where(
            MediaAsset.project_id == m.project_id,
            Asset.building_id == a.building_id,
            Asset.entrance_id.is_not_distinct_from(a.entrance_id),
            Asset.floor_id.is_not_distinct_from(a.floor_id),
            Asset.unit_id.is_not_distinct_from(a.unit_id),
            Asset.document_for_id == a.id,
            Asset.document_purpose == "PUBLIC",
            Asset.published.is_(True),
            Asset.review_status == "PUBLISHED",
            MediaAsset.kind == MediaKind.ATTACHMENT,
            MediaAsset.content_type == "application/pdf",
        )
        .order_by(Asset.version.desc())
        .limit(1)
    ).scalar()
    return storage.get_object(row.storage_key) if row else None


def _pdf_response(db: Db, a: Asset, m: MediaAsset, internal: bool) -> Response:
    if m.kind not in DRAWING_KINDS:
        raise DomainError("pdf.unsupported", 409)
    original = _original_pdf(db, a, m) if a.published else None
    try:
        body = original or pdf.to_pdf(
            storage.get_object(m.storage_key), m.content_type, _pdf_meta(db, a, internal)
        )
    except pdf.UnsupportedDrawing as exc:
        raise DomainError("pdf.unsupported", 409) from exc
    stem = (Path(a.filename).stem or "plan") if internal else "MESSAJ CONSTRUCTION-plan"
    return Response(
        body,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(stem + '.pdf', safe='')}",
            "Cache-Control": "private, no-store" if internal else "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@router.get("/architecture/{asset_id}/pdf")
def private_pdf(asset_id: uuid.UUID, db: Db, user: InventoryReader) -> Response:
    a, m = _asset(db, asset_id)
    _read_scope(db, a.building_id, user, unit_id=a.unit_id)
    if not _can_read_asset(db, user, a, m):
        raise NotFound("project.not_found")
    return _pdf_response(db, a, m, internal=True)


def _asset_hierarchy() -> tuple[ColumnElement[bool], ...]:
    return (
        or_(
            Asset.floor_id.is_(None),
            select(Floor.id)
            .where(Floor.id == Asset.floor_id, Floor.building_id == Asset.building_id)
            .correlate(Asset)
            .exists(),
        ),
        or_(
            Asset.entrance_id.is_(None),
            select(Entrance.id)
            .where(Entrance.id == Asset.entrance_id, Entrance.building_id == Asset.building_id)
            .correlate(Asset)
            .exists(),
        ),
        or_(
            Asset.unit_id.is_(None),
            select(Unit.id)
            .where(
                Unit.id == Asset.unit_id,
                Unit.building_id == Asset.building_id,
                Unit.floor_id == Asset.floor_id,
                or_(Asset.entrance_id.is_(None), Unit.entrance_id == Asset.entrance_id),
            )
            .correlate(Asset)
            .exists(),
        ),
    )


def _asset(db: Db, asset_id: uuid.UUID) -> tuple[Asset, MediaAsset]:
    row = db.execute(
        select(Asset, MediaAsset)
        .join(MediaAsset, MediaAsset.id == Asset.id)
        .join(Building, Building.id == Asset.building_id)
        .where(
            Asset.id == asset_id,
            MediaAsset.project_id == Building.project_id,
            *_asset_hierarchy(),
        )
    ).first()
    if not row:
        raise NotFound("project.not_found")
    return row[0], row[1]


@router.get("/public/projects/{key}/architecture", dependencies=[Enabled])
def approved(key: str, db: Db, response: Response) -> list[dict[str, Any]]:
    response.headers["Cache-Control"] = "no-store"
    p = _project(db, key)
    rows = db.execute(
        select(Asset, MediaAsset, Building.code, Entrance.code, Floor.level)
        .join(MediaAsset, Asset.id == MediaAsset.id)
        .join(Building, Asset.building_id == Building.id)
        .outerjoin(Entrance, Asset.entrance_id == Entrance.id)
        .outerjoin(Floor, Asset.floor_id == Floor.id)
        .where(
            MediaAsset.project_id == p.id,
            Building.project_id == p.id,
            *_asset_hierarchy(),
            Asset.published.is_(True),
            Asset.review_status == "PUBLISHED",
            MediaAsset.kind.in_(PUBLIC_KINDS),
        )
        .order_by(Asset.position, Asset.created_at)
    )
    out = []
    for a, m, b, e, f in rows:
        if not _public_document(a, m):
            continue
        if (
            a.unit_id
            and db.scalar(select(Unit.status).where(Unit.id == a.unit_id)) == UnitStatus.BLOCKED
        ):
            continue
        public_regions = {}
        for key, entry in asset_regions(a).items():
            if not isinstance(entry, dict) or not entry.get("target_id"):
                continue
            try:
                target = _geometry_target(db, a, m.kind, uuid.UUID(entry["target_id"]))
                coordinates = _PUBLIC_POINTS.validate_python(entry.get("points"))
            except (ValueError, TypeError, AttributeError):
                continue
            if isinstance(target, Floor):
                public_regions[key] = {"target_id": str(target.level), "points": coordinates}
            elif isinstance(target, Unit) and target.status != UnitStatus.BLOCKED:
                public_regions[key] = {"target_id": str(target.id), "points": coordinates}
            if key in public_regions and entry.get("tooltip_mode") == "CODE_ONLY":
                public_regions[key]["tooltip_mode"] = "CODE_ONLY"
        out.append(
            dict(
                id=a.id,
                kind=m.kind,
                building=b,
                entrance=e,
                common_entrances=a.common_entrances,
                view_key=a.view_key,
                lighting=a.lighting,
                floor=f,
                unit_id=a.unit_id,
                width=a.width,
                height=a.height,
                content_type=m.content_type,
                polygons=project_regions(public_regions),
                regions=public_regions if a.regions is not None else None,
                style=a.style if m.kind in FLOOR_TARGET_KINDS else None,
                title=m.title if m.kind == MediaKind.GALLERY else None,
                caption=a.caption if m.kind == MediaKind.GALLERY else None,
                illustrative=a.illustrative,
            )
        )
    return out


def _public_asset(db: Db, asset_id: uuid.UUID) -> tuple[Asset, MediaAsset]:
    a, m = _asset(db, asset_id)
    project = db.get(Project, m.project_id) if m.project_id else None
    if (
        not a.published
        or a.review_status != "PUBLISHED"
        or not project
        or m.kind not in PUBLIC_KINDS
        or not _public_document(a, m)
        or (
            a.unit_id
            and db.scalar(select(Unit.status).where(Unit.id == a.unit_id)) == UnitStatus.BLOCKED
        )
    ):
        raise NotFound("project.not_found")
    if not db.scalar(
        select(Building.id).where(
            Building.id == a.building_id,
            Building.project_id == project.id,
        )
    ):
        raise NotFound("project.not_found")
    _project(db, project.slug or project.code)
    return a, m


@router.get("/public/architecture/{asset_id}/file", dependencies=[Enabled])
def public_file(asset_id: uuid.UUID, db: Db, request: Request) -> Response:
    ratelimit.check(
        request, "architecture-download", get_settings().architecture_download_rate_per_minute
    )
    a, m = _public_asset(db, asset_id)
    return content(m, a, public=True)


@router.get("/public/architecture/{asset_id}/pdf", dependencies=[Enabled])
def public_pdf(asset_id: uuid.UUID, db: Db, request: Request) -> Response:
    """PDF of a published plan; only approved public information is printed on it."""
    ratelimit.check(
        request, "architecture-download", get_settings().architecture_download_rate_per_minute
    )
    a, m = _public_asset(db, asset_id)
    return _pdf_response(db, a, m, internal=False)


@router.get("/public/units/{unit_id}/presentation.pdf", dependencies=[Enabled])
def apartment_presentation(unit_id: uuid.UUID, db: Db, request: Request) -> Response:
    ratelimit.check(
        request, "architecture-download", get_settings().architecture_download_rate_per_minute
    )
    unit = unit_detail(unit_id, db)
    english = get_context().locale == "en"
    project = unit.project_name.get("en" if english else "sq") or unit.project_code
    entrance = unit.entrance or "—"
    typology = unit.typology or unit.unit_type.value
    meta = pdf.PdfMeta(
        title=f"{'Apartment presentation' if english else 'Prezantim apartamenti'} · {unit.code}",
        lines=[
            str(project)[:110],
            (
                f"Building {unit.building} · Entrance {entrance} · Floor {unit.floor}"
                if english
                else f"Ndërtesa {unit.building} · Hyrja {entrance} · Kati {unit.floor}"
            ),
            f"{'Typology' if english else 'Tipologjia'} · {typology}",
            (
                f"Net area {unit.net_area:.2f} m² · Gross area {unit.gross_area:.2f} m²"
                if english
                else (
                    f"Sipërfaqe neto {unit.net_area:.2f} m² · "
                    f"Sipërfaqe bruto {unit.gross_area:.2f} m²"
                )
            ),
        ],
        footer=f"{unit.project_code} · {unit.code} · MESSAJ CONSTRUCTION",
        presentation_notice=(
            "Marketing presentation · No engineering or legal certification"
            if english
            else "Prezantim tregtar · Pa certifikim teknik ose ligjor"
        ),
    )
    ids = db.scalars(
        select(Asset.id)
        .join(MediaAsset, MediaAsset.id == Asset.id)
        .where(
            Asset.unit_id == unit_id,
            Asset.published.is_(True),
            Asset.review_status == "PUBLISHED",
            MediaAsset.kind == MediaKind.UNIT_PLAN,
            *_asset_hierarchy(),
        )
        .order_by((Asset.view_key == "default").desc(), Asset.view_key, Asset.version.desc())
    )
    body = None
    for asset_id in ids:
        try:
            a, m = _public_asset(db, asset_id)
        except NotFound:
            continue
        if m.content_type not in ("image/svg+xml", "image/png", "image/jpeg", "image/webp"):
            continue
        meta.illustrative = a.illustrative
        try:
            body = pdf.to_pdf(storage.get_object(m.storage_key), m.content_type, meta)
        except pdf.UnsupportedDrawing:
            continue
        break
    if body is None:
        meta.illustrative = False
        body = pdf.summary_pdf(meta)
    filename = quote(f"MESSAJ CONSTRUCTION-{unit.code}-presentation.pdf", safe="")
    return Response(
        body,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
            "Cache-Control": "no-store",
            "Content-Language": "en" if english else "sq",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )
