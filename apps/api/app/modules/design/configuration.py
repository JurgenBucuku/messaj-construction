"""Portable architectural mappings, reconciled against existing private assets and inventory."""

import hashlib
import json
import logging
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select

from app.core import storage
from app.core.audit import record
from app.core.errors import Conflict, DomainError, NotFound
from app.core.security import require_project
from app.models.catalog import ArchitecturalAsset as Asset
from app.models.catalog import Building, Entrance, Floor, MediaAsset, MediaKind, Project, Unit
from app.models.identity import User
from app.models.onboarding import ImportBatch, ImportKind, ImportStatus
from app.modules.common import Db
from app.modules.design import assets, geometry

router = APIRouter(prefix="/architecture-configuration", tags=["architectural-configuration"])
log = logging.getLogger(__name__)
MAX_BYTES = 2 * 1024 * 1024
KIND = ImportKind.ARCHITECTURE_CONFIG
Code = Annotated[str, Field(min_length=1, max_length=64)]


class ConfigRegion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_code: Code | None
    points: geometry.Points
    tooltip_mode: assets.TooltipMode | None = None


class ConfigView(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_id: uuid.UUID
    building: Code
    entrance: Code | None
    floor: int | None
    unit: Code | None
    kind: Literal["RENDER", "SECTION", "FLOOR_PLAN_SVG", "UNIT_PLAN"]
    view_key: assets.ViewKey
    version: int = Field(ge=1)
    revision: int = Field(ge=1)
    sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    common_entrances: bool
    navigation: Literal["floor", "unit", "detail"]
    regions: dict[uuid.UUID, ConfigRegion] = Field(max_length=500)


class Configuration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1]
    project_code: Code
    views: list[ConfigView] = Field(max_length=200)


class ConfirmIn(BaseModel):
    sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def _project(db: Db, user: User, project_id: uuid.UUID, *, lock: bool = False) -> Project:
    query = select(Project).where(Project.id == project_id, Project.company_id == user.company_id)
    project = db.scalar(query.with_for_update() if lock else query)
    if not project:
        raise NotFound("project.not_found")
    require_project(db, user, project_id)
    return project


def _navigation(kind: MediaKind) -> Literal["floor", "unit", "detail"]:
    if kind in assets.FLOOR_TARGET_KINDS:
        return "floor"
    return "unit" if kind == MediaKind.FLOOR_PLAN_SVG else "detail"


def _views(
    db: Db, project: Project
) -> Iterable[tuple[Asset, MediaAsset, str, str | None, int | None, str | None]]:
    return db.execute(
        select(Asset, MediaAsset, Building.code, Entrance.code, Floor.level, Unit.code)
        .join(MediaAsset, MediaAsset.id == Asset.id)
        .join(Building, Building.id == Asset.building_id)
        .outerjoin(Entrance, Entrance.id == Asset.entrance_id)
        .outerjoin(Floor, Floor.id == Asset.floor_id)
        .outerjoin(Unit, Unit.id == Asset.unit_id)
        .where(
            Building.project_id == project.id,
            MediaAsset.project_id == project.id,
            MediaAsset.kind.in_(assets.DRAWING_KINDS),
            *assets._asset_hierarchy(),
        )
        .order_by(Asset.id)
    ).tuples()


@router.get("/{project_id}")
def export_configuration(project_id: uuid.UUID, db: Db, user: assets.Mapper) -> JSONResponse:
    project = _project(db, user, project_id)
    views = []
    for a, m, building, entrance, floor, unit in _views(db, project):
        if not a.published or a.review_status != "PUBLISHED" or not assets._public_document(a, m):
            continue
        expected = assets.expected_mapping(db, a, m.kind)
        views.append(
            {
                "asset_id": str(a.id),
                "building": building,
                "entrance": entrance,
                "floor": floor,
                "unit": unit,
                "kind": m.kind,
                "view_key": a.view_key,
                "version": a.version,
                "revision": a.revision,
                "sha256": m.sha256,
                "common_entrances": a.common_entrances,
                "navigation": _navigation(m.kind),
                "regions": {
                    key: {
                        "entity_code": expected.get(region["target_id"]),
                        "points": region["points"],
                        "tooltip_mode": region.get("tooltip_mode"),
                    }
                    for key, region in assets.asset_regions(a).items()
                    if region["target_id"] in expected
                },
            }
        )
    configuration = {"schema_version": 1, "project_code": project.code, "views": views}
    return JSONResponse(
        configuration,
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": "attachment; filename=messaj-architecture.json",
        },
    )


def _resolve(
    db: Db, project: Project, config: Configuration
) -> tuple[list[tuple[Asset, MediaAsset, dict[str, Any]]], list[dict[str, Any]]]:
    if config.project_code != project.code:
        return [], [{"problem": "project_code"}]
    if not config.views:
        return [], [{"problem": "no_views"}]
    available = list(_views(db, project))
    planned = []
    issues = []
    seen = set()
    for i, view in enumerate(config.views, 1):
        scope = (view.building, view.entrance, view.floor, view.unit, view.kind, view.view_key)
        if scope in seen:
            issues.append({"view": i, "problem": "duplicate_view"})
            continue
        seen.add(scope)
        candidates = [
            (a, m)
            for a, m, b, e, f, u in available
            if (b, e, f, u, m.kind, a.view_key) == scope
            and m.sha256 == view.sha256
            and assets._public_document(a, m)
        ]
        exact = next(((a, m) for a, m in candidates if a.id == view.asset_id), None)
        if not exact and len(candidates) != 1:
            issues.append(
                {"view": i, "problem": "unmatched_asset" if not candidates else "ambiguous_asset"}
            )
            continue
        a, m = exact or candidates[0]
        if exact and (a.version != view.version or a.revision < view.revision):
            issues.append({"view": i, "problem": "asset_version"})
            continue
        if view.navigation != _navigation(m.kind) or view.common_entrances != a.common_entrances:
            issues.append({"view": i, "problem": "navigation_context"})
            continue
        ids = {label: key for key, label in assets.expected_mapping(db, a, m.kind).items()}
        regions = {}
        for key, item in view.regions.items():
            if item.entity_code and item.entity_code not in ids:
                issues.append(
                    {
                        "view": i,
                        "region": str(key),
                        "entity": item.entity_code,
                        "problem": "unmatched_entity",
                    }
                )
                continue
            regions[str(key)] = {
                "target_id": ids.get(item.entity_code or ""),
                "points": item.points,
                "tooltip_mode": item.tooltip_mode,
            }
        issues.extend(
            {"view": i, **issue} for issue in assets._geometry_issues(db, a, m.kind, regions)
        )
        planned.append((a, m, regions))
    return planned, issues


def copy_draft(
    db: Db,
    a: Asset,
    m: MediaAsset,
    user: User,
    stored: list[str],
    *,
    regions: dict[str, Any] | None = None,
) -> Asset:
    """Reviewable versions get their own immutable source bytes and fresh decisions."""
    if m.project_id is None:
        raise NotFound("project.not_found")
    uid = uuid.uuid4()
    data = storage.get_object(m.storage_key)
    if hashlib.sha256(data).hexdigest() != m.sha256:
        raise Conflict("asset.checksum")
    key = f"architecture/{m.project_id}/{uid}"
    storage.put_object(key, data, m.content_type)
    stored.append(key)
    if a.svg_original_sha256:
        original = storage.get_object(assets.svg_original_key(m.project_id, a.id))
        if hashlib.sha256(original).hexdigest() != a.svg_original_sha256:
            raise Conflict("asset.checksum")
        original_key = assets.svg_original_key(m.project_id, uid)
        storage.put_object(original_key, original, "image/svg+xml")
        stored.append(original_key)
    db.add(
        MediaAsset(
            id=uid,
            project_id=m.project_id,
            kind=m.kind,
            storage_key=key,
            content_type=m.content_type,
            size_bytes=len(data),
            sha256=m.sha256,
            title=m.title,
            uploaded_by=user.id,
        )
    )
    db.flush()
    revised_regions = assets.asset_regions(a) if regions is None else regions
    draft = Asset(
        id=uid,
        building_id=a.building_id,
        entrance_id=a.entrance_id,
        floor_id=a.floor_id,
        unit_id=a.unit_id,
        filename=a.filename,
        width=a.width,
        height=a.height,
        page_count=a.page_count,
        version=1 + max((item.version for item in assets.versions(db, a, m.kind)), default=0),
        revision=1,
        published=False,
        position=a.position,
        view_key=a.view_key,
        lighting=a.lighting,
        common_entrances=a.common_entrances,
        source_asset_id=a.source_asset_id,
        document_purpose=a.document_purpose,
        document_for_id=a.document_for_id,
        svg_original_sha256=a.svg_original_sha256,
        review_status="DRAFT",
        illustrative=a.illustrative,
        alignment="INHERITED" if m.kind in assets.MAPPED_KINDS else None,
        polygons=assets.project_regions(revised_regions),
        regions=revised_regions,
        style=a.style,
    )
    db.add(draft)
    return draft


@router.post("/{asset_id}/edit-copy", status_code=201)
def edit_copy(asset_id: uuid.UUID, db: Db, user: assets.Mapper) -> dict[str, Any]:
    """Start an editable draft of a published drawing from the same file, polygons included.

    A published drawing is read-only, and changing a polygon should not need the picture to be
    uploaded again. The live version stays published until the new draft is approved.
    """
    a, m = assets._asset(db, asset_id)
    assets.scope(db, a.building_id, user)
    db.refresh(a)
    if m.kind not in assets.MAPPED_KINDS:
        raise DomainError("asset.mapping", 422)
    if not a.published:
        raise Conflict("asset.version")
    for item in assets.versions(db, a, m.kind):
        other = db.get(MediaAsset, item.id)
        if (
            not item.published
            and item.review_status in assets.EDITABLE_STATES
            and other is not None
            and other.sha256 == m.sha256
        ):
            # Already started: open it instead of piling up identical drafts.
            return {"id": item.id, "version": item.version, "reused": True}
    stored: list[str] = []
    try:
        draft = copy_draft(db, a, m, user, stored)
        record(db, "asset_edit_copy", draft, after={"from": str(a.id)})
        db.commit()
    except Exception:
        db.rollback()
        discard_new_objects(stored)
        raise
    return {"id": draft.id, "version": draft.version, "reused": False}


def discard_new_objects(stored: list[str]) -> None:
    for key in reversed(stored):
        try:
            storage.delete_object(key)
        except Exception:
            log.exception("Failed to clean up a new architectural object")


@router.post("/{project_id}/preview", status_code=201)
def preview_configuration(
    project_id: uuid.UUID, file: UploadFile, db: Db, user: assets.Mapper
) -> dict[str, Any]:
    project = _project(db, user, project_id)
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise DomainError("document.too_large", 413)
    try:
        config = Configuration.model_validate_json(data)
    except ValidationError as exc:
        issues = [
            {"field": ".".join(map(str, error["loc"])), "problem": error["type"]}
            for error in exc.errors(include_input=False, include_context=False, include_url=False)[
                :30
            ]
        ]
        raise DomainError("asset.configuration", 422, details={"issues": issues}) from exc
    planned, issues = _resolve(db, project, config)
    payload = config.model_dump(mode="json")
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(canonical).hexdigest()
    batch = ImportBatch(
        company_id=user.company_id,
        project_id=project.id,
        kind=KIND,
        status=ImportStatus.VALIDATED,
        filename="architecture.json",
        content_type="application/json",
        size_bytes=len(canonical),
        sha256=digest,
        storage_key="",
        plan=payload,
        issues=issues,
        summary={"views": len(planned)},
        created_by=user.id,
    )
    db.add(batch)
    db.commit()
    return {"batch_id": batch.id, "sha256": digest, "views": len(planned), "issues": issues}


@router.post("/{project_id}/{batch_id}/apply")
def apply_configuration(
    project_id: uuid.UUID, batch_id: uuid.UUID, body: ConfirmIn, db: Db, user: assets.Mapper
) -> dict[str, Any]:
    project = _project(db, user, project_id, lock=True)
    batch = db.scalar(
        select(ImportBatch).where(
            ImportBatch.id == batch_id,
            ImportBatch.project_id == project_id,
            ImportBatch.kind == KIND,
            ImportBatch.created_by == user.id,
        )
    )
    if not batch or batch.sha256 != body.sha256:
        raise NotFound("import.not_found")
    previous = db.scalar(
        select(ImportBatch)
        .where(
            ImportBatch.project_id == project_id,
            ImportBatch.kind == KIND,
            ImportBatch.status == ImportStatus.APPLIED,
            ImportBatch.sha256 == batch.sha256,
        )
        .order_by(ImportBatch.applied_at)
        .limit(1)
    )
    if previous:
        return {"drafts": previous.summary["drafts"], "replayed": True}
    if batch.status != ImportStatus.VALIDATED or batch.issues:
        raise Conflict("import.has_errors")
    db.scalars(
        select(Building.id)
        .where(Building.project_id == project_id)
        .order_by(Building.id)
        .with_for_update()
    ).all()
    planned, issues = _resolve(db, project, Configuration.model_validate(batch.plan))
    if issues:
        raise DomainError("asset.configuration", 422, details={"issues": issues})
    stored: list[str] = []
    try:
        drafts = [copy_draft(db, a, m, user, stored, regions=regions) for a, m, regions in planned]
        draft_ids = [str(draft.id) for draft in drafts]
        batch.status = ImportStatus.APPLIED
        batch.applied_by, batch.applied_at = user.id, datetime.now(UTC)
        batch.summary = {"views": len(drafts), "drafts": draft_ids}
        record(db, "architecture_configuration_import", batch, after={"drafts": draft_ids})
        db.commit()
    except Exception:
        db.rollback()
        discard_new_objects(stored)
        raise
    return {"drafts": draft_ids, "replayed": False}
